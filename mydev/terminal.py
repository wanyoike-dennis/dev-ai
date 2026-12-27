
import importlib.util
import json
import os
import subprocess
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".gradle",
    "build",
    "dist",
    ".next",
    ".expo",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


class TerminalManager:

    def __init__(self):
        self.workspace = None
        self.default_timeout = 180
        self.max_output_characters = 15000

    def set_workspace(self, path):

        directory = Path(path).expanduser().resolve()

        if not directory.exists() or not directory.is_dir():
            raise ValueError("Invalid project workspace.")

        self.workspace = directory

    def _python_files(self, maximum=25):

        files = []

        for root, directories, filenames in os.walk(self.workspace):

            directories[:] = [
                directory
                for directory in directories
                if directory not in IGNORED_DIRECTORIES
            ]

            for filename in sorted(filenames):

                if filename.endswith(".py"):
                    files.append(
                        (Path(root) / filename).relative_to(self.workspace)
                    )

                    if len(files) >= maximum:
                        return files

        return files

    def suggest_checks(self):

        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

        checks = []
        root = self.workspace

        # Python projects

        python_files = self._python_files()

        if python_files:

            compile_arguments = " ".join(
                f'"{str(path)}"'
                for path in python_files
            )

            checks.append({
                "name": "Python syntax compilation",
                "command": (
                    f"python -m compileall -q {compile_arguments}"
                ),
                "reason": (
                    "Checks the syntax of the project's Python files."
                )
            })

            has_tests = any(
                path.name.startswith("test_")
                or path.name.endswith("_test.py")
                for path in python_files
            )

            has_test_directory = (
                (root / "tests").is_dir()
                or (root / "test").is_dir()
            )

            if has_tests or has_test_directory:

                if importlib.util.find_spec("pytest") is not None:
                    test_command = "python -m pytest -q"
                else:
                    test_command = "python -m unittest discover"

                checks.append({
                    "name": "Python automated tests",
                    "command": test_command,
                    "reason": (
                        "Runs the project's discovered Python tests."
                    )
                })

        # Node.js projects

        package_file = root / "package.json"

        if package_file.is_file():

            try:
                package = json.loads(
                    package_file.read_text(encoding="utf-8")
                )

                scripts = package.get("scripts", {})

                if not isinstance(scripts, dict):
                    scripts = {}

                if "test" in scripts:
                    checks.append({
                        "name": "Node.js tests",
                        "command": "npm test",
                        "reason": (
                            "Runs the test script defined in package.json."
                        )
                    })

                if "build" in scripts:
                    checks.append({
                        "name": "Node.js production build",
                        "command": "npm run build",
                        "reason": (
                            "Runs the production build defined in package.json."
                        )
                    })

            except (OSError, json.JSONDecodeError):
                print(
                    "Warning: Could not read package.json. "
                    "Node.js checks were skipped."
                )

        # Gradle projects

        gradle_wrapper = root / "gradlew.bat"

        if gradle_wrapper.is_file():

            is_android = (
                (root / "app" / "build.gradle").is_file()
                or (root / "app" / "build.gradle.kts").is_file()
            )

            if is_android:

                checks.append({
                    "name": "Android unit tests",
                    "command": ".\\gradlew.bat testDebugUnitTest",
                    "reason": (
                        "Runs Android debug unit tests."
                    )
                })

                checks.append({
                    "name": "Android debug build",
                    "command": ".\\gradlew.bat assembleDebug",
                    "reason": (
                        "Builds the Android debug application."
                    )
                })

            else:

                checks.append({
                    "name": "Gradle tests",
                    "command": ".\\gradlew.bat test",
                    "reason": (
                        "Runs the Gradle test tasks."
                    )
                })

                checks.append({
                    "name": "Gradle build",
                    "command": ".\\gradlew.bat build",
                    "reason": (
                        "Builds the Gradle project."
                    )
                })

        # Avoid running an excessive number of checks.

        return checks[:4]

    def run(self, command, timeout=None):

        if self.workspace is None:
            raise RuntimeError(
                "Select a project workspace before running commands."
            )

        if not command or not command.strip():
            raise ValueError("Enter a command to execute.")

        timeout = timeout or self.default_timeout

        if timeout <= 0 or timeout > 600:
            raise ValueError(
                "Command timeout must be between 1 and 600 seconds."
            )

        print("\nExecuting command...")
        print(f"Working directory: {self.workspace}")
        print(f"Command: {command}\n")

        try:

            result = subprocess.run(
                command,
                cwd=str(self.workspace),
                shell=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout
            )

            output = []

            if result.stdout:
                output.append("STANDARD OUTPUT:")
                output.append(result.stdout)

            if result.stderr:
                output.append("ERROR OUTPUT:")
                output.append(result.stderr)

            if not output:
                output.append("The command produced no output.")

            combined = "\n".join(output)

            if len(combined) > self.max_output_characters:
                combined = (
                    combined[:self.max_output_characters]
                    + "\n\n[Output truncated]"
                )

            return {
                "return_code": result.returncode,
                "success": result.returncode == 0,
                "output": combined
            }

        except subprocess.TimeoutExpired as exc:

            partial_output = exc.stdout or ""

            if isinstance(partial_output, bytes):
                partial_output = partial_output.decode(
                    "utf-8",
                    errors="replace"
                )

            return {
                "return_code": None,
                "success": False,
                "output": (
                    f"Command timed out after {timeout} seconds.\n"
                    f"{partial_output}"
                )
            }

        except OSError as exc:

            return {
                "return_code": None,
                "success": False,
                "output": f"Could not execute command: {exc}"
            }
