import errno
import hashlib
import json
import os
import stat
import subprocess
import sys
import threading
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.compiler_infrastructure import (
    ArtifactIntegrityError,
    ArtifactReference,
    ArtifactStore,
    CompilationRequest,
    CompilationResult,
    CompilationStatus,
    ExecutionContext,
    FailureCategory,
    PosixProcessGroupBackend,
    RunStatus,
    SubprocessCompilerExecutor,
    VerificationRequest,
    VerificationResult,
    VerificationStatus,
    run_compilation,
)

DIR_FD_SUPPORTED = (
    all(
        function in os.supports_dir_fd
        for function in (os.open, os.mkdir, os.link, os.unlink)
    )
    and hasattr(os, "O_NOFOLLOW")
    and hasattr(os, "O_DIRECTORY")
)


class TestDoubleExecutor:
    name = "test-double-executor"
    version = "1"

    def __init__(
        self,
        *,
        raises=False,
        malformed=False,
        artifact_digest=None,
        exception_type=RuntimeError,
        mutate_input=False,
        partial_output=False,
        output_reference_path=None,
        failed=False,
        diagnostics=(),
    ):
        self.raises = raises
        self.malformed = malformed
        self.artifact_digest = artifact_digest
        self.exception_type = exception_type
        self.mutate_input = mutate_input
        self.partial_output = partial_output
        self.output_reference_path = output_reference_path
        self.failed = failed
        self.diagnostics = diagnostics

    def compile(self, request, context):
        if self.mutate_input:
            (context.artifact_root / request.inputs[0].path).write_bytes(b"mutated input")
        if self.partial_output:
            (context.output_dir / "partial.bin").write_bytes(b"partial output")
            raise RuntimeError("partial compile")
        if self.raises:
            raise self.exception_type("test-only executor failure")
        if self.malformed:
            return {"status": "succeeded"}
        if self.failed:
            return CompilationResult(CompilationStatus.FAILED)
        output = context.output_dir / "candidate.bin"
        output.write_bytes(b"candidate artifact")
        digest = self.artifact_digest or hashlib.sha256(output.read_bytes()).hexdigest()
        reference = ArtifactReference(
            self.output_reference_path
            or f"runs/{request.request_id}/outputs/candidate.bin",
            digest,
        )
        return CompilationResult(
            CompilationStatus.SUCCEEDED,
            (reference,),
            self.diagnostics,
        )


class TestDoubleVerifier:
    name = "test-double-verifier"
    version = "1"

    def __init__(
        self,
        status=VerificationStatus.PASSED,
        raises=False,
        malformed=False,
        mutate_output=False,
    ):
        self.status = status
        self.raises = raises
        self.malformed = malformed
        self.mutate_output = mutate_output

    def verify(self, request: VerificationRequest, context):
        if self.mutate_output:
            (context.output_dir / "candidate.bin").write_bytes(b"mutated output")
        if self.raises:
            raise RuntimeError("test-only verifier failure")
        if self.malformed:
            return {"status": "passed"}
        return VerificationResult(self.status)

