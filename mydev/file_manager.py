import os
import shutil
from datetime import datetime
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".idea", ".gradle", "build", "dist", "target", ".next", ".expo",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".mydev_backups",
}

BLOCKED_NAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "id_rsa", "id_ed25519", "credentials.json", "secrets.json",
}

BLOCKED_SUFFIXES = {
    ".pyc", ".pyo", ".exe", ".dll", ".so", ".class", ".jar",
    ".apk", ".aab", ".db", ".sqlite", ".sqlite3", ".pem", ".key",
    ".p12", ".pfx",
}

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss",
    ".json", ".xml", ".yaml", ".yml", ".toml", ".md", ".txt", ".sql",
    ".kt", ".kts", ".java", ".gradle", ".properties", ".dart", ".go",
    ".rs", ".php", ".sh", ".bat", ".ps1", ".cfg", ".ini",
}

ALLOWED_NAMES = {
    "dockerfile", "makefile", "readme", "license", ".gitignore",
    ".dockerignore", "requirements.txt", "pyproject.toml", "package.json",
    "tsconfig.json", "settings.gradle", "settings.gradle.kts",
    "build.gradle", "build.gradle.kts", "gradle.properties",
}


class FileManager:

    def __init__(self):
        self.workspace = None
        self.max_read_bytes = 300_000
        self.max_write_bytes = 500_000
        self.last_backup = None

    def set_workspace(self, path):
        directory = Path(path).expanduser().resolve()
        if not directory.exists() or not directory.is_dir():
            raise ValueError("The project directory does not exist.")
        self.workspace = directory

    def get_workspace(self):
        return self.workspace

    def _require_workspace(self):
        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

    def _resolve_path(self, relative_path):
        self._require_workspace()
        if not relative_path or not str(relative_path).strip():
            raise ValueError("A file path is required.")

        supplied_path = Path(relative_path)
        if supplied_path.is_absolute():
            raise ValueError("Absolute paths are not allowed.")
        if ".." in supplied_path.parts:
            raise ValueError("Parent-directory traversal is not allowed.")
        if any(part.lower() in IGNORED_DIRECTORIES for part in supplied_path.parts):
            raise PermissionError("Access to this protected directory is blocked.")

        target = (self.workspace / supplied_path).resolve()
        try:
            target.relative_to(self.workspace)
        except ValueError as exc:
            raise ValueError("Access outside the selected workspace is not allowed.") from exc

        filename = target.name.lower()
        if filename.startswith(".env"):
            raise PermissionError("Access to environment and secret files is blocked.")
        if filename in BLOCKED_NAMES:
            raise PermissionError("Access to this sensitive file is blocked.")
        if target.suffix.lower() in BLOCKED_SUFFIXES:
            raise PermissionError("Access to this file type is blocked.")
        return target

    def _is_supported(self, path):
        return path.name.lower() in ALLOWED_NAMES or path.suffix.lower() in ALLOWED_EXTENSIONS

    def get_write_action(self, relative_path):
        """Return the correct action based on the current workspace state."""
        target = self._resolve_path(relative_path)
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")
        if target.exists() and not target.is_file():
            raise ValueError("The target is not a regular file.")
        return "replace" if target.is_file() else "create"

    def create_empty_file(self, relative_path):
        """Create an exclusive empty placeholder for an approved live-generation target."""
        target = self._resolve_path(relative_path)
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")
        parent = target.parent.resolve()
        try:
            parent.relative_to(self.workspace)
        except ValueError as exc:
            raise ValueError("The target directory is outside the workspace.") from exc

        parent.mkdir(parents=True, exist_ok=True)
        target = self._resolve_path(relative_path)
        if target.exists():
            raise FileExistsError(
                f"The target appeared before creation: {relative_path}. No file was changed."
            )
        try:
            with target.open("x", encoding="utf-8", newline="") as created:
                created.write("")
        except FileExistsError:
            raise FileExistsError(
                f"The target appeared before creation: {relative_path}. No file was changed."
            )
        return str(target.relative_to(self.workspace))


    def remove_empty_file(self, relative_path):
        """Remove only an empty placeholder created for an unsuccessful generation."""
        target = self._resolve_path(relative_path)
        if target.is_file() and target.stat().st_size == 0:
            target.unlink()
            return True
        return False


    def backup_file(self, relative_path):
        """Back up an existing approved file without changing its contents."""
        target = self._resolve_path(relative_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {relative_path}")
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")

        self.last_backup = self._create_backup(target)
        return self.last_backup


    def validate_write(self, relative_path, action):
        if action not in {"create", "replace"}:
            raise ValueError("Write action must be create or replace.")
        target = self._resolve_path(relative_path)
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")
        if target.exists() and not target.is_file():
            raise ValueError("The target is not a regular file.")
        exists = target.is_file()
        if action == "create" and exists:
            raise FileExistsError("The target file already exists. Use replace instead.")
        if action == "replace" and not exists:
            raise FileNotFoundError("The target file does not exist. Use create instead.")
        return {"path": str(target.relative_to(self.workspace)), "exists": exists, "action": action}

    def list_files(self, maximum=200):
        self._require_workspace()
        collected = []
        for root, directories, filenames in os.walk(self.workspace, followlinks=False):
            directories[:] = [d for d in directories if d not in IGNORED_DIRECTORIES]
            for filename in sorted(filenames):
                if filename.lower().startswith(".env"):
                    continue
                file_path = Path(root) / filename
                if filename.lower() in BLOCKED_NAMES or file_path.suffix.lower() in BLOCKED_SUFFIXES:
                    continue
                if not self._is_supported(file_path):
                    continue
                try:
                    resolved = file_path.resolve()
                    resolved.relative_to(self.workspace)
                except (ValueError, OSError):
                    continue
                collected.append(resolved.relative_to(self.workspace))
                if len(collected) >= maximum:
                    return collected
        return collected

    def read_file(self, relative_path):
        target = self._resolve_path(relative_path)
        if not target.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")
        if not target.is_file():
            raise ValueError("The selected path is not a file.")
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")
        if target.stat().st_size > self.max_read_bytes:
            raise ValueError("File is too large to read safely.")
        try:
            return target.read_text(encoding="utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("The file is not valid UTF-8 text.") from exc

    def _create_backup(self, target):
        relative = target.relative_to(self.workspace)
        backup_root = self.workspace / ".mydev_backups"
        backup_target = backup_root / relative
        backup_target.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_file = backup_target.with_name(backup_target.name + f".{timestamp}.bak")
        shutil.copy2(target, backup_file)
        return str(backup_file.relative_to(self.workspace))

    def write_file(self, relative_path, content, allow_overwrite=False, expected_action=None):
        """Write a file, optionally enforcing the action approved by the user."""
        target = self._resolve_path(relative_path)
        if not self._is_supported(target):
            raise ValueError("This file type is not supported.")
        if not isinstance(content, str):
            raise ValueError("File content must be text.")
        if expected_action not in {None, "create", "replace"}:
            raise ValueError("Expected action must be create or replace.")

        content_bytes = content.encode("utf-8")
        if len(content_bytes) > self.max_write_bytes:
            raise ValueError("File content is too large.")

        exists = target.is_file()
        if target.exists() and not exists:
            raise ValueError("The target is not a regular file.")
        if expected_action == "create" and exists:
            raise FileExistsError("The file appeared after approval. No changes were made; review the operation again.")
        if expected_action == "replace" and not exists:
            raise FileNotFoundError("The file disappeared after approval. No changes were made; review the operation again.")
        if exists and not allow_overwrite:
            raise FileExistsError("The file exists. Confirm overwrite first.")
        if expected_action == "replace" and not allow_overwrite:
            raise PermissionError("Replacing this file requires explicit overwrite approval.")

        parent = target.parent.resolve()
        try:
            parent.relative_to(self.workspace)
        except ValueError as exc:
            raise ValueError("The target directory is outside the workspace.") from exc
        parent.mkdir(parents=True, exist_ok=True)

        target = self._resolve_path(relative_path)
        if target.exists() and not target.is_file():
            raise ValueError("The target is not a regular file.")
        exists_now = target.is_file()
        if expected_action == "create" and exists_now:
            raise FileExistsError("The file appeared before saving. No changes were made.")
        if expected_action == "replace" and not exists_now:
            raise FileNotFoundError("The file disappeared before saving. No changes were made.")
        if exists_now and not allow_overwrite:
            raise FileExistsError("The file exists. Confirm overwrite first.")

        self.last_backup = None
        if exists_now:
            self.last_backup = self._create_backup(target)

        temporary = target.with_name(target.name + ".mydev_tmp")
        try:
            temporary.write_bytes(content_bytes)
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return str(target.relative_to(self.workspace))
