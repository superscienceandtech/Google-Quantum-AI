from __future__ import annotations

import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from email.parser import Parser
from pathlib import Path


class PackageBuildTests(unittest.TestCase):
    def test_built_distributions_install_public_compiler_without_checkout_path(self):
        project_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            source_copy = temporary_root / "source"
            shutil.copytree(
                project_root,
                source_copy,
                ignore=shutil.ignore_patterns(
                    ".git",
                    "__pycache__",
                    "*.egg-info",
                    "build",
                    "dist",
                    ".venv*",
                ),
            )
            dist = temporary_root / "dist"
            dist.mkdir()
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "build",
                    "--no-isolation",
                    "--wheel",
                    "--sdist",
                    "--outdir",
                    str(dist),
                    str(source_copy),
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            wheel = next(dist.glob("*.whl"))
            with zipfile.ZipFile(wheel) as archive:
                wheel_names = set(archive.namelist())
                metadata_name = next(
                    name for name in wheel_names if name.endswith(".dist-info/METADATA")
                )
                metadata = Parser().parsestr(
                    archive.read(metadata_name).decode("utf-8")
                )
            self.assertIn("quantum_compiler/__init__.py", wheel_names)
            self.assertIn("tools/kickmix_compiler.py", wheel_names)
            self.assertEqual(metadata["Name"], "invsqrt-opt")
            self.assertEqual(metadata["Version"], "0.1.0")
            self.assertEqual(metadata["Requires-Python"], ">=3.10")
            requirements = [
                (value.partition(";")[0].strip(), value.partition(";")[2].strip())
                for value in metadata.get_all("Requires-Dist", [])
            ]
            self.assertEqual(
                {requirement for requirement, _marker in requirements},
                {"build==1.6.1", "pytest==9.1.1", "setuptools==84.2.1"},
            )
            self.assertTrue(
                all(
                    marker.startswith("extra ==") and "test" in marker
                    for _requirement, marker in requirements
                )
            )

            source_distribution = next(dist.glob("*.tar.gz"))
            with tarfile.open(source_distribution, "r:gz") as archive:
                source_names = archive.getnames()
            self.assertTrue(
                any(name.endswith("/tools/kickmix_compiler.py") for name in source_names)
            )

            environment = temporary_root / "installed"
            subprocess.run(
                [sys.executable, "-m", "venv", str(environment)],
                check=True,
                capture_output=True,
                text=True,
            )
            python = (
                environment / "Scripts" / "python.exe"
                if sys.platform == "win32"
                else environment / "bin" / "python"
            )
            subprocess.run(
                [
                    str(python),
                    "-m",
                    "pip",
                    "install",
                    "--no-deps",
                    "--no-index",
                    str(wheel),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [
                    str(python),
                    "-I",
                    "-c",
                    (
                        "from quantum_compiler import parse_kmx, serialize_kmx; "
                        "import tools.kickmix_compiler as provider; "
                        "text = 'X q0\\n'; "
                        "assert serialize_kmx(parse_kmx(text)) == text; "
                        "assert 'site-packages' in provider.__file__"
                    ),
                ],
                cwd=temporary_root,
                check=True,
                capture_output=True,
                text=True,
            )


if __name__ == "__main__":
    unittest.main()
