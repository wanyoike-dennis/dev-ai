import sys
import unittest
from unittest.mock import MagicMock, patch

with patch.dict(
    sys.modules,
    {
        "pyautogui": MagicMock(),
        "pygetwindow": MagicMock(),
    },
):
    from mydev.main import write_ready_code_live


class FakeFileManager:
    max_write_bytes = 500_000

    def __init__(self, action="create"):
        self.action = action
        self.last_backup = None
        self.calls = []

    def get_workspace(self):
        return "/workspace"

    def get_write_action(self, path):
        self.calls.append(("get_write_action", path))
        return self.action

    def validate_write(self, path, action):
        self.calls.append(("validate_write", path, action))
        return {"path": path, "action": action}

    def create_empty_file(self, path):
        self.calls.append(("create_empty_file", path))

    def backup_file(self, path):
        self.last_backup = "backup/" + path
        self.calls.append(("backup_file", path))

    def remove_empty_file(self, path):
        self.calls.append(("remove_empty_file", path))


class TestReadyCodeLive(unittest.TestCase):

    @patch("mydev.main.save_streamed_editor_file")
    def test_create_types_literal_source_and_verifies_saved_file(self, save_file):
        manager = FakeFileManager("create")
        computer = MagicMock()
        source = 'const answer = 42;\\nconsole.log(answer);'
        save_file.return_value = "src/example.ts"

        result = write_ready_code_live(manager, computer, "src/example.ts", source)

        manager.create_empty_file.assert_not_called() if hasattr(manager, "create_empty_file") else None
        self.assertIn(("create_empty_file", "src/example.ts"), manager.calls)
        computer.prepare_file_for_stream.assert_called_once_with(
            "src/example.ts", exists=True, workspace="/workspace"
        )
        typed_fragments = computer.type_code_stream.call_args.args[0]
        self.assertEqual("".join(typed_fragments), source)
        save_file.assert_called_once_with(
            computer, manager, "src/example.ts", source
        )
        self.assertEqual(result["path"], "src/example.ts")
        self.assertIsNone(result["backup"])

    @patch("mydev.main.save_streamed_editor_file")
    def test_replace_backs_up_before_typing(self, save_file):
        manager = FakeFileManager("replace")
        computer = MagicMock()
        save_file.return_value = "src/existing.py"

        result = write_ready_code_live(manager, computer, "src/existing.py", "print('ok')")

        self.assertIn(("backup_file", "src/existing.py"), manager.calls)
        self.assertEqual(result["backup"], "backup/src/existing.py")
        self.assertNotIn(("create_empty_file", "src/existing.py"), manager.calls)

    def test_empty_source_is_rejected_before_file_access(self):
        manager = FakeFileManager()
        with self.assertRaisesRegex(ValueError, "No source code"):
            write_ready_code_live(manager, MagicMock(), "empty.py", "  \\n")
        self.assertEqual(manager.calls, [])

    def test_oversized_source_is_rejected_before_file_access(self):
        manager = FakeFileManager()
        manager.max_write_bytes = 3
        with self.assertRaisesRegex(ValueError, "too large"):
            write_ready_code_live(manager, MagicMock(), "large.py", "four")
        self.assertEqual(manager.calls, [])

    @patch("mydev.main.save_streamed_editor_file", side_effect=RuntimeError("save mismatch"))
    def test_failed_create_removes_only_empty_placeholder(self, _save_file):
        manager = FakeFileManager("create")
        with self.assertRaisesRegex(RuntimeError, "save mismatch"):
            write_ready_code_live(manager, MagicMock(), "new.py", "print('x')")
        self.assertIn(("remove_empty_file", "new.py"), manager.calls)


if __name__ == "__main__":
    unittest.main()