@unittest.skipUnless(os.name == "nt", "native Windows process job required")
class NativeWindowsProcessBackendTests(unittest.TestCase):
    @staticmethod
    def _kill_reap_and_close(process):
        if process.poll() is None:
            try:
                process.kill()
            except OSError:
                if process.poll() is None:
                    raise
        process.wait(timeout=5)
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()

    def test_windows_popen_creation_flag_environment_matrix(self):
        create_suspended = getattr(subprocess, "CREATE_SUSPENDED", 0x00000004)
        create_new_process_group = getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
        )
        production_options = {
            "cwd": os.fspath(Path.cwd()),
            "env": {},
            "close_fds": True,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "bufsize": 0,
        }
        cases = (
            ("ordinary", {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}, 0, True),
            ("production_no_flags", production_options, 0, True),
            (
                "production_suspended_only",
                production_options,
                create_suspended,
                True,
            ),
            (
                "production_group_only",
                production_options,
                create_new_process_group,
                True,
            ),
            (
                "production_flags",
                production_options,
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_inherited_environment",
                {**production_options, "env": None},
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_system_root_environment",
                {
                    **production_options,
                    "env": {"SystemRoot": os.environ["SystemRoot"]},
                },
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_sentinel_environment",
                {**production_options, "env": {"QAI_TEST_ENV": "1"}},
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_default_cwd",
                {**production_options, "cwd": None},
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_inherited_handles",
                {**production_options, "close_fds": False},
                create_suspended | create_new_process_group,
                True,
            ),
            (
                "production_no_pipes",
                {
                    key: value
                    for key, value in production_options.items()
                    if key not in {"stdin", "stdout", "stderr", "bufsize"}
                },
                create_suspended | create_new_process_group,
                False,
            ),
        )
        outcomes = {}

        for name, options, creationflags, capture_output in cases:
            process = None
            stage = "create"
            try:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-c",
                        "print('matrix-ok')" if capture_output else "pass",
                    ],
                    creationflags=creationflags,
                    **options,
                )
                stage = "run"
                if creationflags & create_suspended:
                    self._kill_reap_and_close(process)
                    outcomes[name] = "created suspended"
                elif capture_output:
                    stdout, stderr = process.communicate(timeout=5)
                    if stdout.splitlines() != [b"matrix-ok"] or stderr:
                        outcomes[name] = (
                            f"unexpected output: stdout={stdout!r}, stderr={stderr!r}"
                        )
                    else:
                        outcomes[name] = "passed"
                else:
                    process.wait(timeout=5)
                    outcomes[name] = (
                        "passed" if process.returncode == 0
                        else f"exit status {process.returncode}"
                    )
            except OSError as error:
                outcomes[name] = (
                    f"{stage} {type(error).__name__}: {error}; "
                    f"winerror={getattr(error, 'winerror', None)}"
                )
            except subprocess.TimeoutExpired as error:
                outcomes[name] = f"{stage} {type(error).__name__}: {error}"
            finally:
                if process is not None:
                    self._kill_reap_and_close(process)

        print(f"Windows subprocess launch matrix: {outcomes!r}")
        self.assertEqual(outcomes["ordinary"], "passed")
        self.assertEqual(
            outcomes["production_inherited_environment"],
            "created suspended",
        )
        self.assertEqual(
            outcomes["production_system_root_environment"],
            "created suspended",
        )

    def test_windows_job_backend_launches_with_inherited_environment(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend = module.WindowsProcessJobBackend()
        process = None
        try:
            process = backend.launch(
                [sys.executable, "-c", "print('job-matrix-ok')"],
                cwd=Path.cwd(),
                environment=os.environ.copy(),
            )
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(stdout.splitlines(), [b"job-matrix-ok"])
            self.assertEqual(stderr, b"")
            self.assertEqual(process.returncode, 0)
        finally:
            if process is not None:
                try:
                    backend.terminate(process)
                finally:
                    self._kill_reap_and_close(process)

    def test_windows_creation_flags_use_suspended_without_breakaway(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend = module.WindowsProcessJobBackend()
        real_popen = subprocess.Popen
        observed = {}
        process = None
        stdout = stderr = b""
        diagnostics = ()

        def inspect_popen(*args, **kwargs):
            observed["creationflags"] = kwargs.get("creationflags", 0)
            observed["env"] = kwargs.get("env")
            observed["cwd"] = kwargs.get("cwd")
            return real_popen(*args, **kwargs)

        try:
            with patch(
                "tools.compiler_infrastructure.subprocess.Popen",
                side_effect=inspect_popen,
            ):
                process = backend.launch(
                    [sys.executable, "-c", "print('ok')"],
                    cwd=Path.cwd(),
                    environment={},
                )
            stdout, stderr = process.communicate(timeout=5)
        finally:
            if process is not None:
                try:
                    diagnostics = backend.terminate(process)
                finally:
                    try:
                        if process.poll() is None:
                            try:
                                process.kill()
                            except OSError:
                                if process.poll() is None:
                                    raise
                    finally:
                        try:
                            process.wait(timeout=5)
                        finally:
                            for pipe in (process.stdin, process.stdout, process.stderr):
                                if pipe is not None:
                                    pipe.close()

        creationflags = observed["creationflags"]
        self.assertTrue(
            creationflags & getattr(subprocess, "CREATE_SUSPENDED", 0x00000004)
        )
        self.assertFalse(
            creationflags & getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0),
            "private Job Object launch must not request breakaway creation",
        )
        self.assertEqual(set(observed["env"]), {"SystemRoot"})
        self.assertEqual(observed["env"]["SystemRoot"], os.environ["SystemRoot"])
        self.assertIsInstance(observed["cwd"], str)
        self.assertEqual(process.returncode, 0)
        self.assertEqual(stdout.splitlines(), [b"ok"])
        self.assertEqual(stderr, b"")
        self.assertTrue(
            any("job" in item.lower() or "reaped" in item.lower()
                for item in diagnostics)
        )

    def test_windows_job_backend_normal_completion_closes_job_handle(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend = module.WindowsProcessJobBackend()
        process = backend.launch(
            [sys.executable, "-c", "print('completed')"],
            cwd=Path.cwd(),
            environment={},
        )
        stdout = process.stdout.read()
        process.wait(timeout=5)
        diagnostics = backend.terminate(process)
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()
        self.assertIn(b"completed", stdout)
        self.assertEqual(process.returncode, 0)
        self.assertTrue(
            any("job" in item.lower() or "reaped" in item.lower()
                for item in diagnostics)
        )

    def test_windows_job_backend_creates_process_suspended_for_assignment(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend = module.WindowsProcessJobBackend()
        real_popen = subprocess.Popen
        observed_creation_flags = []

        def suspended_popen(*args, **kwargs):
            creationflags = kwargs.get("creationflags", 0)
            observed_creation_flags.append(creationflags)
            self.assertTrue(
                creationflags & 0x00000004,
                "child must be created suspended before Job Object assignment",
            )
            return real_popen(*args, **kwargs)

        with patch("tools.compiler_infrastructure.subprocess.Popen", side_effect=suspended_popen):
            process = backend.launch(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                cwd=Path.cwd(),
                environment={},
            )
        self.assertTrue(observed_creation_flags)
        diagnostics = backend.terminate(process)
        process.wait(timeout=5)
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()
        self.assertNotEqual(process.poll(), None)
        self.assertTrue(any("job" in item.lower() for item in diagnostics))

    def test_windows_job_backend_launch_and_terminate(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend_type = getattr(module, "WindowsProcessJobBackend", None)
        if backend_type is None:
            self.fail("WindowsProcessJobBackend is not implemented")
        backend = backend_type()
        process = backend.launch(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=Path.cwd(),
            environment={},
        )
        time.sleep(0.1)
        diagnostics = backend.terminate(process)
        process.wait(timeout=5)
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()
        self.assertNotEqual(process.poll(), None)
        self.assertTrue(any("job" in item.lower() for item in diagnostics))

    def test_windows_job_backend_repeated_execution_closes_resources(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend"],
        )
        backend = module.WindowsProcessJobBackend()
        for index in range(5):
            process = backend.launch(
                [
                    sys.executable,
                    "-c",
                    "import time; time.sleep(30)",
                ],
                cwd=Path.cwd(),
                environment={},
            )
            time.sleep(0.05)
            diagnostics = backend.terminate(process)
            process.wait(timeout=5)
            for pipe in (process.stdin, process.stdout, process.stderr):
                if pipe is not None:
                    pipe.close()
            self.assertNotEqual(process.poll(), None)
            self.assertTrue(
                any("job" in item.lower() or "reaped" in item.lower()
                    for item in diagnostics),
                f"iteration {index} did not report bounded cleanup",
            )

    def test_windows_executor_timeout_stops_immediately_spawned_descendant(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend", "SubprocessCompilerExecutor",
                      "CompilerProcessTimeout"],
        )
        executor = module.SubprocessCompilerExecutor(
            (
                sys.executable,
                "-c",
                (
                    "import subprocess,sys,time;"
                    "subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],"
                    "close_fds=False);"
                    "time.sleep(30)"
                ),
            ),
            "windows-immediate-descendant",
            "test-version",
            timeout_seconds=1.5,
            environment={},
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "outputs"
            output.mkdir()
            context = module.ExecutionContext(root, output, None)
            started = time.monotonic()
            with self.assertRaises(module.CompilerProcessTimeout):
                executor.compile(module.CompilationRequest("windows-immediate-1"), context)
            elapsed = time.monotonic() - started
        self.assertLess(elapsed, 10.0)

    def test_windows_executor_timeout_terminates_attached_descendant(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["WindowsProcessJobBackend", "SubprocessCompilerExecutor",
                      "CompilerProcessTimeout"],
        )
        executor = module.SubprocessCompilerExecutor(
            (
                sys.executable,
                "-c",
                (
                    "import subprocess,sys,time;"
                    "subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']);"
                    "time.sleep(30)"
                ),
            ),
            "windows-test-compiler",
            "test-version",
            timeout_seconds=1.5,
            environment={},
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "outputs"
            output.mkdir()
            context = module.ExecutionContext(root, output, None)
            started = time.monotonic()
            with self.assertRaises(module.CompilerProcessTimeout):
                executor.compile(
                    module.CompilationRequest("windows-job-1"),
                    context,
                )
            elapsed = time.monotonic() - started
        self.assertLess(elapsed, 10.0)

    def test_windows_executor_bounds_blocking_stdout_and_stderr(self):
        module = __import__(
            "tools.compiler_infrastructure",
            fromlist=["SubprocessCompilerExecutor", "InvalidSubprocessResponse"],
        )
        cases = (
            (
                "windows-blocking-stdout-limit",
                "import sys; sys.stdout.buffer.write(b'x' * 1025); sys.stdout.flush()",
                "_MAX_SUBPROCESS_RESPONSE_BYTES",
                1024,
            ),
            (
                "windows-blocking-stderr-limit",
                "import sys; sys.stderr.buffer.write(b'x' * 257); sys.stderr.flush()",
                "_MAX_SUBPROCESS_STDERR_BYTES",
                256,
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "outputs"
            output.mkdir()
            context = module.ExecutionContext(root, output, None)
            for request_id, script, limit_name, limit in cases:
                executor = module.SubprocessCompilerExecutor(
                    (sys.executable, "-c", script),
                    "windows-output-limit",
                    "test-version",
                    timeout_seconds=10,
                    environment={},
                )
                with (
                    patch.object(module.os, "set_blocking", None, create=True),
                    patch.object(module, limit_name, limit),
                ):
                    with self.assertRaises(module.InvalidSubprocessResponse):
                        executor.compile(
                            module.CompilationRequest(request_id),
                            context,
                        )


@unittest.skipUnless(DIR_FD_SUPPORTED, "descriptor-relative filesystem APIs are required")
class CompilerInfrastructureTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name) / "artifacts"
        self.root.mkdir()
        input_path = self.root / "source.bin"
        input_path.write_bytes(b"immutable input")
        self.input_bytes = input_path.read_bytes()
        self.input_reference = ArtifactReference(
            "source.bin", hashlib.sha256(self.input_bytes).hexdigest()
        )
        self.request = CompilationRequest(
            "request-1",
            (self.input_reference,),
            {"mode": "test", "nested": {"values": [1, 2]}},
            seed=17,
        )
        self.store = ArtifactStore(self.root)
        self.addCleanup(self.store.close)

    @staticmethod
    def read_verified(store, reference):
        with store.open_verified(reference) as artifact:
            return artifact.read()

    @staticmethod
    def subprocess_executor(source, *, timeout_seconds=5.0, environment=None):
        return SubprocessCompilerExecutor(
            (sys.executable, "-c", source),
            "python-test-compiler",
            "test-version",
            timeout_seconds=timeout_seconds,
            environment=environment,
        )

    def test_request_validation_and_immutable_options_snapshot(self):
        options = {"nested": {"values": [1, 2]}}
        request = CompilationRequest("valid-1", options=options)
        options["nested"]["values"].append(3)

        self.assertEqual(request.to_dict()["options"]["nested"]["values"], [1, 2])
        with self.assertRaises(TypeError):
            request.options["new"] = "value"
        with self.assertRaises(TypeError):
            request.options["nested"]["new"] = "value"
        for kwargs in (
            {"request_id": "../escape"},
            {"request_id": "valid-2", "seed": True},
            {"request_id": "valid-2", "options": {"nan": float("nan")}},
            {"request_id": "valid-2", "options": {1: "not-string-key"}},
            {"request_id": "valid-2", "options": {"tuple": (1, 2)}},
            {"request_id": "valid-2", "seed": 1 << 4096},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                CompilationRequest(**kwargs)
        nested = "leaf"
        for _ in range(66):
            nested = [nested]
        with self.assertRaises(ValueError):
            CompilationRequest("deep-options", options={"nested": nested})
        with self.assertRaises(ValueError):
            CompilationRequest("long-string", options={"value": "x" * 1_000_001})
        with self.assertRaises(ValueError):
            CompilationRequest("large-integer", options={"value": 1 << 4097})
        with self.assertRaises(ValueError):
            CompilationRequest(
                "too-many-inputs", inputs=(self.input_reference,) * 10_001
            )
        with self.assertRaises(ValueError):
            CompilationRequest.from_dict(
                {
                    **CompilationRequest("many-inputs").to_dict(),
                    "inputs": [
                        self.input_reference.to_dict()
                    ]
                    * 10_001,
                }
            )
        with self.assertRaises(ValueError):
            CompilationResult(
                CompilationStatus.SUCCEEDED,
                artifacts=(self.input_reference,) * 10_001,
            )
        with self.assertRaises(ValueError):
            CompilationResult(
                CompilationStatus.SUCCEEDED, diagnostics=("x" * 1_000_001,)
            )
        with self.assertRaises(ValueError):
            CompilationResult(
                CompilationStatus.SUCCEEDED, diagnostics=("x",) * 1_001
            )
        with self.assertRaises(ValueError):
            VerificationResult(
                VerificationStatus.PASSED, diagnostics=("x" * 600_000, "y" * 600_000)
            )

    def test_unsupported_unicode_surrogate_fails_manifest_serialization(self):
        request = CompilationRequest("surrogate", options={"value": "\ud800"})
        report = run_compilation(
            request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.SERIALIZATION_FAILURE)

    def test_rejects_unsupported_request_version_and_bad_artifact_paths(self):
        with self.assertRaises(ValueError):
            CompilationRequest("valid-1", schema_version=2)
        for path in ("../escape", "/absolute", "folder//file", "C:\\outside"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                ArtifactReference(path, "0" * 64)

    def test_request_json_round_trip_and_strict_schema(self):
        decoded = CompilationRequest.from_dict(self.request.to_dict())

        self.assertEqual(decoded, self.request)
        invalid = self.request.to_dict()
        invalid["unrecognized"] = True
        with self.assertRaises(ValueError):
            CompilationRequest.from_dict(invalid)
        with self.assertRaises(ValueError):
            ArtifactReference.from_dict({"path": 1, "sha256": "0" * 64})
        with self.assertRaises(ValueError):
            ArtifactReference.from_dict(
                {"path": "input.bin", "sha256": "0" * 64, "extra": True}
            )

    def test_valid_executor_and_verifier_complete_lifecycle(self):
        report = run_compilation(
            self.request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertEqual(report.verification.status, VerificationStatus.PASSED)
        self.assertIsNotNone(report.manifest)
        self.assertEqual(Path(report.manifest.path).name, "manifest.json")
        self.assertEqual(self.store.verify(report.manifest), report.manifest.sha256)
        self.assertEqual((self.root / "source.bin").read_bytes(), self.input_bytes)
        self.assertEqual(report.to_dict()["status"], "succeeded")

    def test_subprocess_executor_runs_an_executable_test_workflow(self):
        source = """
import hashlib
import json
import pathlib
import sys

job = json.load(sys.stdin)
output = pathlib.Path(job["output_dir"]) / "candidate.bin"
output.write_bytes(b"subprocess test artifact")
relative = output.relative_to(pathlib.Path(job["artifact_root"])).as_posix()
print(json.dumps({
    "status": "succeeded",
    "artifacts": [{
        "path": relative,
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }],
    "diagnostics": [],
}))
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertEqual(report.verification.status, VerificationStatus.PASSED)
        with self.store.open_verified(report.compilation.artifacts[0]) as artifact:
            self.assertEqual(artifact.read(), b"subprocess test artifact")

    def test_subprocess_executor_supports_repeated_runs(self):
        source = """
import json

print(json.dumps({
    "status": "succeeded",
    "artifacts": [],
    "diagnostics": [],
}))
"""
        executor = self.subprocess_executor(source)
        results = []
        for index in range(2):
            request = CompilationRequest(f"repeat-{index}")
            output_dir = self.store.prepare_run(request.request_id)[1]
            context = ExecutionContext(self.root, output_dir, request.seed)
            results.append(executor.compile(request, context))

        self.assertEqual(
            [result.status for result in results],
            [CompilationStatus.SUCCEEDED, CompilationStatus.SUCCEEDED],
        )

    def test_subprocess_timeout_is_structured_and_manifested(self):
        source = "import time; time.sleep(10)"
        report = run_compilation(
            self.request,
            self.subprocess_executor(source, timeout_seconds=0.1),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.PROCESS_TIMEOUT)
        self.assertIn("cleanup:", report.failure.message)
        manifest = json.loads(self.read_verified(self.store, report.manifest))
        self.assertEqual(manifest["failure"]["category"], "process_timeout")
        self.assertIn("cleanup:", manifest["failure"]["message"])
        self.assertEqual(manifest["reproducibility"]["level"], 0)

    def test_subprocess_timeout_allows_graceful_termination(self):
        marker = Path(self.temporary_directory.name) / "graceful-child-marker"
        source = """
import pathlib
import signal
import sys
import time

marker = pathlib.Path(sys.argv[1])
marker.write_text("started", encoding="utf-8")
def terminate(_signum, _frame):
    marker.write_text("terminated", encoding="utf-8")
    raise SystemExit(0)
signal.signal(signal.SIGTERM, terminate)
while True:
    time.sleep(0.05)
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, str(marker)),
            "python-test-compiler",
            "test-version",
            timeout_seconds=1.0,
        )
        output_dir = self.store.prepare_run("graceful-timeout")[1]
        with self.assertRaises(TimeoutError) as raised:
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))

        self.assertEqual(marker.read_text(encoding="utf-8"), "terminated")
        self.assertIn("SIGTERM sent", " ".join(raised.exception.cleanup_diagnostics))

    def test_subprocess_timeout_forces_kill_after_grace_period(self):
        marker = Path(self.temporary_directory.name) / "forced-kill-marker"
        source = """
import pathlib
import signal
import sys
import time

signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path(sys.argv[1]).write_text("started", encoding="utf-8")
while True:
    time.sleep(0.05)
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, str(marker)),
            "python-test-compiler",
            "test-version",
            timeout_seconds=1.0,
        )
        output_dir = self.store.prepare_run("forced-timeout")[1]
        with self.assertRaises(TimeoutError) as raised:
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))

        self.assertEqual(marker.read_text(encoding="utf-8"), "started")
        self.assertIn("SIGKILL sent", " ".join(raised.exception.cleanup_diagnostics))

    def test_subprocess_interruption_terminates_and_reaps_process(self):
        marker = Path(self.temporary_directory.name) / "interrupted-marker"

        class InterruptingBackend:
            name = "interrupting-test-backend"
            version = "1"
            containment_scope = "same-session-process-group"

            def __init__(self):
                self.terminations = 0

            def launch(self, command, *, cwd, environment):
                process = PosixProcessGroupBackend().launch(
                    command, cwd=cwd, environment=environment
                )
                deadline = time.monotonic() + 2.0
                while not marker.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                if not marker.exists():
                    PosixProcessGroupBackend().terminate(process)
                    raise AssertionError("child did not create its interruption marker")
                process.poll = lambda: (_ for _ in ()).throw(KeyboardInterrupt())
                return process

            def terminate(self, process):
                self.terminations += 1
                return PosixProcessGroupBackend().terminate(process)

        backend = InterruptingBackend()
        source = """
import pathlib
import sys
import time

pathlib.Path(sys.argv[1]).write_text("started", encoding="utf-8")
time.sleep(10)
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, str(marker)),
            "interrupted-test-compiler",
            "test-version",
            isolation_backend=backend,
        )
        output_dir = self.store.prepare_run("interrupted-process")[1]
        with self.assertRaises(KeyboardInterrupt):
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))

        self.assertEqual(backend.terminations, 1)
        self.assertEqual(marker.read_text(encoding="utf-8"), "started")

    def test_subprocess_timeout_kills_the_direct_child(self):
        marker = Path(self.temporary_directory.name) / "child-marker"
        source = """
import pathlib
import sys
import time

marker = pathlib.Path(sys.argv[1])
marker.write_text("started", encoding="utf-8")
time.sleep(2.0)
marker.write_text("survived", encoding="utf-8")
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, str(marker)),
            "python-test-compiler",
            "test-version",
            timeout_seconds=1.5,
        )
        output_dir = self.store.prepare_run("direct-child")[1]
        with self.assertRaises(TimeoutError):
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))
        time.sleep(2.2)

        self.assertEqual(marker.read_text(encoding="utf-8"), "started")

    def test_subprocess_timeout_kills_attached_descendants(self):
        marker = Path(self.temporary_directory.name) / "attached-child-marker"
        child_source = """
import pathlib
import sys
import time

marker = pathlib.Path(sys.argv[1])
marker.write_text("started", encoding="utf-8")
time.sleep(2.0)
marker.write_text("survived", encoding="utf-8")
"""
        parent_source = """
import pathlib
import subprocess
import sys
import time

marker = pathlib.Path(sys.argv[1])
subprocess.Popen([sys.executable, "-c", sys.argv[2], str(marker)])
while not marker.exists():
    time.sleep(0.01)
time.sleep(10)
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", parent_source, str(marker), child_source),
            "python-test-compiler",
            "test-version",
            timeout_seconds=1.5,
        )
        output_dir = self.store.prepare_run("attached-child")[1]
        with self.assertRaises(TimeoutError):
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))
        time.sleep(2.2)

        self.assertEqual(marker.read_text(encoding="utf-8"), "started")

    def test_subprocess_success_cleans_up_leftover_managed_descendants(self):
        marker = Path(self.temporary_directory.name) / "success-child-marker"
        child_source = """
import pathlib
import sys
import time

marker = pathlib.Path(sys.argv[1])
marker.write_text("started", encoding="utf-8")
time.sleep(0.6)
marker.write_text("survived", encoding="utf-8")
"""
        parent_source = """
import json
import pathlib
import subprocess
import sys
import time

marker = pathlib.Path(sys.argv[1])
subprocess.Popen([sys.executable, "-c", sys.argv[2], str(marker)])
while not marker.exists():
    time.sleep(0.01)
print(json.dumps({"status": "succeeded", "artifacts": [], "diagnostics": []}))
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", parent_source, str(marker), child_source),
            "python-test-compiler",
            "test-version",
            timeout_seconds=2.0,
        )
        output_dir = self.store.prepare_run("success-child-cleanup")[1]

        result = executor.compile(
            self.request, ExecutionContext(self.root, output_dir, 17)
        )
        time.sleep(0.7)

        self.assertEqual(result.status, CompilationStatus.SUCCEEDED)
        self.assertEqual(marker.read_text(encoding="utf-8"), "started")

    def test_detached_descendant_can_outlive_timeout(self):
        marker = Path(self.temporary_directory.name) / "detached-child-marker"
        child_source = """
