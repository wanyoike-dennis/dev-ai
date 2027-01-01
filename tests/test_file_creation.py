import tempfile
import unittest
from pathlib import Path

from mydev.file_manager import FileManager


class TestFileCreation(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        self.manager = FileManager()
        self.manager.set_workspace(self.workspace)

    def tearDown(self):
        self.temporary.cleanup()

    def test_creates_empty_file_at_approved_workspace_path(self):
        saved = self.manager.create_empty_file("src/new_module.py")
        target = self.workspace / "src" / "new_module.py"

        self.assertEqual(Path(saved), Path("src/new_module.py"))
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_text(encoding="utf-8"), "")

    def test_refuses_to_overwrite_a_file_during_placeholder_creation(self):
        target = self.workspace / "existing.py"
        target.write_text("keep this", encoding="utf-8")

        with self.assertRaises(FileExistsError):
            self.manager.create_empty_file("existing.py")

        self.assertEqual(target.read_text(encoding="utf-8"), "keep this")

    def test_removes_only_empty_generation_placeholders(self):
        self.manager.create_empty_file("empty.py")
        self.assertTrue(self.manager.remove_empty_file("empty.py"))
        self.assertFalse((self.workspace / "empty.py").exists())

        self.manager.create_empty_file("nonempty.py")
        target = self.workspace / "nonempty.py"
        target.write_text("preserve this", encoding="utf-8")
        self.assertFalse(self.manager.remove_empty_file("nonempty.py"))
        self.assertEqual(target.read_text(encoding="utf-8"), "preserve this")

    def test_backup_file_preserves_original_without_replacing_it(self):
        target = self.workspace / "existing.py"
        original = "def original():\n    return True\n"
        target.write_text(original, encoding="utf-8")

        backup_path = self.manager.backup_file("existing.py")

        self.assertEqual(target.read_text(encoding="utf-8"), original)
        self.assertIsNotNone(backup_path)
        backup = self.workspace / backup_path
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_text(encoding="utf-8"), original)

    def test_rejects_paths_outside_workspace(self):
        with self.assertRaises(ValueError):
            self.manager.create_empty_file("../outside.py")


if __name__ == "__main__":
    unittest.main()
