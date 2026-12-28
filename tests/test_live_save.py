import unittest
from unittest.mock import Mock

from mydev.live_save import save_streamed_editor_file


class TestLiveSave(unittest.TestCase):

    def setUp(self):
        self.computer = Mock()
        self.file_manager = Mock()
        self.path = "src/example.py"
        self.content = "def run():\n    return True\n"

    def test_saves_in_editor_then_verifies_disk_contents(self):
        self.file_manager.read_file.return_value = self.content

        result = save_streamed_editor_file(
            self.computer,
            self.file_manager,
            self.path,
            self.content,
        )

        self.assertEqual(result, self.path)
        self.computer.save_current_file.assert_called_once_with()
        self.file_manager.read_file.assert_called_once_with(self.path)
        self.assertLess(
            self.computer.save_current_file.call_count,
            2,
        )

    def test_refuses_to_claim_success_when_editor_save_differs(self):
        self.file_manager.read_file.return_value = "stale contents"

        with self.assertRaisesRegex(RuntimeError, "did not save the exact generated source"):
            save_streamed_editor_file(
                self.computer,
                self.file_manager,
                self.path,
                self.content,
            )

        self.computer.save_current_file.assert_called_once_with()

    def test_never_writes_generated_content_directly_to_disk(self):
        self.file_manager.read_file.return_value = self.content

        save_streamed_editor_file(
            self.computer,
            self.file_manager,
            self.path,
            self.content,
        )

        self.assertFalse(hasattr(self.file_manager, "write_file") and self.file_manager.write_file.called)


if __test__ == "__main__":
    unittest.main()
