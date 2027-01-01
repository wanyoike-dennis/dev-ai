import sys
import unittest
from unittest.mock import MagicMock, patch

with patch.dict(
    sys.modules,
    {"pyautogui": MagicMock(), "pygetwindow": MagicMock()},
):
    from mydev.main import write_ready_code_live


class FakeFileManager:
    max_write_bytes = 500_000

    def __init__(self, action="create"):
        self.action = action
        self.last_backup = None
        self.calls = []
        self.saved_content = None
        self.read_error = None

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

    def read_file(self, path):
        if self.read_error:
            raise self.read_error
        return self.saved_content

    def remove_empty_file(self, path):
        self.calls.append(("remove_empty_file", path))


class TestReadyCodeLive(unittest.TestCase):

    def test_create_types_literal_source_and_verifies_saved_file(self):
        manager = FakeFileManager("create")
        computer = MagicMock()
        source = "const answer = 42;\\nconsole.log(answer);"
        manager.saved_content = source

        result = write_ready_code_live(manager, computer, "src/example.ts", source)

        self.assertIn(("create_empty_file", "src/example.ts"), manager.calls)
        computer.prepare_file_for_stream.assert_called_once_with(
            "src/example.ts", exists=True, workspace="/workspace"
        )
        typed_fragments = computer.type_code_stream.call_args.args[0]
        self.assertEqual("".join(typed_fragments), source)
        computer.save_current_file.assert_called_once_with()
        self.assertEqual(result["path"], "src/example.ts")
        self.assertIsNone(result["backup"])

    def test_replace_backs_up_before_typing(self):
        manager = FakeFileManager("replace")
        computer = MagicMock()
        manager.saved_content = "print('ok')"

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

    def test_failed_create_removes_only_empty_placeholder(self):
        manager = FakeFileManager("create")
        manager.read_error = RuntimeError("save mismatch")
        with self.assertRaisesRegex(RuntimeError, "save mismatch"):
            write_ready_code_live(manager, MagicMock(), "new.py", "print('x')")
        self.assertIn(("remove_empty_file", "new.py"), manager.calls)


if __name__ == "__main__":
    unittest.main()
