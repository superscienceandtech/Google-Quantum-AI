import contextlib
import io
import json
import os
import tarfile
import tempfile
import unittest
import zipfile
import stat
from pathlib import Path
from unittest.mock import patch

from tools import artifact_handoff
from tools.artifact_handoff import (
    ArchiveLimits,
    HandoffError,
    inspect_archive,
    sha256_file,
    validate_manifest,
    verify_manifest,
)


def valid_artifact_record():
    return {
        "artifact_id": "artifact-1",
        "benchmark": "shared",
        "original_filename": "artifact.bin",
        "artifact_type": "official_competition",
        "source": "test",
        "retrieval_timestamp": None,
        "file_size_bytes": None,
        "sha256": None,
        "version_or_commit": None,
        "license_or_access_restriction": "unknown",
        "classification": "locally_generated",
        "verification_status": "LOCAL",
        "redistribution_allowed": False,
        "secret_or_salt_included": False,
    }


class ArtifactHandoffTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative replacement test")
    def test_hash_rejects_parent_directory_replacement_at_open(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            parent = root / "parent"
            parent.mkdir()
            moved = root / "moved"
            replacement = root / "replacement"
            replacement.mkdir()
            source = parent / "artifact.bin"
            source.write_bytes(b"trusted")
            (replacement / "artifact.bin").write_bytes(b"outside")
            real_open = os.open
            replaced = False

            def replace_parent_before_open(path, flags, *args, **kwargs):
                nonlocal replaced
                if path == "parent" and not replaced:
                    replaced = True
                    os.rename(parent, moved)
                    os.symlink(replacement, parent, target_is_directory=True)
                return real_open(path, flags, *args, **kwargs)

            dir_fd_functions = os.supports_dir_fd
            with patch(
                "tools.artifact_handoff.os.open",
                side_effect=replace_parent_before_open,
            ) as patched_open:
                with patch(
                    "tools.artifact_handoff.os.supports_dir_fd",
                    dir_fd_functions | {patched_open},
                ):
                    with self.assertRaises(HandoffError):
                        sha256_file(source)

            self.assertTrue(replaced)

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative replacement test")
    def test_manifest_stays_in_opened_root_if_root_is_replaced_before_file_open(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "artifacts"
            root.mkdir()
            (root / "artifact.bin").write_bytes(b"trusted")
            moved = root.with_name("moved")
            replacement = root.with_name("replacement")
            replacement.mkdir()
            (replacement / "artifact.bin").write_bytes(b"outside")
            manifest = {
                "schema_version": 1,
                "artifacts": [{
                    "artifact_id": "artifact-1",
                    "benchmark": "shared",
                    "original_filename": "artifact.bin",
                    "artifact_type": "official_competition",
                    "source": "test",
                    "retrieval_timestamp": None,
                    "file_size_bytes": 7,
                    "sha256": None,
                    "version_or_commit": None,
                    "license_or_access_restriction": "unknown",
                    "classification": "locally_generated",
                    "verification_status": "LOCAL",
                    "redistribution_allowed": False,
                    "secret_or_salt_included": False,
                }],
            }
            real_open = os.open
            replaced = False

            def replace_root_before_file_open(path, flags, *args, **kwargs):
                nonlocal replaced
                if path == "artifact.bin" and kwargs.get("dir_fd") is not None and not replaced:
                    replaced = True
                    os.rename(root, moved)
                    os.symlink(replacement, root, target_is_directory=True)
                return real_open(path, flags, *args, **kwargs)

            dir_fd_functions = os.supports_dir_fd
            with patch(
                "tools.artifact_handoff.os.open",
                side_effect=replace_root_before_file_open,
            ) as patched_open:
                with patch(
                    "tools.artifact_handoff.os.supports_dir_fd",
                    dir_fd_functions | {patched_open},
                ):
                    report = verify_manifest(manifest, root)

            self.assertTrue(replaced)
            self.assertEqual(
                report["results"][0]["status"],
                "HASH_COMPUTED — AUTHENTICITY_NOT_INDEPENDENTLY_ESTABLISHED",
            )
            self.assertEqual(report["results"][0]["file_size_bytes"], 7)

    def test_tar_metadata_limit_is_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metadata.tar"
            with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as archive:
                info = tarfile.TarInfo("payload")
                info.pax_headers["comment"] = "x" * 4096
                info.size = 1
                archive.addfile(info, io.BytesIO(b"x"))

            with patch.object(
                tarfile.TarInfo,
                "_proc_pax",
                side_effect=AssertionError("oversized PAX metadata was parsed"),
            ):
                with self.assertRaisesRegex(HandoffError, "metadata"):
                    inspect_archive(path, ArchiveLimits(max_metadata_bytes=64))

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative replacement test")
    def test_manifest_rejects_parent_directory_replacement_at_open(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "artifacts"
            root.mkdir()
            (root / "artifact.bin").write_bytes(b"trusted")
            moved = root.with_name("moved")
            replacement = root.with_name("replacement")
            replacement.mkdir()
            (replacement / "artifact.bin").write_bytes(b"outside")
            manifest = {
                "schema_version": 1,
                "artifacts": [{
                    "artifact_id": "artifact-1",
                    "benchmark": "shared",
                    "original_filename": "artifact.bin",
                    "artifact_type": "official_competition",
                    "source": "test",
                    "retrieval_timestamp": None,
                    "file_size_bytes": 6,
                    "sha256": None,
                    "version_or_commit": None,
                    "license_or_access_restriction": "unknown",
                    "classification": "locally_generated",
                    "verification_status": "LOCAL",
                    "redistribution_allowed": False,
                    "secret_or_salt_included": False,
                }],
            }
            real_open = os.open
            replaced = False

            def replace_root_before_open(path, flags, *args, **kwargs):
                nonlocal replaced
                if path == "artifacts" and not replaced:
                    replaced = True
                    os.rename(root, moved)
                    os.symlink(replacement, root, target_is_directory=True)
                return real_open(path, flags, *args, **kwargs)

            dir_fd_functions = os.supports_dir_fd
            with patch(
                "tools.artifact_handoff.os.open",
                side_effect=replace_root_before_open,
            ) as patched_open:
                with patch(
                    "tools.artifact_handoff.os.supports_dir_fd",
                    dir_fd_functions | {patched_open},
                ):
                    with self.assertRaises(HandoffError):
                        verify_manifest(manifest, root)
            self.assertTrue(replaced)

    def test_hash_rejects_filesystem_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.bin"
            target.write_bytes(b"artifact")
            link = root / "link.bin"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"filesystem symlinks are unavailable: {error}")

            with self.assertRaisesRegex(HandoffError, "symbolic link"):
                sha256_file(link)

    def test_archive_inspection_rejects_filesystem_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.zip"
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("payload", b"data")
            link = root / "link.zip"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"filesystem symlinks are unavailable: {error}")

            with self.assertRaisesRegex(HandoffError, "symbolic link"):
                inspect_archive(link)

    def test_zip_member_limit_is_checked_before_metadata_is_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "many.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("one", b"1")
                archive.writestr("two", b"2")

            with patch.object(
                zipfile.ZipFile,
                "_RealGetContents",
                side_effect=AssertionError("ZIP metadata was loaded"),
            ):
                with self.assertRaisesRegex(HandoffError, "member count"):
                    inspect_archive(path, ArchiveLimits(max_members=1))

    def test_archive_byte_limit_is_checked_before_inspection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "limited.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("payload", b"x" * 128)

            with self.assertRaisesRegex(HandoffError, "archive size"):
                inspect_archive(path, ArchiveLimits(max_archive_bytes=16))

    def test_zip_archive_comment_contributes_to_metadata_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "comment.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("payload", b"x")
                archive.comment = b"c" * 4096

            with self.assertRaisesRegex(HandoffError, "metadata"):
                inspect_archive(path, ArchiveLimits(max_metadata_bytes=128))

    def test_zip_metadata_limit_is_checked_before_metadata_is_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metadata.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("payload", b"x")

            with patch.object(
                zipfile.ZipFile,
                "_RealGetContents",
                side_effect=AssertionError("ZIP metadata was loaded"),
            ):
                with self.assertRaisesRegex(HandoffError, "metadata size"):
                    inspect_archive(path, ArchiveLimits(max_metadata_bytes=1))

    def test_zip_compression_ratio_is_checked_before_member_decompression(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "compressed.zip"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("payload", b"x" * 100_000)

            with patch.object(
                zipfile.ZipFile,
                "open",
                side_effect=AssertionError("member content was decompressed"),
            ):
                with self.assertRaisesRegex(HandoffError, "compression ratio"):
                    inspect_archive(path, ArchiveLimits(max_compression_ratio=2))

    def test_tar_member_limit_is_enforced_during_iteration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "many.tar"
            with tarfile.open(path, "w") as archive:
                for name in ("one", "two"):
                    info = tarfile.TarInfo(name)
                    info.size = 1
                    archive.addfile(info, io.BytesIO(b"x"))

            with patch.object(
                tarfile.TarFile,
                "getmembers",
                side_effect=AssertionError("TAR members were eagerly loaded"),
            ):
                with self.assertRaisesRegex(HandoffError, "member count"):
                    inspect_archive(path, ArchiveLimits(max_members=1))

    def test_tar_duplicate_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.tar"
            with tarfile.open(path, "w") as archive:
                for _ in range(2):
                    info = tarfile.TarInfo("duplicate")
                    info.size = 1
                    archive.addfile(info, io.BytesIO(b"x"))

            with self.assertRaisesRegex(HandoffError, "duplicate archive path"):
                inspect_archive(path)

    def test_hash_is_deterministic_and_reads_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.bin"
            path.write_bytes(b"artifact")
            before = path.read_bytes()
            digest = sha256_file(path)
            self.assertEqual(digest, sha256_file(path))
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(len(digest), 64)

    def test_empty_archive_is_inspected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.zip"
            with zipfile.ZipFile(path, "w"):
                pass
            report = inspect_archive(path)
            self.assertEqual(report["member_count"], 0)
            self.assertEqual(report["uncompressed_file_bytes"], 0)

    def test_invalid_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.zip"
            path.write_bytes(b"not an archive")
            with self.assertRaises(HandoffError):
                inspect_archive(path)

    def test_zip_traversal_absolute_duplicate_and_collisions_are_rejected(self):
        unsafe_names = (
            "../escape",
            "/absolute",
            "C:/drive",
            "folder\\\\file",
            "duplicate",
        )
        for name in unsafe_names:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "unsafe.zip"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr(name, b"x")
                if name == "duplicate":
                    with zipfile.ZipFile(path, "a") as archive:
                        archive.writestr(name, b"y")
                with self.assertRaises(HandoffError):
                    inspect_archive(path)

    def test_zip_symlink_hardlink_and_special_entries_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "symlink.zip"
            with zipfile.ZipFile(path, "w") as archive:
                info = zipfile.ZipInfo("link")
                info.external_attr = (0o120777 & 0xFFFF) << 16
                archive.writestr(info, "../target")
            with self.assertRaisesRegex(HandoffError, "symbolic link"):
                inspect_archive(path)

    def test_zip_file_directory_collision_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "collision.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("node", b"x")
                archive.writestr("node/child", b"y")
            with self.assertRaises(HandoffError):
                inspect_archive(path)

    def test_casefolding_collision_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "case.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("File", b"x")
                archive.writestr("file", b"y")
            with self.assertRaises(HandoffError):
                inspect_archive(path)

    def test_member_count_and_size_limits_are_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "limited.zip"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("one", b"x" * 1024)
                archive.writestr("two", b"y")
            with self.assertRaises(HandoffError):
                inspect_archive(path, ArchiveLimits(max_members=1))
            with self.assertRaises(HandoffError):
                inspect_archive(path, ArchiveLimits(max_member_bytes=512))
            with self.assertRaises(HandoffError):
                inspect_archive(path, ArchiveLimits(max_total_bytes=1024))

    def test_corrupt_compressed_content_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corrupt.zip"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("payload", b"x" * 100)
            data = bytearray(path.read_bytes())
            data[len(data) // 2] ^= 0xFF
            path.write_bytes(data)
            with self.assertRaises(HandoffError):
                inspect_archive(path)

    def test_tar_traversal_symlink_and_hardlink_are_rejected(self):
        for kind in ("traversal", "symlink", "hardlink"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / f"{kind}.tar"
                with tarfile.open(path, "w") as archive:
                    info = tarfile.TarInfo(
                        "../escape" if kind == "traversal" else "link"
                    )
                    if kind == "symlink":
                        info.type = tarfile.SYMTYPE
                        info.linkname = "../target"
                        archive.addfile(info)
                    elif kind == "hardlink":
                        info.type = tarfile.LNKTYPE
                        info.linkname = "target"
                        archive.addfile(info)
                    else:
                        info.size = 1
                        archive.addfile(info, io.BytesIO(b"x"))
                with self.assertRaises(HandoffError):
                    inspect_archive(path)

    def test_tar_compression_ratio_option_is_explicitly_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain.tar"
            with tarfile.open(path, "w") as archive:
                info = tarfile.TarInfo("payload")
                info.size = 1
                archive.addfile(info, io.BytesIO(b"x"))
            with self.assertRaisesRegex(
                HandoffError, "not supported for TAR archives"
            ):
                inspect_archive(path, ArchiveLimits(max_compression_ratio=10))

    def test_manifest_validation_and_pending_hash_semantics(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [{
                "artifact_id": "pending-1",
                "benchmark": "shared",
                "original_filename": "missing.bin",
                "artifact_type": "official_competition",
                "source": "authorized participant",
                "retrieval_timestamp": None,
                "file_size_bytes": None,
                "sha256": None,
                "version_or_commit": None,
                "license_or_access_restriction": "unknown",
                "classification": "official_competition",
                "verification_status": "PENDING",
                "redistribution_allowed": False,
                "secret_or_salt_included": False,
            }],
        }
        self.assertEqual(validate_manifest(manifest), manifest)
        with tempfile.TemporaryDirectory() as directory:
            report = verify_manifest(manifest, Path(directory))
            self.assertEqual(report["results"][0]["status"], "PENDING")

    def test_manifest_hash_and_size_mismatch_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "artifact.bin"
            artifact.write_bytes(b"actual")
            manifest = {
                "schema_version": 1,
                "artifacts": [{
                    "artifact_id": "artifact-1",
                    "benchmark": "invsqrt",
                    "original_filename": "artifact.bin",
                    "artifact_type": "official_verifier",
                    "source": "authorized participant",
                    "retrieval_timestamp": "2026-11-20T00:00:00Z",
                    "file_size_bytes": 999,
                    "sha256": "0" * 64,
                    "version_or_commit": "v1",
                    "license_or_access_restriction": "unknown",
                    "classification": "official_verifier",
                    "verification_status": "UNKNOWN",
                    "redistribution_allowed": False,
                    "secret_or_salt_included": False,
                }],
            }
            report = verify_manifest(manifest, root)
            status = report["results"][0]["status"]
            self.assertIn("INTEGRITY_MISMATCH", status)
            self.assertIn("size mismatch", status)
            self.assertIn("sha256 mismatch", status)

    def test_malformed_manifest_fields_are_rejected(self):
        for mutate in (
            lambda value: value.update(schema_version=2),
            lambda value: value.update(extra=True),
        ):
            manifest = {"schema_version": 1, "artifacts": []}
            mutate(manifest)
            with self.assertRaises(HandoffError):
                validate_manifest(manifest)

    def test_manifest_loader_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                '{"schema_version":1,"schema_version":1,"artifacts":[]}',
                encoding="utf-8",
            )
            artifact_root = root / "artifacts"
            artifact_root.mkdir()
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = artifact_handoff.main([
                    "verify-manifest", str(manifest_path), str(artifact_root)
                ])

        self.assertEqual(result, 2)
        self.assertIn("duplicate", stderr.getvalue())

    def test_manifest_loader_rejects_input_over_byte_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                '{"schema_version":1,"artifacts":[]}', encoding="utf-8"
            )
            artifact_root = root / "artifacts"
            artifact_root.mkdir()
            stderr = io.StringIO()
            with patch.object(artifact_handoff, "DEFAULT_MAX_MANIFEST_BYTES", 16):
                with contextlib.redirect_stderr(stderr):
                    result = artifact_handoff.main([
                        "verify-manifest", str(manifest_path), str(artifact_root)
                    ])

        self.assertEqual(result, 2)
        self.assertIn("manifest size", stderr.getvalue())

    def test_manifest_loader_rejects_excessively_long_integers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            artifact = valid_artifact_record()
            artifact["file_size_bytes"] = 10**19
            manifest_path.write_text(
                json.dumps({"schema_version": 1, "artifacts": [artifact]}),
                encoding="utf-8",
            )
            artifact_root = root / "artifacts"
            artifact_root.mkdir()
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = artifact_handoff.main([
                    "verify-manifest", str(manifest_path), str(artifact_root)
                ])

        self.assertEqual(result, 2)
        self.assertIn("19-digit", stderr.getvalue())

    def test_manifest_loader_rejects_excessive_json_nesting_before_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            manifest_path.write_text("[[[[0]]]]", encoding="utf-8")
            artifact_root = root / "artifacts"
            artifact_root.mkdir()
            stderr = io.StringIO()
            with patch.object(
                artifact_handoff.json,
                "loads",
                side_effect=AssertionError("excessively nested JSON was decoded"),
            ):
                with contextlib.redirect_stderr(stderr):
                    result = artifact_handoff.main([
                        "verify-manifest", str(manifest_path), str(artifact_root)
                    ])

        self.assertEqual(result, 2)
        self.assertIn("nesting", stderr.getvalue())

    def test_manifest_loader_ignores_brackets_inside_json_strings(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [valid_artifact_record()],
        }
        manifest["artifacts"][0]["source"] = 'source with [brackets] and {braces} and "quotes"'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            artifact_root = root / "artifacts"
            artifact_root.mkdir()
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = artifact_handoff.main([
                    "verify-manifest", str(manifest_path), str(artifact_root)
                ])

        self.assertEqual(result, 0)
        self.assertIn('"schema_version":1', stdout.getvalue())

    def test_manifest_api_bounds_artifact_count_and_text_size(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [valid_artifact_record(), valid_artifact_record()],
        }
        with patch.object(artifact_handoff, "DEFAULT_MAX_MANIFEST_ARTIFACTS", 1):
            with self.assertRaisesRegex(HandoffError, "artifact count"):
                validate_manifest(manifest)

        manifest["artifacts"] = [valid_artifact_record()]
        with patch.object(artifact_handoff, "DEFAULT_MAX_MANIFEST_TEXT_CHARS", 1):
            with self.assertRaisesRegex(HandoffError, "text size"):
                validate_manifest(manifest)

    def test_manifest_api_rejects_unbounded_file_size_and_surrogate_text(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [valid_artifact_record()],
        }
        manifest["artifacts"][0]["file_size_bytes"] = 10**19
        with self.assertRaisesRegex(HandoffError, "19-digit"):
            validate_manifest(manifest)

        manifest["artifacts"][0]["file_size_bytes"] = None
        manifest["artifacts"][0]["source"] = "\ud800"
        with self.assertRaisesRegex(HandoffError, "Unicode"):
            validate_manifest(manifest)

    def test_manifest_filename_cannot_escape_artifact_root(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [{
                "artifact_id": "escape",
                "benchmark": "shared",
                "original_filename": "../outside.bin",
                "artifact_type": "official_competition",
                "source": "authorized participant",
                "retrieval_timestamp": None,
                "file_size_bytes": None,
                "sha256": None,
                "version_or_commit": None,
                "license_or_access_restriction": "unknown",
                "classification": "official_competition",
                "verification_status": "PENDING",
                "redistribution_allowed": False,
                "secret_or_salt_included": False,
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(HandoffError):
                verify_manifest(manifest, Path(directory))

    def test_manifest_rejects_hardlinked_artifact(self):
        manifest = {
            "schema_version": 1,
            "artifacts": [{
                "artifact_id": "hardlink",
                "benchmark": "shared",
                "original_filename": "artifact.bin",
                "artifact_type": "official_competition",
                "source": "authorized participant",
                "retrieval_timestamp": None,
                "file_size_bytes": 8,
                "sha256": "c7c5c1d70c5dec4416ab6158afd0b223ef40c29b1dc1f97ed9428b94d4cadb1c",
                "version_or_commit": None,
                "license_or_access_restriction": "unknown",
                "classification": "official_competition",
                "verification_status": "PENDING",
                "redistribution_allowed": False,
                "secret_or_salt_included": False,
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.bin"
            source.write_bytes(b"artifact")
            os.link(source, root / "artifact.bin")
            with self.assertRaisesRegex(HandoffError, "exactly one hard link"):
                verify_manifest(manifest, root)

    def test_boolean_manifest_schema_version_is_rejected(self):
        manifest = {"schema_version": True, "artifacts": []}
        with self.assertRaises(HandoffError):
            validate_manifest(manifest)

    def test_zip_socket_and_directory_mode_mismatches_are_rejected(self):
        for unix_type in (stat.S_IFSOCK, stat.S_IFDIR):
            with self.subTest(unix_type=unix_type), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "special.zip"
                with zipfile.ZipFile(path, "w") as archive:
                    info = zipfile.ZipInfo("member")
                    info.external_attr = (unix_type | 0o755) << 16
                    archive.writestr(info, b"x")
                with self.assertRaises(HandoffError):
                    inspect_archive(path)


if __name__ == "__main__":
    unittest.main()