import pathlib
import sys
import time

marker = pathlib.Path(sys.argv[1])
marker.write_text("started", encoding="utf-8")
time.sleep(3.0)
marker.write_text("survived", encoding="utf-8")
"""
        parent_source = """
import pathlib
import subprocess
import sys
import time

subprocess.Popen(
    [sys.executable, "-c", sys.argv[2], sys.argv[1]],
    start_new_session=True,
)
while not pathlib.Path(sys.argv[1]).exists():
    time.sleep(0.01)
time.sleep(10)
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", parent_source, str(marker), child_source),
            "python-test-compiler",
            "test-version",
            timeout_seconds=2.0,
        )
        output_dir = self.store.prepare_run("detached-child")[1]
        with self.assertRaises(TimeoutError):
            executor.compile(self.request, ExecutionContext(self.root, output_dir, 17))

        deadline = time.monotonic() + 4.0
        survived = False
        while time.monotonic() < deadline:
            try:
                survived = marker.read_text(encoding="utf-8") == "survived"
            except FileNotFoundError:
                pass
            if survived:
                break
            time.sleep(0.01)
        self.assertTrue(survived, "detached child did not reach its completion marker")
        self.assertEqual(marker.read_text(encoding="utf-8"), "survived")

    def test_subprocess_nonzero_exit_reports_bounded_stderr(self):
        source = """
import json
import sys

job = json.load(sys.stdin)
sys.stderr.write("rejected output directory: " + job["output_dir"])
sys.exit(7)
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.EXECUTION_FAILURE)
        self.assertEqual(report.compilation.status, CompilationStatus.FAILED)
        self.assertIn("<output-dir>", report.compilation.diagnostics[1])
        self.assertNotIn(str(self.root), report.compilation.diagnostics[1])

    def test_subprocess_redacts_configured_environment_and_arguments(self):
        environment_secret = "env-secret-value-91d2"
        argument_secret = "arg-secret-value-8f34"
        source = """
