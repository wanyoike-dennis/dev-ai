import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mydev.live_save import save_streamed_editor_file


class FakeComputer:
    def __init__(self):
        self.save_calls = 0

    def save_current_file(self):
        self.save_calls += 1


class FakeFileManager:
    def __init__(self, path):
        self.path = Path(path)

    def read_file(self, relative_path):
        return self.path.read_text(encoding="utf-8")


class TestLiveSave(unittest.TestCase):
    def test_saves_through_editor_then_verifies_exact_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "example.py"
            expected = "def run():\n    return 42\n"
            target.write_text(expected, encoding="utf-8")
            computer = FakeComputer()
            manager = FakeFileManager(target)

            result = save_streamed_editor_file(
                computer, manager, "example.py", expected
            )

            self.assertEqual(result, "example.py")
            self.assertEqual(computer.save_calls, 1)

    def test_reports_mismatch_without_overwriting_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "example.py"
            original = "old contents\n"
            target.write_text(original, encoding="utf-8")
            computer = FakeComputer()
            manager = FakeFileManager(target)

            with patch("mydev.live_save.SAVE_VERIFY_ATTEMPTS", 1):
                with patch("mydev.live_save.time.sleep"):
                    with self.assertRaisesRegex(RuntimeError, "did not save the exact"):
                        save_streamed_editor_file(
                            computer, manager, "example.py", "new contents\n"
                        )

            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertEqual(computer.save_calls, 1)


if __name__ == "__main__":
    unittest.main()
