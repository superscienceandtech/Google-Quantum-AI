from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import tarfile
import unittest
import zipfile
from pathlib import Path


class PackageBuildTests(unittest.TestCase):
    def test_public_compiler_is_available_from_source_and_built_wheel(self):
        project_root = Path(__file__).resolve().parents[1]
        pyproject = project_root / "pyproject.toml"
        self.assertTrue(pyproject.is_file(), "pyproject.toml must define the package")

        text = "X q0\n"
        with tempfile.TemporaryDirectory(dir=project_root) as temporary_directory:
            temporary_root = Path(temporary_directory)
            source_copy = temporary_root / "source"
            source_copy.mkdir()
            shutil.copy2(pyproject, source_copy / "pyproject.toml")
            readme = project_root / "README.md"
            if readme.exists():
                shutil.copy2(readme, source_copy / "README.md")
            shutil.copytree(
                project_root / "src",
                source_copy / "src",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            shutil.copytree(
                project_root / "tools",
                source_copy / "tools",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            dist = temporary_root / "dist"
            dist.mkdir()

            build = subprocess.run(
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
                capture_output=True,
                text=True,
                timeout=180,
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)

            wheel = next(dist.glob("*.whl"))
            with zipfile.ZipFile(wheel) as archive:
                wheel_files = set(archive.namelist())
            self.assertIn("quantum_compiler/__init__.py", wheel_files)
            self.assertIn("tools/kickmix_compiler.py", wheel_files)

            source_distribution = next(dist.glob("*.tar.gz"))
            with tarfile.open(source_distribution, "r:gz") as archive:
                source_files = set(archive.getnames())
            self.assertTrue(
                any(name.endswith("/src/quantum_compiler/__init__.py") for name in source_files)
            )
            self.assertTrue(
                any(name.endswith("/tools/kickmix_compiler.py") for name in source_files)
            )

            installed = temporary_root / "installed"
            install = subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--python",
                    sys.executable,
                    "--target",
                    str(installed),
                    "--no-deps",
                    "--no-index",
                    str(wheel),
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(install.returncode, 0, install.stdout + install.stderr)

            imported = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    (
                        "import sys; "
                        "sys.path.insert(0, sys.argv[1]); "
                        "from quantum_compiler import parse_kmx, serialize_kmx; "
                        "from pathlib import Path; "
                        "import quantum_compiler, tools.kickmix_compiler as provider; "
                        "text = 'X q0\\n'; "
                        "assert serialize_kmx(parse_kmx(text)) == text; "
                        "assert parse_kmx is provider.parse_kmx; "
                        "assert Path(quantum_compiler.__file__).name == '__init__.py'; "
                        "assert Path(quantum_compiler.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()); "
                        "assert Path(provider.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())"
                    ),
                    str(installed),
                ],
                cwd=temporary_root,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(imported.returncode, 0, imported.stdout + imported.stderr)


if __name__ == "__main__":
    unittest.main()