import json
import os
import sys

print("compiler-log:" + os.environ["API_TOKEN"] + ":" + sys.argv[1], file=sys.stderr)
print(json.dumps({
    "status": "succeeded",
    "artifacts": [],
    "diagnostics": [os.environ["API_TOKEN"], sys.argv[1]],
}))
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, argument_secret),
            "python-test-compiler",
            "test-version",
            environment={"API_TOKEN": environment_secret},
            sensitive_arguments=(argument_secret,),
        )
        report = run_compilation(self.request, executor, TestDoubleVerifier(), self.store)
        report_json = json.dumps(report.to_dict(), sort_keys=True)
        manifest_text = self.read_verified(self.store, report.manifest).decode("utf-8")

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertNotIn(environment_secret, report_json)
        self.assertNotIn(argument_secret, report_json)
        self.assertNotIn(environment_secret, manifest_text)
        self.assertNotIn(argument_secret, manifest_text)
        self.assertIn("<redacted-config>", report_json)

    def test_subprocess_preserves_request_values_while_redacting_diagnostics(self):
        secret = "request-token-needed-by-compiler-43ce"
        request = CompilationRequest(
            "request-secret-input",
            self.request.inputs,
            {"api_token": secret},
        )
        source = """
import json
import sys

job = json.load(sys.stdin)
if job["request"]["options"]["api_token"] != sys.argv[1]:
    print("request option was changed", file=sys.stderr)
    sys.exit(9)
print(json.dumps({
    "status": "succeeded",
    "artifacts": [],
    "diagnostics": [job["request"]["options"]["api_token"]],
}))
"""
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, secret),
            "python-test-compiler",
            "test-version",
            sensitive_arguments=(secret,),
        )
        output_dir = self.store.prepare_run(request.request_id)[1]

        result = executor.compile(
            request, ExecutionContext(self.root, output_dir, request.seed)
        )

        self.assertEqual(result.status, CompilationStatus.SUCCEEDED)
        self.assertNotIn(secret, json.dumps(result.to_dict()))

    def test_subprocess_configuration_fingerprint_is_keyed_and_reproducibility_is_honest(self):
        key = b"configuration-fingerprint-test-key-0001"
        environment = {"API_TOKEN": "private-token-one"}
        command = (
            sys.executable,
            "-c",
            "import json; print(json.dumps({'status':'succeeded','artifacts':[],'diagnostics':[]}))",
        )
        executor = SubprocessCompilerExecutor(
            command,
            "python-test-compiler",
            "test-version",
            timeout_seconds=2.0,
            environment=environment,
            configuration_fingerprint_key=key,
        )
        repeated = SubprocessCompilerExecutor(
            command,
            "python-test-compiler",
            "test-version",
            timeout_seconds=2.0,
            environment=environment,
            configuration_fingerprint_key=key,
        )
        changed = SubprocessCompilerExecutor(
            command,
            "python-test-compiler",
            "test-version",
            timeout_seconds=2.0,
            environment={"API_TOKEN": "private-token-two"},
            configuration_fingerprint_key=key,
        )

        run_request = CompilationRequest(
            "keyed-config",
            self.request.inputs,
            {"api_token": "manifest-private-token"},
            seed=17,
        )
        fingerprint = executor.reproducibility_metadata()["configuration_fingerprint"]
        self.assertEqual(
            fingerprint, repeated.reproducibility_metadata()["configuration_fingerprint"]
        )
        self.assertNotEqual(
            fingerprint, changed.reproducibility_metadata()["configuration_fingerprint"]
        )
        request_fingerprint = executor.reproducibility_metadata(run_request)[
            "canonical_request_fingerprint"
        ]
        changed_request = CompilationRequest(
            "keyed-config",
            self.request.inputs,
            {"api_token": "another-private-token"},
            seed=17,
        )
        self.assertNotEqual(
            request_fingerprint,
            executor.reproducibility_metadata(changed_request)[
                "canonical_request_fingerprint"
            ],
        )

        report = run_compilation(run_request, executor, TestDoubleVerifier(), self.store)
        manifest_text = self.read_verified(self.store, report.manifest).decode("utf-8")
        manifest = json.loads(manifest_text)
        configuration = manifest["executor"]["configuration"]
        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertEqual(configuration["fingerprint_algorithm"], "HMAC-SHA256")
        self.assertEqual(configuration["configuration_fingerprint"], fingerprint)
        self.assertEqual(
            manifest["reproducibility"]["canonical_request_fingerprint"],
            request_fingerprint,
        )
        self.assertNotIn("private-token-one", manifest_text)
        self.assertNotIn("manifest-private-token", manifest_text)
        self.assertNotIn(key.hex(), manifest_text)
        self.assertEqual(manifest["reproducibility"]["level"], 0)
        self.assertFalse(manifest["reproducibility"]["configuration_complete"])

    def test_subprocess_uses_injected_isolation_backend_and_records_its_identity(self):
        delegate = PosixProcessGroupBackend()

        class RecordingBackend:
            name = "recording-test-backend"
            version = "2"
            containment_scope = "test-process-group"

            def __init__(self):
                self.events = []

            def launch(self, command, *, cwd, environment):
                self.events.append("launch")
                return delegate.launch(command, cwd=cwd, environment=environment)

            def terminate(self, process):
                self.events.append("terminate")
                return delegate.terminate(process)

        backend = RecordingBackend()
        command = (
            sys.executable,
            "-c",
            "import json; print(json.dumps({'status':'succeeded','artifacts':[],'diagnostics':[]}))",
        )
        fingerprint_key = b"process-backend-fingerprint-key-0001"
        executor = SubprocessCompilerExecutor(
            command,
            "python-test-compiler",
            "test-version",
            configuration_fingerprint_key=fingerprint_key,
            isolation_backend=backend,
        )
        default_backend_executor = SubprocessCompilerExecutor(
            command,
            "python-test-compiler",
            "test-version",
            configuration_fingerprint_key=fingerprint_key,
        )
        self.assertNotEqual(
            executor.reproducibility_metadata()["configuration_fingerprint"],
            default_backend_executor.reproducibility_metadata()[
                "configuration_fingerprint"
            ],
        )
        report = run_compilation(self.request, executor, TestDoubleVerifier(), self.store)
        manifest = json.loads(self.read_verified(self.store, report.manifest))
        configuration = manifest["executor"]["configuration"]

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertEqual(backend.events, ["launch", "terminate"])
        self.assertEqual(configuration["isolation_backend"], backend.name)
        self.assertEqual(
            configuration["isolation_backend_version"], backend.version
        )
        self.assertEqual(
            configuration["containment_scope"], backend.containment_scope
        )

    def test_request_secrets_are_redacted_from_results_and_manifests(self):
        token = "request-token-secret-6a31"
        private_key = "private-key-secret-7bf2"
        request = CompilationRequest(
            "secret-request",
            self.request.inputs,
            {
                "api_token": token,
                "nested": {"private_key": private_key},
                "public_option": "visible",
            },
        )

        class LeakyExecutor(TestDoubleExecutor):
            def compile(self, compilation_request, context):
                result = super().compile(compilation_request, context)
                return CompilationResult(
                    result.status,
                    result.artifacts,
                    (token, private_key),
                )

        class LeakyVerifier:
            name = "test-leaky-verifier"
            version = "1"

            def verify(self, _request, _context):
                return VerificationResult(
                    VerificationStatus.PASSED,
                    (token, private_key),
                )

        report = run_compilation(request, LeakyExecutor(), LeakyVerifier(), self.store)
        manifest_text = self.read_verified(self.store, report.manifest).decode("utf-8")
        serialized_report = json.dumps(report.to_dict(), sort_keys=True)
        manifest = json.loads(manifest_text)

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertNotIn(token, manifest_text)
        self.assertNotIn(private_key, manifest_text)
        self.assertNotIn(token, serialized_report)
        self.assertNotIn(private_key, serialized_report)
        self.assertEqual(manifest["request"]["options"]["api_token"], "<redacted>")
        self.assertEqual(
            manifest["request"]["options"]["nested"]["private_key"], "<redacted>"
        )
        self.assertEqual(manifest["request"]["options"]["public_option"], "visible")

    def test_subprocess_malformed_or_ambiguous_json_is_rejected(self):
        source = """
print('{"status":"succeeded","status":"failed","artifacts":[],"diagnostics":[]}')
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_RESULT)
        self.assertEqual(report.failure.message, "compiler returned invalid protocol data")

    def test_subprocess_rejects_invalid_utf8_and_artifact_traversal(self):
        cases = (
            (
                "invalid-utf8",
                "import sys; sys.stdout.buffer.write(b'\\xff')",
                FailureCategory.INVALID_RESULT,
            ),
            (
                "artifact-traversal",
                """import json; print(json.dumps({
                    "status":"succeeded",
                    "artifacts":[{"path":"../escape","sha256":"0000000000000000000000000000000000000000000000000000000000000000"}],
                    "diagnostics":[],
                }))""",
                FailureCategory.INVALID_RESULT,
            ),
        )
        for request_id, source, expected_category in cases:
            with self.subTest(request_id=request_id):
                request = CompilationRequest(request_id, self.request.inputs)
                report = run_compilation(
                    request,
                    self.subprocess_executor(source),
                    TestDoubleVerifier(),
                    self.store,
                )
                self.assertEqual(report.status, RunStatus.FAILED)
                self.assertEqual(report.failure.category, expected_category)
                self.assertEqual(
                    report.verification.status, VerificationStatus.NOT_EXECUTED
                )

    def test_subprocess_replaces_invalid_utf8_in_stderr(self):
        source = """
