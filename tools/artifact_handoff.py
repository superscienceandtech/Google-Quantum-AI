"""Read-only manifest and archive-inspection utilities for artifact handoff."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import math
import os
import stat
import sys
import tarfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import BinaryIO, Iterable, Optional


MANIFEST_VERSION = 1
DEFAULT_MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_ARCHIVE_MEMBERS = 100_000
DEFAULT_MAX_ARCHIVE_METADATA_BYTES = 16 * 1024 * 1024
DEFAULT_MAX_MEMBER_BYTES = 512 * 1024 * 1024
DEFAULT_MAX_TOTAL_BYTES = 1024 * 1024 * 1024
DEFAULT_MAX_MANIFEST_BYTES = 16 * 1024 * 1024
DEFAULT_MAX_MANIFEST_ARTIFACTS = 100_000
DEFAULT_MAX_MANIFEST_TEXT_CHARS = 16 * 1024 * 1024
MAX_MANIFEST_JSON_DEPTH = 3
CLASSIFICATIONS = frozenset({
    "official_competition",
    "official_verifier",
    "official_runtime",
    "upstream_source",
    "paper_derived_reference",
    "user_supplied",
    "locally_generated",
    "unknown",
})


class HandoffError(ValueError):
    pass


@dataclass(frozen=True)
class ArchiveLimits:
    max_members: Optional[int] = DEFAULT_MAX_ARCHIVE_MEMBERS
    max_member_bytes: Optional[int] = DEFAULT_MAX_MEMBER_BYTES
    max_total_bytes: Optional[int] = DEFAULT_MAX_TOTAL_BYTES
    max_compression_ratio: Optional[float] = None
    max_archive_bytes: Optional[int] = DEFAULT_MAX_ARCHIVE_BYTES
    max_metadata_bytes: Optional[int] = DEFAULT_MAX_ARCHIVE_METADATA_BYTES


@dataclass(frozen=True)
class ArchiveMember:
    path: str
    kind: str
    size: int
    compressed_size: Optional[int] = None


def _open_directory_descriptor(path: Path) -> int:
    if (
        os.name != "posix"
        or not hasattr(os, "O_NOFOLLOW")
        or not hasattr(os, "O_DIRECTORY")
        or os.open not in os.supports_dir_fd
    ):
        raise HandoffError("descriptor-relative directory traversal is unavailable")

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    flags |= getattr(os, "O_CLOEXEC", 0)
    if path.is_absolute():
        descriptor = os.open(path.anchor, flags)
        components = path.parts[1:]
    else:
        descriptor = os.open(".", flags)
        components = path.parts

    try:
        for component in components:
            if component in {"", ".", ".."}:
                continue
            try:
                next_descriptor = os.open(component, flags, dir_fd=descriptor)
            except OSError as error:
                raise HandoffError(
                    f"cannot safely traverse directory component: {component}"
                ) from error
            try:
                os.close(descriptor)
            except OSError:
                os.close(next_descriptor)
                raise
            descriptor = next_descriptor
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _reject_windows_reparse_components(path: Path) -> None:
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_file_attributes = kernel32.GetFileAttributesW
    get_file_attributes.argtypes = (wintypes.LPCWSTR,)
    get_file_attributes.restype = wintypes.DWORD
    absolute = Path(os.path.abspath(str(path)))
    current = Path(absolute.anchor)
    for component in absolute.parts[1:-1]:
        if component in {"", ".", ".."}:
            continue
        current = current / component
        attributes = get_file_attributes(str(current))
        if attributes == 0xFFFFFFFF:
            raise HandoffError(
                f"cannot inspect Windows path component: {ctypes.WinError(ctypes.get_last_error())}"
            )
        if attributes & 0x00000400:
            raise HandoffError("Windows path must not contain a reparse point")


def _open_windows_regular_file_descriptor(path: Path, description: str) -> int:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _reject_windows_reparse_components(path)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    get_file_info = kernel32.GetFileInformationByHandle
    get_file_info.argtypes = (wintypes.HANDLE, wintypes.LPVOID)
    get_file_info.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    class ByHandleFileInformation(ctypes.Structure):
        _fields_ = [
            ("file_attributes", wintypes.DWORD),
            ("creation_time", wintypes.FILETIME),
            ("last_access_time", wintypes.FILETIME),
            ("last_write_time", wintypes.FILETIME),
            ("volume_serial_number", wintypes.DWORD),
            ("file_size_high", wintypes.DWORD),
            ("file_size_low", wintypes.DWORD),
            ("number_of_links", wintypes.DWORD),
            ("file_index_high", wintypes.DWORD),
            ("file_index_low", wintypes.DWORD),
        ]

    handle = create_file(
        str(path),
        0x80000000,
        0x00000007,
        None,
        3,
        0x00200000 | 0x08000000,
        None,
    )
    invalid_handle = ctypes.c_void_p(-1).value
    if handle is None or handle == invalid_handle:
        raise HandoffError(
            f"cannot open {description}: {ctypes.WinError(ctypes.get_last_error())}"
        )
    try:
        info = ByHandleFileInformation()
        if not get_file_info(handle, ctypes.byref(info)):
            raise HandoffError(
                f"cannot inspect {description}: {ctypes.WinError(ctypes.get_last_error())}"
            )
        if info.file_attributes & 0x00000400:
            raise HandoffError(
                f"{description} must not be a symbolic link or Windows reparse point"
            )
        descriptor = msvcrt.open_osfhandle(
            int(handle),
            os.O_RDONLY | getattr(os, "O_BINARY", 0),
        )
        if descriptor == -1:
            raise HandoffError(f"could not convert the Windows handle for {description}")
        handle = None
        return descriptor
    finally:
        if handle is not None:
            if not close_handle(handle):
                raise HandoffError(
                    f"could not close the Windows handle for {description}: "
                    f"{ctypes.WinError(ctypes.get_last_error())}"
                )


def _open_regular_file_descriptor(path: Path, description: str) -> int:
    if os.name == "nt":
        descriptor = _open_windows_regular_file_descriptor(path, description)
    else:
        if (
            not hasattr(os, "O_NOFOLLOW")
            or not hasattr(os, "O_DIRECTORY")
            or os.open not in os.supports_dir_fd
        ):
            raise HandoffError("safe no-follow file opening is unavailable")
        directory_descriptor, filename = _open_regular_file_directory(path)
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        try:
            descriptor = os.open(filename, flags, dir_fd=directory_descriptor)
        except OSError as error:
            if error.errno == errno.ELOOP:
                raise HandoffError(f"{description} must not be a symbolic link") from error
            raise HandoffError(f"cannot open {description}") from error
        finally:
            os.close(directory_descriptor)

    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise HandoffError(f"{description} must be a regular file")
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _open_relative_regular_file_descriptor(
    root_descriptor: int, filename: str, description: str
) -> int:
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise HandoffError("descriptor-relative manifest verification is unavailable")
    posix = PurePosixPath(filename)
    parent_parts = posix.parts[:-1]
    directory_descriptor = os.dup(root_descriptor)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        for component in parent_parts:
            next_descriptor = os.open(
                component,
                flags,
                dir_fd=directory_descriptor,
            )
            try:
                os.close(directory_descriptor)
            except OSError:
                os.close(next_descriptor)
                raise
            directory_descriptor = next_descriptor
        final_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        final_flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            descriptor = os.open(
                posix.name,
                final_flags,
                dir_fd=directory_descriptor,
            )
        except OSError as error:
            if error.errno == errno.ELOOP:
                raise HandoffError(
                    f"{description} must not be a symbolic link"
                ) from error
            raise HandoffError(f"cannot open {description}") from error
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise HandoffError(f"{description} must be a regular file")
            return descriptor
        except BaseException:
            os.close(descriptor)
            raise
    finally:
        os.close(directory_descriptor)


def _open_regular_file_directory(path: Path) -> tuple[int, str]:
    if not path.name or path.name in {".", ".."}:
        raise HandoffError("path must name a file")
    if path.is_absolute():
        directory_descriptor = _open_directory_descriptor(path.parent)
        return directory_descriptor, path.name
    parent = path.parent
    if str(parent) in ("", "."):
        directory_descriptor = _open_directory_descriptor(Path("."))
    else:
        directory_descriptor = _open_directory_descriptor(parent)
    return directory_descriptor, path.name


def _open_regular_file(path: Path, description: str) -> BinaryIO:
    descriptor = _open_regular_file_descriptor(path, description)
    try:
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with _open_regular_file(path, "artifact") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_manifest_filename(value: str) -> str:
    if type(value) is not str or not value:
        raise HandoffError("manifest original_filename must be a non-empty string")
    if "\\" in value:
        raise HandoffError("manifest original_filename must use normalized POSIX separators")
    if "\x00" in value or any(ord(char) < 32 for char in value):
        raise HandoffError("manifest original_filename contains a control character")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or posix.as_posix() != value
        or any(part in ("", ".", "..") for part in posix.parts)
    ):
        raise HandoffError(
            f"manifest original_filename must be a normalized relative POSIX path: {value}"
        )
    return posix.as_posix()


def _validate_normalized_archive_path(value: str) -> str:
    if type(value) is not str or not value:
        raise HandoffError("archive member path must be a non-empty string")
    if "\\" in value:
        raise HandoffError(f"archive member uses a backslash: {value}")
    if "\x00" in value or any(ord(char) < 32 for char in value):
        raise HandoffError(f"archive member path contains a control character: {value}")
    value = unicodedata.normalize("NFC", value)
    if value in (".", "./"):
        raise HandoffError("archive member path must name a member")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or posix.as_posix() != value.rstrip("/")
        or any(part in ("", ".", "..") for part in posix.parts)
    ):
        raise HandoffError(f"unsafe archive member path: {value}")
    return posix.as_posix().rstrip("/")


def _check_member_collisions(members: Iterable[ArchiveMember]) -> None:
    names: dict[str, str] = {}
    folded: dict[str, str] = {}
    for member in members:
        normalized = _validate_normalized_archive_path(member.path)
        fold = normalized.casefold()
        if normalized in names:
            raise HandoffError(f"duplicate archive path: {normalized}")
        if fold in folded:
            raise HandoffError(
                f"case-folding archive path collision: {folded[fold]} and {normalized}"
            )
        names[normalized] = member.kind
        folded[fold] = normalized

    for path in names:
        for prefix in PurePosixPath(path).parents:
            prefix_text = prefix.as_posix()
            if prefix_text == ".":
                continue
            if prefix_text in names and names[prefix_text] == "file":
                raise HandoffError(
                    f"file/directory collision: {prefix_text} is a file and parent of {path}"
                )


def inspect_archive(path: Path, limits: Optional[ArchiveLimits] = None) -> dict:
    limits = limits or ArchiveLimits()
    for name, value in (
        ("max_members", limits.max_members),
        ("max_member_bytes", limits.max_member_bytes),
        ("max_total_bytes", limits.max_total_bytes),
        ("max_archive_bytes", limits.max_archive_bytes),
        ("max_metadata_bytes", limits.max_metadata_bytes),
    ):
        if value is not None and (type(value) is not int or value < 0):
            raise HandoffError(f"{name} must be a non-negative integer")
    if (
        limits.max_compression_ratio is not None
        and (
            type(limits.max_compression_ratio) not in (int, float)
            or not math.isfinite(limits.max_compression_ratio)
            or limits.max_compression_ratio < 0
        )
    ):
        raise HandoffError("max_compression_ratio must be a non-negative finite number")
    members: list[ArchiveMember] = []
    nested_archives = []
    total_size = 0
    try:
        with _open_regular_file(path, "archive") as archive_source:
            archive_size = os.fstat(archive_source.fileno()).st_size
            if (
                limits.max_archive_bytes is not None
                and archive_size > limits.max_archive_bytes
            ):
                raise HandoffError(
                    f"archive size {archive_size} exceeds limit "
                    f"{limits.max_archive_bytes}"
                )

            end_record_reader = getattr(zipfile, "_EndRecData", None)
            if not callable(end_record_reader):
                raise HandoffError("ZIP metadata preflight is unavailable on this Python")
            end_record = end_record_reader(archive_source)
            archive_source.seek(0)
            if end_record is not None:
                if (
                    not isinstance(end_record, (list, tuple))
                    or len(end_record) <= 5
                    or type(end_record[4]) is not int
                    or type(end_record[5]) is not int
                ):
                    raise HandoffError("ZIP metadata preflight returned invalid data")
                entry_count = end_record[4]
                metadata_size = end_record[5]
                if len(end_record) > 8:
                    archive_comment = end_record[8]
                    if not isinstance(archive_comment, bytes):
                        raise HandoffError("ZIP metadata preflight returned invalid comment data")
                    metadata_size += len(archive_comment)
                max_members = (
                    limits.max_members
                    if limits.max_members is not None
                    else DEFAULT_MAX_ARCHIVE_MEMBERS
                )
                if entry_count > max_members:
                    raise HandoffError(
                        f"archive member count {entry_count} exceeds limit "
                        f"{max_members}"
                    )
                if (
                    limits.max_metadata_bytes is not None
                    and metadata_size > limits.max_metadata_bytes
                ):
                    raise HandoffError(
                        f"archive metadata size {metadata_size} exceeds limit "
                        f"{limits.max_metadata_bytes}"
                    )

                with zipfile.ZipFile(archive_source, "r") as archive:
                    infos = archive.infolist()
                    if len(infos) > max_members:
                        raise HandoffError(
                            f"archive member count {len(infos)} exceeds limit "
                            f"{max_members}"
                        )
                    for info in infos:
                        mode = info.external_attr >> 16
                        unix_type = stat.S_IFMT(mode)
                        if unix_type == stat.S_IFLNK:
                            raise HandoffError(f"symbolic link archive member: {info.filename}")
                        if unix_type not in (0, stat.S_IFREG, stat.S_IFDIR):
                            raise HandoffError(f"special archive member: {info.filename}")
                        name_says_directory = info.is_dir()
                        mode_says_directory = unix_type == stat.S_IFDIR
                        if name_says_directory != mode_says_directory and unix_type != 0:
                            raise HandoffError(f"directory mode mismatch: {info.filename}")
                        kind = "directory" if name_says_directory or mode_says_directory else "file"
                        normalized = _validate_normalized_archive_path(info.filename)
                        member = ArchiveMember(
                            normalized,
                            kind,
                            int(info.file_size),
                            int(info.compress_size),
                        )
                        members.append(member)
                        if kind == "file":
                            total_size += member.size
                            if (
                                limits.max_total_bytes is not None
                                and total_size > limits.max_total_bytes
                            ):
                                raise HandoffError(
                                    f"archive uncompressed file size {total_size} exceeds "
                                    f"limit {limits.max_total_bytes}"
                                )
                            if (
                                limits.max_member_bytes is not None
                                and member.size > limits.max_member_bytes
                            ):
                                raise HandoffError(
                                    f"archive member {normalized} size {member.size} exceeds "
                                    f"limit {limits.max_member_bytes}"
                                )
                            if _looks_nested(normalized):
                                nested_archives.append(normalized)
                    _check_member_collisions(members)
                    compressed_size = sum(
                        member.compressed_size or 0
                        for member in members
                        if member.kind == "file"
                    )
                    if (
                        limits.max_compression_ratio is not None
                        and compressed_size > 0
                        and total_size / compressed_size > limits.max_compression_ratio
                    ):
                        raise HandoffError(
                            f"archive compression ratio {total_size / compressed_size:.2f} "
                            f"exceeds limit {limits.max_compression_ratio:.2f}"
                        )
                    for info in infos:
                        if info.is_dir():
                            continue
                        with archive.open(info, "r") as source:
                            while source.read(1024 * 1024):
                                pass
            else:
                if limits.max_compression_ratio is not None:
                    raise HandoffError(
                        "compression-ratio limits are not supported for TAR archives"
                    )
                archive_source.seek(0)
                pax_metadata_bytes = 0
                max_metadata_bytes = limits.max_metadata_bytes

                class BoundedTarInfo(tarfile.TarInfo):
                    def _proc_pax(self, tarfile_object):
                        nonlocal pax_metadata_bytes
                        padded_size = self._block(self.size)
                        next_size = pax_metadata_bytes + padded_size
                        if (
                            max_metadata_bytes is not None
                            and next_size > max_metadata_bytes
                        ):
                            raise HandoffError(
                                f"archive metadata size {next_size} exceeds limit "
                                f"{max_metadata_bytes}"
                            )
                        pax_metadata_bytes = next_size
                        return super()._proc_pax(tarfile_object)

                try:
                    archive_context = tarfile.open(
                        fileobj=archive_source,
                        mode="r:*",
                        tarinfo=BoundedTarInfo,
                    )
                except tarfile.TarError as error:
                    raise HandoffError("unsupported or invalid archive") from error
                max_members = (
                    limits.max_members
                    if limits.max_members is not None
                    else DEFAULT_MAX_ARCHIVE_MEMBERS
                )
                metadata_size = 0
                with archive_context as archive:
                    for info in archive:
                        if len(members) >= max_members:
                            raise HandoffError(
                                f"archive member count exceeds limit {max_members}"
                            )
                        metadata_size += 512
                        try:
                            name_bytes = len(info.name.encode("utf-8"))
                        except UnicodeEncodeError:
                            name_bytes = len(info.name) * 4
                        metadata_size += name_bytes
                        for key, value in info.pax_headers.items():
                            metadata_size += len(str(key).encode("utf-8", "replace"))
                            metadata_size += len(str(value).encode("utf-8", "replace"))
                        if (
                            limits.max_metadata_bytes is not None
                            and metadata_size > limits.max_metadata_bytes
                        ):
                            raise HandoffError(
                                f"archive metadata size {metadata_size} exceeds limit "
                                f"{limits.max_metadata_bytes}"
                            )
                        if info.issym():
                            raise HandoffError(f"symbolic link archive member: {info.name}")
                        if info.islnk():
                            raise HandoffError(f"hardlink archive member: {info.name}")
                        if info.isdir():
                            kind = "directory"
                        elif info.isfile():
                            kind = "file"
                        else:
                            raise HandoffError(f"special archive member: {info.name}")
                        normalized = _validate_normalized_archive_path(info.name)
                        member = ArchiveMember(normalized, kind, int(info.size), None)
                        members.append(member)
                        if kind == "file":
                            total_size += member.size
                            if (
                                limits.max_total_bytes is not None
                                and total_size > limits.max_total_bytes
                            ):
                                raise HandoffError(
                                    f"archive uncompressed file size {total_size} exceeds "
                                    f"limit {limits.max_total_bytes}"
                                )
                            if (
                                limits.max_member_bytes is not None
                                and member.size > limits.max_member_bytes
                            ):
                                raise HandoffError(
                                    f"archive member {normalized} size {member.size} exceeds "
                                    f"limit {limits.max_member_bytes}"
                                )
                            if _looks_nested(normalized):
                                nested_archives.append(normalized)
                            source = archive.extractfile(info)
                            if source is not None:
                                with source:
                                    while source.read(1024 * 1024):
                                        pass
    except (
        zipfile.BadZipFile,
        tarfile.TarError,
        EOFError,
        OSError,
        RuntimeError,
        NotImplementedError,
    ) as error:
        raise HandoffError(f"corrupt or unreadable archive: {type(error).__name__}") from error

    _check_member_collisions(members)
    if limits.max_total_bytes is not None and total_size > limits.max_total_bytes:
        raise HandoffError(
            f"archive uncompressed file size {total_size} exceeds limit "
            f"{limits.max_total_bytes}"
        )
    if limits.max_compression_ratio is not None:
        zip_members = [member for member in members if member.compressed_size is not None]
        compressed = sum(member.compressed_size or 0 for member in zip_members)
        if compressed > 0:
            ratio = total_size / compressed
            if ratio > limits.max_compression_ratio:
                raise HandoffError(
                    f"archive compression ratio {ratio:.2f} exceeds limit "
                    f"{limits.max_compression_ratio:.2f}"
                )

    return {
        "member_count": len(members),
        "file_count": sum(member.kind == "file" for member in members),
        "directory_count": sum(member.kind == "directory" for member in members),
        "uncompressed_file_bytes": total_size,
        "nested_archive_members": sorted(nested_archives),
        "members": [
            {
                "path": member.path,
                "kind": member.kind,
                "size": member.size,
            }
            for member in members
        ],
    }


def _looks_nested(path: str) -> bool:
    lower = path.casefold()
    return lower.endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz", ".7z"))


def validate_manifest(value: object) -> dict:
    if not isinstance(value, dict):
        raise HandoffError("manifest must be a JSON object")
    if set(value) != {"schema_version", "artifacts"}:
        raise HandoffError("manifest must contain exactly schema_version and artifacts")
    if type(value["schema_version"]) is not int or value["schema_version"] != MANIFEST_VERSION:
        raise HandoffError("unsupported manifest schema version")
    if not isinstance(value["artifacts"], list):
        raise HandoffError("manifest artifacts must be a list")
    if len(value["artifacts"]) > DEFAULT_MAX_MANIFEST_ARTIFACTS:
        raise HandoffError(
            f"manifest artifact count exceeds limit {DEFAULT_MAX_MANIFEST_ARTIFACTS}"
        )

    required = {
        "artifact_id",
        "benchmark",
        "original_filename",
        "artifact_type",
        "source",
        "retrieval_timestamp",
        "file_size_bytes",
        "sha256",
        "version_or_commit",
        "license_or_access_restriction",
        "classification",
        "verification_status",
        "redistribution_allowed",
        "secret_or_salt_included",
    }
    identifiers: set[str] = set()
    names: set[str] = set()
    text_characters = 0
    string_fields = (
        "artifact_id",
        "benchmark",
        "original_filename",
        "artifact_type",
        "source",
        "retrieval_timestamp",
        "sha256",
        "version_or_commit",
        "license_or_access_restriction",
        "classification",
        "verification_status",
    )
    for index, artifact in enumerate(value["artifacts"]):
        if not isinstance(artifact, dict) or set(artifact) != required:
            raise HandoffError(
                f"manifest artifact {index} must contain exactly the required fields"
            )
        for key in ("artifact_id", "benchmark", "original_filename", "artifact_type",
                    "source", "license_or_access_restriction", "classification",
                    "verification_status"):
            if type(artifact[key]) is not str:
                raise HandoffError(f"manifest artifact {index} field {key} must be a string")
        text_characters += sum(
            len(artifact[key])
            for key in string_fields
            if isinstance(artifact[key], str)
        )
        if text_characters > DEFAULT_MAX_MANIFEST_TEXT_CHARS:
            raise HandoffError(
                f"manifest text size exceeds limit {DEFAULT_MAX_MANIFEST_TEXT_CHARS}"
            )
        for key in string_fields:
            if isinstance(artifact[key], str):
                try:
                    artifact[key].encode("utf-8")
                except UnicodeEncodeError as error:
                    raise HandoffError(
                        f"manifest artifact {index} field {key} must contain valid Unicode"
                    ) from error
        if not artifact["artifact_id"]:
            raise HandoffError(f"manifest artifact {index} has an empty artifact_id")
        if artifact["artifact_id"] in identifiers:
            raise HandoffError(f"duplicate artifact_id: {artifact['artifact_id']}")
        identifiers.add(artifact["artifact_id"])
        filename = _validate_manifest_filename(artifact["original_filename"])
        if filename in names:
            raise HandoffError(
                f"duplicate original_filename: {filename}"
            )
        names.add(filename)
        if artifact["classification"] not in CLASSIFICATIONS:
            raise HandoffError(
                f"unsupported classification: {artifact['classification']}"
            )
        if type(artifact["redistribution_allowed"]) is not bool:
            raise HandoffError(
                f"manifest artifact {index} redistribution_allowed must be boolean"
            )
        if type(artifact["secret_or_salt_included"]) is not bool:
            raise HandoffError(
                f"manifest artifact {index} secret_or_salt_included must be boolean"
            )
        for nullable in ("retrieval_timestamp", "file_size_bytes", "sha256",
                         "version_or_commit"):
            if artifact[nullable] is not None and not isinstance(artifact[nullable],
                                                                 (str if nullable != "file_size_bytes" else int)):
                raise HandoffError(
                    f"manifest artifact {index} field {nullable} has invalid type"
                )
        if artifact["file_size_bytes"] is not None:
            if type(artifact["file_size_bytes"]) is not int or artifact["file_size_bytes"] < 0:
                raise HandoffError(
                    f"manifest artifact {index} file_size_bytes must be non-negative"
                )
            digits = str(artifact["file_size_bytes"])
            if len(digits) > 19:
                raise HandoffError(
                    f"manifest artifact {index} file_size_bytes exceeds the 19-digit limit"
                )
        if artifact["sha256"] is not None:
            digest = artifact["sha256"]
            if (
                type(digest) is not str
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)
            ):
                raise HandoffError(
                    f"manifest artifact {index} sha256 must be lowercase hexadecimal"
                )
    return value


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise HandoffError("manifest contains a duplicate JSON key")
        result[key] = value
    return result


def _parse_manifest_integer(value: str) -> int:
    digits = value[1:] if value.startswith("-") else value
    if len(digits) > 19:
        raise HandoffError("manifest integer exceeds the 19-digit limit")
    return int(value, 10)


def _check_manifest_json_depth(text: str) -> None:
    depth = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > MAX_MANIFEST_JSON_DEPTH:
                raise HandoffError(
                    f"manifest JSON nesting exceeds limit {MAX_MANIFEST_JSON_DEPTH}"
                )
        elif character in "]}":
            depth -= 1


def _load_manifest(path: Path) -> object:
    with _open_regular_file(path, "manifest") as source:
        contents = source.read(DEFAULT_MAX_MANIFEST_BYTES + 1)
    if len(contents) > DEFAULT_MAX_MANIFEST_BYTES:
        raise HandoffError(
            f"manifest size exceeds limit {DEFAULT_MAX_MANIFEST_BYTES}"
        )
    try:
        text = contents.decode("utf-8")
        _check_manifest_json_depth(text)
        return json.loads(
            text,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_int=_parse_manifest_integer,
        )
    except RecursionError as error:
        raise HandoffError("manifest JSON nesting exceeds the parser limit") from error


def verify_manifest(manifest: dict, artifact_root: Path) -> dict:
    validate_manifest(manifest)
    results = []
    duplicates: dict[str, str] = {}
    root_descriptor = None
    if os.name == "posix":
        root_descriptor = _open_directory_descriptor(artifact_root)
        try:
            if not stat.S_ISDIR(os.fstat(root_descriptor).st_mode):
                raise HandoffError("artifact_root must be a directory")
        except BaseException:
            os.close(root_descriptor)
            raise
        root = Path(os.path.abspath(artifact_root))
    else:
        _reject_windows_reparse_components(artifact_root)
        root = artifact_root.resolve(strict=True)
        if not root.is_dir():
            raise HandoffError("artifact_root must be a directory")
    for artifact in manifest["artifacts"]:
        digest = None
        size = None
        filename = _validate_manifest_filename(artifact["original_filename"])
        path = root / filename
        if artifact["file_size_bytes"] is None and artifact["sha256"] is None:
            status = "PENDING"
        elif not path.exists():
            status = "MISSING"
        else:
            try:
                if os.name == "posix" and root_descriptor is not None:
                    descriptor = _open_relative_regular_file_descriptor(
                        root_descriptor,
                        filename,
                        "manifest artifact",
                    )
                else:
                    descriptor = _open_regular_file_descriptor(
                        path, "manifest artifact"
                    )
            except HandoffError as error:
                if isinstance(error.__cause__, FileNotFoundError):
                    status = "MISSING"
                    digest = None
                    size = None
                    results.append({
                        "artifact_id": artifact["artifact_id"],
                        "status": status,
                        "sha256": None,
                        "file_size_bytes": None,
                    })
                    continue
                if root_descriptor is not None:
                    os.close(root_descriptor)
                    root_descriptor = None
                raise HandoffError(f"cannot open manifest artifact: {filename}") from error
            try:
                try:
                    metadata = os.fstat(descriptor)
                    if not stat.S_ISREG(metadata.st_mode):
                        raise HandoffError(
                            f"manifest artifact must be a regular file: {filename}"
                        )
                    if metadata.st_nlink != 1:
                        raise HandoffError(
                            f"manifest artifact must have exactly one hard link: {filename}"
                        )
                    size = metadata.st_size
                    digest_obj = hashlib.sha256()
                    with os.fdopen(descriptor, "rb", closefd=False) as source:
                        for chunk in iter(lambda: source.read(1024 * 1024), b""):
                            digest_obj.update(chunk)
                    digest = digest_obj.hexdigest()
                except BaseException:
                    if root_descriptor is not None:
                        os.close(root_descriptor)
                        root_descriptor = None
                    raise
            finally:
                os.close(descriptor)
            size_match = artifact["file_size_bytes"] is None or size == artifact["file_size_bytes"]
            digest_match = artifact["sha256"] is None or digest == artifact["sha256"]
            if digest_match and size_match:
                status = "HASH_COMPUTED — AUTHENTICITY_NOT_INDEPENDENTLY_ESTABLISHED"
            else:
                status = "INTEGRITY_MISMATCH"
                if size != artifact["file_size_bytes"] and artifact["file_size_bytes"] is not None:
                    status += ": size mismatch"
                if artifact["sha256"] is not None and digest != artifact["sha256"]:
                    status += ": sha256 mismatch"
            if digest in duplicates and duplicates[digest] != artifact["original_filename"]:
                status += ": duplicate hash"
            duplicates[digest] = artifact["original_filename"]
        results.append({
            "artifact_id": artifact["artifact_id"],
            "status": status,
            "sha256": digest if "digest" in locals() else None,
            "file_size_bytes": size if "size" in locals() else None,
        })
    if root_descriptor is not None:
        os.close(root_descriptor)
        root_descriptor = None
    return {"schema_version": MANIFEST_VERSION, "results": results}


def _parse_limits(arguments: argparse.Namespace) -> ArchiveLimits:
    return ArchiveLimits(
        max_members=(
            arguments.max_members
            if arguments.max_members is not None
            else DEFAULT_MAX_ARCHIVE_MEMBERS
        ),
        max_member_bytes=(
            arguments.max_member_bytes
            if arguments.max_member_bytes is not None
            else DEFAULT_MAX_MEMBER_BYTES
        ),
        max_total_bytes=(
            arguments.max_total_bytes
            if arguments.max_total_bytes is not None
            else DEFAULT_MAX_TOTAL_BYTES
        ),
        max_compression_ratio=arguments.max_compression_ratio,
        max_archive_bytes=(
            arguments.max_archive_bytes
            if arguments.max_archive_bytes is not None
            else DEFAULT_MAX_ARCHIVE_BYTES
        ),
        max_metadata_bytes=(
            arguments.max_metadata_bytes
            if arguments.max_metadata_bytes is not None
            else DEFAULT_MAX_ARCHIVE_METADATA_BYTES
        ),
    )


def _add_limit_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max-members", type=int)
    parser.add_argument("--max-member-bytes", type=int)
    parser.add_argument("--max-total-uncompressed-bytes", dest="max_total_bytes", type=int)
    parser.add_argument("--max-compression-ratio", type=float)
    parser.add_argument("--max-archive-bytes", type=int)
    parser.add_argument("--max-metadata-bytes", type=int)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only competition artifact manifest and archive inspection."
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    inspect = subcommands.add_parser("inspect-archive")
    inspect.add_argument("archive", type=Path)
    _add_limit_arguments(inspect)

    verify = subcommands.add_parser("verify-manifest")
    verify.add_argument("manifest", type=Path)
    verify.add_argument("artifact_root", type=Path)

    hash_command = subcommands.add_parser("hash")
    hash_command.add_argument("artifact", type=Path)

    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "inspect-archive":
            report = inspect_archive(arguments.archive, _parse_limits(arguments))
        elif arguments.command == "verify-manifest":
            manifest = _load_manifest(arguments.manifest)
            report = verify_manifest(manifest, arguments.artifact_root)
        else:
            path = arguments.artifact
            if not path.is_file():
                raise HandoffError("artifact path must refer to a regular file")
            report = {
                "filename": path.name,
                "file_size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "verification_status":
                    "HASH_COMPUTED — AUTHENTICITY_NOT_INDEPENDENTLY_ESTABLISHED",
            }
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))
        return 0
    except (HandoffError, json.JSONDecodeError, UnicodeDecodeError, OSError) as error:
        print(f"artifact handoff failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
