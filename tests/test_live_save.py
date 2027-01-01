import unittest
from unittest.mock import Mock, patch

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
            self.computer, self.file_manager, self.path, self.content
        )

        self.assertEqual(result, self.path)
        self.computer.save_current_file.assert_called_once_with()
        self.file_manager.read_file.assert_called_once_with(self.path)

    def test_waits_for_editor_save_to_reach_disk(self):
        self.file_manager.read_file.side_effect = ["", "", self.content]

        with patch("mydev.live_save.time.sleep") as sleep:
            result = save_streamed_editor_file(
                self.computer, self.file_manager, self.path, self.content
            )

        self.assertEqual(result, self.path)
        self.assertEqual(self.file_manager.read_file.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_reports_first_difference_when_editor_save_differs(self):
        self.file_manager.read_file.return_value = "def run():\n    return False\n"

        with patch("mydev.live_save.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "First difference is on line 2"):
                save_streamed_editor_file(
                    self.computer, self.file_manager, self.path, self.content
                )

        self.computer.save_current_file.assert_called_once_with()
        self.file_manager.write_file.assert_not_called()

    def test_never_writes_generated_content_directly_to_disk(self):
        self.file_manager.read_file.return_value = self.content

        save_streamed_editor_file(
            self.computer, self.file_manager, self.path, self.content
        )

        self.file_manager.write_file.assert_not_called()


if __name__ == "__main__":
    unittest.main()