import sys

sys.stderr.buffer.write(b"warning\\xff")
print('{"status":"failed","artifacts":[],"diagnostics":[]}')
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.compilation.status, CompilationStatus.FAILED)
        self.assertIn("warning\uFFFD", report.compilation.diagnostics[-1])

    def test_subprocess_stderr_output_limit_is_enforced(self):
        source = """
import json
import sys

sys.stderr.buffer.write(b"x" * (300 * 1024))
print(json.dumps({"status":"failed","artifacts":[],"diagnostics":[]}))
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_RESULT)
        self.assertIn("stderr exceeded", report.failure.message)

    def test_subprocess_simultaneous_stdout_stderr_flood_is_bounded(self):
        source = """
import os
import threading

def flood(descriptor, byte, count):
    chunk = byte * 65536
    for _ in range(count):
        os.write(descriptor, chunk)

threads = [
    threading.Thread(target=flood, args=(1, b"x", 272)),
    threading.Thread(target=flood, args=(2, b"y", 8)),
]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source, timeout_seconds=10.0),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_RESULT)
        self.assertIn("stdout exceeded", report.failure.message)

    def test_subprocess_symlink_output_is_rejected(self):
        source = """
import hashlib
import json
import pathlib
import sys

job = json.load(sys.stdin)
output = pathlib.Path(job["output_dir"]) / "linked.bin"
outside = pathlib.Path(job["artifact_root"]).parent / "outside.bin"
outside.write_bytes(b"outside")
output.symlink_to(outside)
relative = output.relative_to(pathlib.Path(job["artifact_root"])).as_posix()
print(json.dumps({
    "status": "succeeded",
    "artifacts": [{
        "path": relative,
        "sha256": hashlib.sha256(b"outside").hexdigest(),
    }],
    "diagnostics": [],
}))
"""
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.compilation.status, CompilationStatus.SUCCEEDED)
        self.assertEqual(report.failure.category, FailureCategory.ENVIRONMENT_FAILURE)
        self.assertEqual(report.verification.status, VerificationStatus.NOT_EXECUTED)

    def test_subprocess_stdout_is_bounded(self):
        source = 'import sys; sys.stdout.write("x" * (17 * 1024 * 1024))'
        report = run_compilation(
            self.request,
            self.subprocess_executor(source),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_RESULT)

    def test_subprocess_request_size_is_bounded_before_launch(self):
        oversized_request = CompilationRequest(
            "oversized-request",
            options={"values": ["x" * 1_000_000 for _ in range(17)]},
        )
        report = run_compilation(
            oversized_request,
            self.subprocess_executor("raise RuntimeError('process must not start')"),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_REQUEST)
        self.assertIsNone(report.compilation)

    def test_subprocess_missing_executable_has_distinct_failure(self):
        missing_executable = self.root / "does-not-exist"
        executor = SubprocessCompilerExecutor(
            (str(missing_executable),),
            "missing-test-compiler",
            "test-version",
        )
        report = run_compilation(
            self.request, executor, TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MISSING_EXECUTABLE)
        self.assertEqual(
            report.failure.message, "configured compiler executable was not found"
        )

    def test_subprocess_environment_size_is_bounded(self):
        with self.assertRaises(ValueError):
            SubprocessCompilerExecutor(
                (sys.executable,),
                "oversized-environment",
                "test-version",
                environment={"OVERSIZED": "x" * (1024 * 1024 + 1)},
            )

    def test_subprocess_uses_only_explicit_environment_and_literal_arguments(self):
        source = """
import json
import os
import sys

print(json.dumps({
    "status": "failed",
    "artifacts": [],
    "diagnostics": [os.environ.get("PHASE7_PRIVATE_MARKER", "unset"), sys.argv[1]],
}))
"""
        marker = "must-not-be-inherited"
        shell_argument = f"; touch {self.root / 'shell-marker'}"
        executor = SubprocessCompilerExecutor(
            (sys.executable, "-c", source, shell_argument),
            "python-test-compiler",
            "test-version",
            environment={},
        )
        _, output_dir = self.store.prepare_run("process-boundary")
        context = ExecutionContext(self.root, output_dir, self.request.seed)
        with patch.dict(os.environ, {"PHASE7_PRIVATE_MARKER": marker}):
            result = executor.compile(self.request, context)

        self.assertEqual(result.status, CompilationStatus.FAILED)
        self.assertEqual(
            result.diagnostics,
            ("unset", "; touch <artifact-root>/shell-marker"),
        )
        self.assertFalse((self.root / "shell-marker").exists())

    def test_missing_executor_is_blocked(self):
        report = run_compilation(self.request, None, TestDoubleVerifier(), self.store)

        self.assertEqual(report.status, RunStatus.BLOCKED)
        self.assertEqual(report.failure.category, FailureCategory.MISSING_EXECUTOR)
        self.assertEqual(report.verification.status, VerificationStatus.NOT_EXECUTED)

    def test_invalid_request_object_is_rejected(self):
        report = run_compilation(
            object(), TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_REQUEST)

    def test_invalid_artifact_store_is_reported(self):
        report = run_compilation(
            self.request, TestDoubleExecutor(), TestDoubleVerifier(), object()
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.ARTIFACT_FAILURE)

    def test_missing_verifier_cannot_report_success(self):
        report = run_compilation(self.request, TestDoubleExecutor(), None, self.store)

        self.assertEqual(report.status, RunStatus.BLOCKED)
        self.assertEqual(report.verification.status, VerificationStatus.UNAVAILABLE)
        self.assertIsNotNone(report.manifest)

    def test_executor_exception_is_reported_without_leaking_message(self):
        report = run_compilation(
            self.request, TestDoubleExecutor(raises=True), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.EXECUTION_FAILURE)
        self.assertEqual(report.failure.message, "executor raised RuntimeError")

    def test_partial_output_is_preserved_with_failed_manifest(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(partial_output=True),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertIsNotNone(report.manifest)
        manifest = json.loads(self.read_verified(self.store, report.manifest))
        self.assertEqual(manifest["run_status"], "failed")
        self.assertEqual(manifest["failure"]["category"], "execution_failure")
        partial = self.root / "runs" / self.request.request_id / "outputs" / "partial.bin"
        self.assertEqual(partial.read_bytes(), b"partial output")

    def test_executor_input_mutation_is_detected(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(mutate_input=True),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        self.assertEqual(report.verification.status, VerificationStatus.NOT_EXECUTED)

    def test_executor_input_mutation_is_detected_when_executor_raises(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(mutate_input=True, raises=True),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        self.assertIsNone(report.compilation)
        self.assertEqual((self.root / "source.bin").read_bytes(), b"mutated input")

    def test_executor_input_mutation_is_detected_when_compilation_fails(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(mutate_input=True, failed=True),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        self.assertEqual(report.compilation.status, CompilationStatus.FAILED)
        self.assertEqual((self.root / "source.bin").read_bytes(), b"mutated input")

    def test_input_mutation_failure_manifest_redacts_executor_diagnostics(self):
        secret = "mutation-diagnostic-secret-9c2a"
        request = CompilationRequest(
            "mutation-redaction",
            self.request.inputs,
            {"api_token": secret},
        )
        report = run_compilation(
            request,
            TestDoubleExecutor(
                mutate_input=True,
                diagnostics=(secret,),
            ),
            TestDoubleVerifier(),
            self.store,
        )

        manifest_text = self.read_verified(self.store, report.manifest).decode("utf-8")
        manifest = json.loads(manifest_text)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        self.assertNotIn(secret, manifest_text)
        self.assertEqual(
            manifest["compilation"]["diagnostics"], ["<redacted-request>"]
        )

    def test_failure_manifests_redact_sensitive_request_values(self):
        secret = "failure-manifest-token-5d7a"
        request = CompilationRequest(
            "failure-redaction",
            self.request.inputs,
            {"api_token": secret, "visible": "not-secret"},
        )
        report = run_compilation(
            request,
            TestDoubleExecutor(raises=True),
            TestDoubleVerifier(),
            self.store,
        )

        manifest_text = self.read_verified(self.store, report.manifest).decode("utf-8")
        manifest = json.loads(manifest_text)
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertNotIn(secret, manifest_text)
        self.assertEqual(manifest["request"]["options"]["api_token"], "<redacted>")
        self.assertEqual(manifest["request"]["options"]["visible"], "not-secret")

        failed_request = CompilationRequest(
            "failed-redaction",
            self.request.inputs,
            {"api_token": secret},
        )
        failed_report = run_compilation(
            failed_request,
            TestDoubleExecutor(failed=True),
            TestDoubleVerifier(),
            self.store,
        )
        failed_manifest_text = self.read_verified(
            self.store, failed_report.manifest
        ).decode("utf-8")
        failed_manifest = json.loads(failed_manifest_text)
        self.assertEqual(failed_report.compilation.status, CompilationStatus.FAILED)
        self.assertNotIn(secret, failed_manifest_text)
        self.assertEqual(
            failed_manifest["request"]["options"]["api_token"], "<redacted>"
        )

    def test_verifier_output_mutation_is_detected_after_handoff(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(),
            TestDoubleVerifier(mutate_output=True),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.verification.status, VerificationStatus.ERROR)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        manifest = json.loads(self.read_verified(self.store, report.manifest))
        self.assertEqual(manifest["run_status"], "failed")

    def test_verifier_receives_verified_snapshot_streams(self):
        class ReadingVerifier:
            name = "descriptor-reading-verifier"
            version = "1"

            def verify(self, request, _context):
                reference = request.compilation_result.artifacts[0]
                self.stream = request.verified_artifacts[reference]
                self.contents = self.stream.read()
                return VerificationResult(VerificationStatus.PASSED)

        verifier = ReadingVerifier()
        report = run_compilation(self.request, TestDoubleExecutor(), verifier, self.store)

        self.assertEqual(report.status, RunStatus.SUCCEEDED)
        self.assertEqual(verifier.contents, b"candidate artifact")
        self.assertTrue(verifier.stream.closed)

    def test_malformed_executor_result_is_rejected(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(malformed=True),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INVALID_RESULT)
        self.assertEqual(report.verification.status, VerificationStatus.NOT_EXECUTED)

    def test_artifact_digest_mismatch_prevents_verification(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(artifact_digest="0" * 64),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)
        self.assertEqual(report.verification.status, VerificationStatus.NOT_EXECUTED)

    def test_executor_cannot_declare_input_as_output_artifact(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(
                output_reference_path="source.bin",
                artifact_digest=self.input_reference.sha256,
            ),
            TestDoubleVerifier(),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.ARTIFACT_FAILURE)

    def test_input_digest_mismatch_prevents_execution(self):
        bad_request = CompilationRequest(
            "bad-input",
            (ArtifactReference("source.bin", "0" * 64),),
        )
        report = run_compilation(
            bad_request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.INTEGRITY_MISMATCH)

    def test_missing_input_artifact_has_distinct_failure_category(self):
        request = CompilationRequest(
            "missing-input",
            (ArtifactReference("missing.bin", "0" * 64),),
        )
        report = run_compilation(
            request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MISSING_ARTIFACT)

    def test_missing_dependency_and_unsupported_operation_are_classified(self):
        for error_type, category in (
            (ModuleNotFoundError, FailureCategory.MISSING_DEPENDENCY),
            (NotImplementedError, FailureCategory.UNSUPPORTED_OPERATION),
            (OSError, FailureCategory.ENVIRONMENT_FAILURE),
        ):
            with self.subTest(error=error_type.__name__):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    (root / "source.bin").write_bytes(self.input_bytes)
                    report = run_compilation(
                        self.request,
                        TestDoubleExecutor(raises=True, exception_type=error_type),
                        TestDoubleVerifier(),
                        ArtifactStore(root),
                    )
                    self.assertEqual(report.failure.category, category)

    def test_failed_or_unavailable_verification_never_succeeds(self):
        for verification_status, run_status in (
            (VerificationStatus.FAILED, RunStatus.FAILED),
            (VerificationStatus.UNAVAILABLE, RunStatus.BLOCKED),
            (VerificationStatus.NOT_EXECUTED, RunStatus.BLOCKED),
            (VerificationStatus.ERROR, RunStatus.FAILED),
        ):
            with self.subTest(status=verification_status):
                with tempfile.TemporaryDirectory() as directory:
                    store_root = Path(directory)
                    (store_root / "source.bin").write_bytes(self.input_bytes)
                    store = ArtifactStore(store_root)
                    report = run_compilation(
                        self.request,
                        TestDoubleExecutor(),
                        TestDoubleVerifier(verification_status),
                        store,
                    )
                    self.assertEqual(report.status, run_status)
                    expected_category = (
                        FailureCategory.VERIFICATION_FAILURE
                        if verification_status is VerificationStatus.FAILED
                        else FailureCategory.VERIFIER_ERROR
                        if verification_status is VerificationStatus.ERROR
                        else FailureCategory.VERIFICATION_FAILURE
                    )
                    self.assertEqual(report.failure.category, expected_category)

    def test_verifier_exception_is_explicit_failure(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(),
            TestDoubleVerifier(raises=True),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.verification.status, VerificationStatus.ERROR)
        self.assertEqual(report.verification.diagnostics, ("verifier raised RuntimeError",))

    def test_malformed_verifier_result_is_explicit_error(self):
        report = run_compilation(
            self.request,
            TestDoubleExecutor(),
            TestDoubleVerifier(malformed=True),
            self.store,
        )

        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.verification.status, VerificationStatus.ERROR)
        self.assertEqual(report.verification.diagnostics, ("verifier raised TypeError",))

    def test_manifest_serialization_is_canonical_and_self_consistent(self):
        report = run_compilation(
            self.request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
        )
        serialized = self.read_verified(self.store, report.manifest)
        manifest = json.loads(serialized)

        self.assertEqual(
            serialized,
            json.dumps(
                manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8"),
        )
        self.assertEqual(manifest["verification"]["status"], "passed")
        self.assertIn("python_version", manifest["runtime"])
        self.assertIn("platform", manifest["runtime"])
        self.assertEqual(
            hashlib.sha256(serialized).hexdigest(), report.manifest.sha256
        )

    def test_repeated_execution_produces_identical_manifest_bytes(self):
        with tempfile.TemporaryDirectory() as second_directory:
            second_root = Path(second_directory)
            (second_root / "source.bin").write_bytes(self.input_bytes)
            second_store = ArtifactStore(second_root)
            first_report = run_compilation(
                self.request, TestDoubleExecutor(), TestDoubleVerifier(), self.store
            )
            second_report = run_compilation(
                self.request, TestDoubleExecutor(), TestDoubleVerifier(), second_store
            )

            first_manifest = self.read_verified(self.store, first_report.manifest)
            second_manifest = self.read_verified(second_store, second_report.manifest)

        self.assertEqual(first_manifest, second_manifest)

    def test_artifact_store_rejects_symlink_escape(self):
        outside = Path(self.temporary_directory.name) / "outside.bin"
        outside.write_bytes(b"outside")
        link = self.root / "outside-link"
        link.symlink_to(outside)
        reference = ArtifactReference(
            "outside-link", hashlib.sha256(b"outside").hexdigest()
        )

        with self.assertRaises((ValueError, OSError)):
            self.store.verify(reference)

    def test_artifact_store_rejects_symlinked_intermediate_directory(self):
        outside = Path(self.temporary_directory.name) / "outside-dir"
        outside.mkdir()
        (outside / "artifact.bin").write_bytes(b"outside")
        (self.root / "linked-dir").symlink_to(outside, target_is_directory=True)
        reference = ArtifactReference(
            "linked-dir/artifact.bin", hashlib.sha256(b"outside").hexdigest()
        )

        with self.assertRaises(OSError):
            self.store.verify(reference)

    def test_artifact_store_rejects_symlinked_file(self):
        outside = Path(self.temporary_directory.name) / "outside-file.bin"
        outside.write_bytes(b"outside")
        (self.root / "linked-file").symlink_to(outside)
        reference = ArtifactReference(
            "linked-file", hashlib.sha256(b"outside").hexdigest()
        )

        with self.assertRaises(OSError):
            self.store.verify(reference)

    def test_artifact_store_rejects_unvalidated_reference_type(self):
        outside = Path(self.temporary_directory.name) / "outside-reference.bin"
        outside.write_bytes(b"outside reference")
        unvalidated_reference = SimpleNamespace(
            path="../outside-reference.bin",
            sha256=hashlib.sha256(b"outside reference").hexdigest(),
        )

        with self.assertRaises(TypeError):
            self.store.verify(unvalidated_reference)

    def test_artifact_descriptor_stays_anchored_if_root_path_is_replaced(self):
        moved_root = Path(self.temporary_directory.name) / "moved-artifacts"
        outside_root = Path(self.temporary_directory.name) / "replacement-root"
        outside_root.mkdir()
        (outside_root / "source.bin").write_bytes(b"attacker replacement")
        self.root.rename(moved_root)
        self.root.symlink_to(outside_root, target_is_directory=True)

        with self.store.open_verified(self.input_reference) as artifact:
            self.assertEqual(artifact.read(), self.input_bytes)
        self.assertEqual(self.store.verify(self.input_reference), self.input_reference.sha256)

    def test_open_verified_detects_mutation_during_consumer_use(self):
        with self.assertRaises(ArtifactIntegrityError):
            with self.store.open_verified(self.input_reference) as artifact:
                artifact.read()
                (self.root / "source.bin").write_bytes(b"mutated while open")

    def test_open_verified_snapshot_is_stable_if_source_changes_and_is_restored(self):
        source = self.root / "source.bin"
        with self.assertRaises(OSError):
            with self.store.open_verified(self.input_reference) as artifact:
                snapshot_bytes = artifact.read()
                self.assertFalse(artifact.writable())
                source.write_bytes(b"temporary concurrent mutation")
                source.write_bytes(self.input_bytes)
        self.assertEqual(snapshot_bytes, self.input_bytes)

    def test_artifact_store_rejects_invalid_snapshot_limits(self):
        for keyword in (
            {"snapshot_limit_bytes": -1},
            {"snapshot_total_limit_bytes": -1},
            {"snapshot_limit_bytes": True},
            {"snapshot_total_limit_bytes": 1.5},
        ):
            with self.subTest(keyword=keyword), self.assertRaises(ValueError):
                ArtifactStore(self.root, **keyword)

    def test_open_verified_enforces_explicit_per_snapshot_limit(self):
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes) - 1,
        )
        self.addCleanup(store.close)
        with self.assertRaisesRegex(OSError, "artifact limit"):
            with store.open_verified(self.input_reference):
                pass

    def test_open_verified_enforces_explicit_aggregate_snapshot_limit(self):
        store = ArtifactStore(
            self.root,
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with store.open_verified(self.input_reference):
            with self.assertRaisesRegex(OSError, "aggregate limit"):
                with store.open_verified(self.input_reference):
                    pass
            self.assertEqual(store._active_snapshot_bytes, len(self.input_bytes))
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_failed_snapshot_allocation_releases_successful_reservation(self):
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with patch(
            "tools.compiler_infrastructure.tempfile.TemporaryFile",
            side_effect=OSError("temporary snapshot allocation failed"),
        ):
            with self.assertRaisesRegex(OSError, "temporary snapshot allocation"):
                with store.open_verified(self.input_reference):
                    pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_digest_mismatch_after_reservation_releases_accounting(self):
        wrong_reference = ArtifactReference(
            self.input_reference.path,
            "0" * 64,
        )
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with self.assertRaises(ArtifactIntegrityError):
            with store.open_verified(wrong_reference):
                pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_source_metadata_change_during_verification_is_rejected(self):
        source = self.root / "source.bin"
        store = ArtifactStore(
            self.root,
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with self.assertRaises(OSError):
            with store.open_verified(self.input_reference):
                metadata = os.stat(source)
                os.utime(
                    source,
                    ns=(metadata.st_atime_ns, metadata.st_mtime_ns + 1_000_000_000),
                )
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_stream_initialization_failure_releases_reservation(self):
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with patch(
            "tools.compiler_infrastructure.os.fdopen",
            side_effect=OSError("stream initialization failed"),
        ):
            with self.assertRaisesRegex(OSError, "stream initialization"):
                with store.open_verified(self.input_reference):
                    pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_snapshot_release_is_safe_after_repeated_cleanup(self):
        store = ArtifactStore(
            self.root,
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        store._reserve_snapshot(len(self.input_bytes))
        self.assertEqual(store._active_snapshot_bytes, len(self.input_bytes))
        store._release_snapshot(len(self.input_bytes))
        store._release_snapshot(len(self.input_bytes))
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_concurrent_snapshot_reservations_cannot_exceed_aggregate_limit(self):
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        first_reserved = threading.Event()
        release_first = threading.Event()

        def first_reservation():
            with store.open_verified(self.input_reference):
                first_reserved.set()
                if not release_first.wait(timeout=5):
                    raise RuntimeError("first snapshot was not released")
            return "reserved"

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(first_reservation)
            self.assertTrue(first_reserved.wait(timeout=5))
            try:
                with store.open_verified(self.input_reference):
                    raise AssertionError("second reservation unexpectedly succeeded")
            except OSError:
                pass
            self.assertEqual(store._active_snapshot_bytes, len(self.input_bytes))
            release_first.set()
            self.assertEqual(first_future.result(timeout=5), "reserved")

        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_two_successful_snapshots_close_in_different_orders(self):
        second = self.root / "second.bin"
        second_bytes = b"second artifact"
        second.write_bytes(second_bytes)
        second_reference = ArtifactReference(
            "second.bin",
            hashlib.sha256(second_bytes).hexdigest(),
        )
        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes) + len(second_bytes),
        )
        self.addCleanup(store.close)

        with store.open_verified(self.input_reference) as first:
            with store.open_verified(second_reference) as second_stream:
                self.assertEqual(
                    store._active_snapshot_bytes,
                    len(self.input_bytes) + len(second_bytes),
                )
                self.assertEqual(first.read(), self.input_bytes)
                self.assertEqual(second_stream.read(), second_bytes)
            self.assertEqual(store._active_snapshot_bytes, len(self.input_bytes))
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_store_close_is_idempotent_with_active_snapshot(self):
        store = ArtifactStore(
            self.root,
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        with store.open_verified(self.input_reference):
            self.assertEqual(store._active_snapshot_bytes, len(self.input_bytes))
            store.close()
            store.close()
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_zero_byte_snapshot_and_zero_quota_behavior(self):
        zero = self.root / "zero.bin"
        zero.write_bytes(b"")
        reference = ArtifactReference("zero.bin", hashlib.sha256(b"").hexdigest())
        unlimited = ArtifactStore(self.root)
        self.addCleanup(unlimited.close)
        with unlimited.open_verified(reference) as stream:
            self.assertEqual(stream.read(), b"")
        self.assertEqual(unlimited._active_snapshot_bytes, 0)

        limited = ArtifactStore(
            self.root,
            snapshot_limit_bytes=0,
            snapshot_total_limit_bytes=0,
        )
        self.addCleanup(limited.close)
        with limited.open_verified(reference) as stream:
            self.assertEqual(stream.read(), b"")
        self.assertEqual(limited._active_snapshot_bytes, 0)

    def test_temporary_snapshot_write_failure_releases_reservation(self):
        real_temporary_file = tempfile.TemporaryFile

        class WriteFailureSnapshot:
            def __init__(self):
                self._delegate = real_temporary_file(mode="w+b")

            def write(self, _data):
                raise OSError("temporary snapshot write failed")

            def flush(self):
                return self._delegate.flush()

            def seek(self, *args):
                return self._delegate.seek(*args)

            def fileno(self):
                return self._delegate.fileno()

            def close(self):
                return self._delegate.close()

        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with patch(
            "tools.compiler_infrastructure.tempfile.TemporaryFile",
            side_effect=lambda *args, **kwargs: WriteFailureSnapshot(),
        ):
            with self.assertRaisesRegex(OSError, "temporary snapshot write"):
                with store.open_verified(self.input_reference):
                    pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_temporary_snapshot_close_failure_releases_reservation(self):
        real_temporary_file = tempfile.TemporaryFile

        class CloseFailureSnapshot:
            def __init__(self):
                self._delegate = real_temporary_file(mode="w+b")
                self.closed = False

            def write(self, data):
                return self._delegate.write(data)

            def flush(self):
                return self._delegate.flush()

            def seek(self, *args):
                return self._delegate.seek(*args)

            def fileno(self):
                return self._delegate.fileno()

            def close(self):
                if not self.closed:
                    self.closed = True
                    self._delegate.close()
                    raise OSError("temporary snapshot close failed")

        store = ArtifactStore(
            self.root,
            snapshot_limit_bytes=len(self.input_bytes),
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with patch(
            "tools.compiler_infrastructure.tempfile.TemporaryFile",
            side_effect=lambda *args, **kwargs: CloseFailureSnapshot(),
        ):
            with self.assertRaisesRegex(OSError, "temporary snapshot close"):
                with store.open_verified(self.input_reference):
                    pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    def test_source_mutation_during_snapshot_copy_is_rejected(self):
        source = self.root / "source.bin"
        real_temporary_file = tempfile.TemporaryFile
        mutation_done = False

        class MutatingSnapshot:
            def __init__(self):
                self._delegate = real_temporary_file(mode="w+b")

            def write(self, data):
                nonlocal mutation_done
                if not mutation_done:
                    mutation_done = True
                    source.write_bytes(b"mutated during copy")
                return self._delegate.write(data)

            def flush(self):
                return self._delegate.flush()

            def seek(self, *args):
                return self._delegate.seek(*args)

            def fileno(self):
                return self._delegate.fileno()

            def close(self):
                return self._delegate.close()

        store = ArtifactStore(
            self.root,
            snapshot_total_limit_bytes=len(self.input_bytes),
        )
        self.addCleanup(store.close)
        with patch(
            "tools.compiler_infrastructure.tempfile.TemporaryFile",
            side_effect=lambda *args, **kwargs: MutatingSnapshot(),
        ):
            with self.assertRaises(OSError):
                with store.open_verified(self.input_reference):
                    pass
        self.assertEqual(store._active_snapshot_bytes, 0)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes are not supported")
    def test_artifact_store_rejects_fifo_without_blocking(self):
        fifo = self.root / "artifact.fifo"
        os.mkfifo(fifo)
        reference = ArtifactReference("artifact.fifo", "0" * 64)

        with self.assertRaises(OSError):
            self.store.verify(reference)

    def test_missing_artifact_is_reported(self):
        reference = ArtifactReference("missing.bin", "0" * 64)

        with self.assertRaises(FileNotFoundError):
            self.store.verify(reference)

    def test_duplicate_run_id_cannot_overwrite_existing_run(self):
        self.store.prepare_run("unique-run")

        with self.assertRaises(FileExistsError):
            self.store.prepare_run("unique-run")

    def test_artifact_root_symlink_is_rejected(self):
        alias = Path(self.temporary_directory.name) / "root-alias"
        alias.symlink_to(self.root, target_is_directory=True)

        with self.assertRaises(OSError):
            ArtifactStore(alias)

    def test_concurrent_manifest_publication_has_single_winner(self):
        run_dir, _ = self.store.prepare_run("manifest-concurrent")
        barrier = threading.Barrier(2)

        def publish(value):
            barrier.wait()
            return self._capture(
                lambda: self.store.write_manifest(run_dir, {"value": value})
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, ("first", "second")))

        references = [value for value in results if isinstance(value, ArtifactReference)]
        failures = [value for value in results if isinstance(value, Exception)]
        self.assertEqual(len(references), 1)
        self.assertEqual(len(failures), 1)
        self.assertIsInstance(failures[0], FileExistsError)
        manifest_dir = run_dir
        self.assertEqual(
            sorted(path.name for path in manifest_dir.iterdir()),
            ["manifest.json", "outputs"],
        )
        self.store.verify(references[0])

    def test_directory_fsync_failure_removes_published_manifest(self):
        original_fsync = os.fsync
        failed_once = False

        def fail_first_directory_sync(descriptor):
            nonlocal failed_once
            if stat.S_ISDIR(os.fstat(descriptor).st_mode) and not failed_once:
                failed_once = True
                raise OSError(errno.EIO, "injected directory fsync failure")
            return original_fsync(descriptor)

        with patch(
            "tools.compiler_infrastructure.os.fsync",
            side_effect=fail_first_directory_sync,
        ):
            report = run_compilation(
                self.request,
                TestDoubleExecutor(),
                TestDoubleVerifier(),
                self.store,
            )

        run_dir = self.root / "runs" / self.request.request_id
        self.assertTrue(failed_once)
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MANIFEST_FAILURE)
        self.assertIsNone(report.manifest)
        self.assertEqual(sorted(path.name for path in run_dir.iterdir()), ["outputs"])

    def test_manifest_rollback_sync_failure_is_reported_as_uncertain(self):
        original_fsync = os.fsync

        def fail_directory_sync(descriptor):
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                raise OSError(errno.EIO, "injected directory fsync failure")
            return original_fsync(descriptor)

        with patch(
            "tools.compiler_infrastructure.os.fsync",
            side_effect=fail_directory_sync,
        ):
            report = run_compilation(
                self.request,
                TestDoubleExecutor(),
                TestDoubleVerifier(),
                self.store,
            )

        run_dir = self.root / "runs" / self.request.request_id
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MANIFEST_FAILURE)
        self.assertEqual(
            report.failure.message, "manifest publication state is uncertain"
        )
        self.assertIsNone(report.manifest)
        self.assertEqual(sorted(path.name for path in run_dir.iterdir()), ["outputs"])

    def test_manifest_directory_close_failure_returns_published_reference(self):
        original_close = os.close
        run_dir = self.root / "runs" / self.request.request_id
        failed_once = False

        def fail_close_after_publication(descriptor):
            nonlocal failed_once
            if (
                not failed_once
                and stat.S_ISDIR(os.fstat(descriptor).st_mode)
                and (run_dir / "manifest.json").exists()
            ):
                failed_once = True
                original_close(descriptor)
                raise OSError(errno.EIO, "injected directory close failure")
            return original_close(descriptor)

        with patch(
            "tools.compiler_infrastructure.os.close",
            side_effect=fail_close_after_publication,
        ):
            report = run_compilation(
                self.request,
                TestDoubleExecutor(),
                TestDoubleVerifier(),
                self.store,
            )

        self.assertTrue(failed_once)
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MANIFEST_FAILURE)
        self.assertEqual(
            report.failure.message,
            "manifest was published but its directory descriptor could not be closed",
        )
        self.assertIsNotNone(report.manifest)
        self.store.verify(report.manifest)

    def test_failure_manifest_close_failure_returns_published_reference(self):
        original_close = os.close
        run_dir = self.root / "runs" / self.request.request_id
        failed_once = False

        def fail_close_after_publication(descriptor):
            nonlocal failed_once
            if (
                not failed_once
                and stat.S_ISDIR(os.fstat(descriptor).st_mode)
                and (run_dir / "manifest.json").exists()
            ):
                failed_once = True
                original_close(descriptor)
                raise OSError(errno.EIO, "injected directory close failure")
            return original_close(descriptor)

        with patch(
            "tools.compiler_infrastructure.os.close",
            side_effect=fail_close_after_publication,
        ):
            report = run_compilation(
                self.request,
                TestDoubleExecutor(raises=True),
                TestDoubleVerifier(),
                self.store,
            )

        self.assertTrue(failed_once)
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.EXECUTION_FAILURE)
        self.assertIn("failure manifest published", report.failure.message)
        self.assertIsNotNone(report.manifest)
        manifest = json.loads(self.read_verified(self.store, report.manifest))
        self.assertEqual(manifest["run_status"], "failed")

    def test_directory_close_failure_does_not_mask_rollback_uncertainty(self):
        original_close = os.close
        original_fsync = os.fsync
        directory_sync_failed = False
        close_failed = False

        def fail_directory_sync(descriptor):
            nonlocal directory_sync_failed
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                directory_sync_failed = True
                raise OSError(errno.EIO, "injected directory fsync failure")
            return original_fsync(descriptor)

        def fail_close_after_sync_failure(descriptor):
            nonlocal close_failed
            if (
                directory_sync_failed
                and not close_failed
                and stat.S_ISDIR(os.fstat(descriptor).st_mode)
            ):
                close_failed = True
                original_close(descriptor)
                raise OSError(errno.EIO, "injected directory close failure")
            return original_close(descriptor)

        with patch(
            "tools.compiler_infrastructure.os.fsync",
            side_effect=fail_directory_sync,
        ):
            with patch(
                "tools.compiler_infrastructure.os.close",
                side_effect=fail_close_after_sync_failure,
            ):
                report = run_compilation(
                    self.request,
                    TestDoubleExecutor(),
                    TestDoubleVerifier(),
                    self.store,
                )

        run_dir = self.root / "runs" / self.request.request_id
        self.assertTrue(close_failed)
        self.assertEqual(report.status, RunStatus.FAILED)
        self.assertEqual(report.failure.category, FailureCategory.MANIFEST_FAILURE)
        self.assertEqual(report.failure.message, "manifest publication state is uncertain")
        self.assertIsNone(report.manifest)
        self.assertFalse((run_dir / "manifest.json").exists())

    def test_concurrent_run_creation_has_single_winner(self):
        barrier = threading.Barrier(2)

        def create_run():
            barrier.wait()
            with ArtifactStore(self.root) as store:
                return store.prepare_run("concurrent-run")

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self._capture(create_run), range(2)))

        self.assertEqual(sum(not isinstance(value, Exception) for value in results), 1)
        self.assertEqual(sum(isinstance(value, FileExistsError) for value in results), 1)

    @staticmethod
    def _capture(callback):
        try:
            return callback()
        except Exception as error:
            return error

    def test_manifest_publication_is_exclusive_and_corruption_detected(self):
        run_dir, _ = self.store.prepare_run("manifest-run")
        reference = self.store.write_manifest(run_dir, {"value": "original"})
        manifest_path = self.root / reference.path
        original_bytes = self.read_verified(self.store, reference)

        with self.assertRaises(FileExistsError):
            self.store.write_manifest(run_dir, {"value": "replacement"})
        self.assertEqual(self.read_verified(self.store, reference), original_bytes)

        manifest_path.write_bytes(b"corrupted")
        with self.assertRaises(ArtifactIntegrityError):
            self.store.verify(reference)

    def test_manifest_size_limit_is_enforced(self):
        run_dir, _ = self.store.prepare_run("large-manifest")
        values = ["x" * 1_000_000 for _ in range(17)]

        with self.assertRaises(ValueError):
            self.store.write_manifest(run_dir, {"values": values})

    def test_manifest_serialization_is_independent_of_mapping_insertion_order(self):
        first_run, _ = self.store.prepare_run("ordered-first")
        second_run, _ = self.store.prepare_run("ordered-second")
        first = self.store.write_manifest(first_run, {"z": "é", "a": -0.0})
        second = self.store.write_manifest(second_run, {"a": -0.0, "z": "é"})

        self.assertEqual(
            self.read_verified(self.store, first),
            self.read_verified(self.store, second),
        )

    def test_artifact_reference_rejects_invalid_digest(self):
        with self.assertRaises(ValueError):
            ArtifactReference("file.bin", "not-a-digest")


if __name__ == "__main__":
    unittest.main()
