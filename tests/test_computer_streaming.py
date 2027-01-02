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
    from mydev import computer as computer_module
    Computer = computer_module.Computer
from mydev.streaming import normalize_escaped_newlines, strip_markdown_fences, unwrap_serialized_source


class TestComputerStreaming(unittest.TestCase):

    def setUp(self):
        self.computer = Computer.__new__(Computer)
        self.computer.tab_size = 4
        self.computer.min_line_delay = 0.8
        self.computer.max_line_delay = 1.2
        self.computer.min_tab_delay = 0.30
        self.computer.max_tab_delay = 0.45
        self.computer.min_space_delay = 0.15
        self.computer.max_space_delay = 0.25
        self.computer.pause = MagicMock()
        self.computer._ensure_stream_editor_focus = MagicMock()
        self.computer.type_character = MagicMock()
        self.computer.set_line_indentation = MagicMock(
            side_effect=lambda line, line_index, previous_line: line
        )
        self.computer.press = MagicMock()
        self.computer.hotkey = MagicMock()

    def test_types_fragments_as_lines_arrive(self):
        self.computer.type_code_stream(
            ["first", "\nsec", "ond\r", "\nthird"]
        )

        typed = "".join(
            call.args[0]
            for call in self.computer.type_character.call_args_list
        )
        self.assertEqual(typed, "firstsecondthird")
        self.assertEqual(
            self.computer.set_line_indentation.call_count,
            3,
        )
        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["enter", "enter"],
        )

    def test_auto_indent_is_replaced_without_backspacing_newline(self):
        Computer.set_line_indentation(
            self.computer,
            "    return value",
            2,
            "    if ready:",
        )

        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["home", "home", "delete", "tab"],
        )
        self.computer.hotkey.assert_called_once_with("shift", "end")

    def test_line_after_unindented_statement_preserves_newline(self):
        Computer.set_line_indentation(
            self.computer,
            "next_call()",
            1,
            "first_call()",
        )

        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["home", "home", "delete"],
        )
        self.computer.hotkey.assert_called_once_with("shift", "end")

    def test_blank_line_without_auto_indent_does_not_backspace(self):
        Computer.set_line_indentation(
            self.computer,
            "",
            1,
            "print('ready')",
        )

        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["home", "home", "delete"],
        )
        self.computer.hotkey.assert_called_once_with("shift", "end")

    def test_blank_line_after_block_opener_removes_only_auto_indent(self):
        Computer.set_line_indentation(
            self.computer,
            "",
            1,
            "def run():",
        )

        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["home", "home", "delete"],
        )
        self.computer.hotkey.assert_called_once_with("shift", "end")

    def test_hotkey_blocks_clipboard_paste_shortcuts(self):
        paste_shortcuts = [
            ("ctrl", "v"),
            ("ctrl", "shift", "v"),
            ("command", "v"),
            ("shift", "insert"),
        ]
        with patch.object(computer_module.pyautogui, "hotkey") as send_hotkey:
            for shortcut in paste_shortcuts:
                with self.subTest(shortcut=shortcut):
                    with self.assertRaisesRegex(ValueError, "Clipboard paste shortcuts are disabled"):
                        Computer.hotkey(self.computer, *shortcut)
            send_hotkey.assert_not_called()

    def test_hotkey_allows_non_paste_shortcuts(self):
        with patch.object(computer_module.pyautogui, "hotkey") as send_hotkey:
            Computer.hotkey(self.computer, "ctrl", "s")
            send_hotkey.assert_called_once_with("ctrl", "s")

    def test_rejects_empty_stream(self):
        with self.assertRaises(RuntimeError):
            self.computer.type_code_stream([])

    def test_rejects_non_text_fragments(self):
        with self.assertRaises(ValueError):
            self.computer.type_code_stream([b"not text"])


    def test_complete_model_stream_pipeline_types_real_line_breaks(self):
        slash = chr(92)
        model_fragments = [
            '"def add(a, b):' + slash,
            'n    return a + b' + slash + 'n"',
        ]
        prepared = strip_markdown_fences(
            unwrap_serialized_source(
                normalize_escaped_newlines(model_fragments)
            )
        )
        self.computer.type_code_stream(prepared)

        typed = "".join(
            call.args[0]
            for call in self.computer.type_character.call_args_list
        )
        self.assertEqual(typed, "def add(a, b):    return a + b")
        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["enter", "enter"],
        )

    def test_normal_source_starting_with_docstring_stays_incremental(self):
        source = ['"Module documentation"\n', "def run():\n", "    pass"]
        prepared = unwrap_serialized_source(source)
        self.computer.type_code_stream(prepared)
        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["enter", "enter"],
        )


    def test_prepare_file_opens_absolute_target_and_checks_active_tab(self):
        with patch.object(computer_module.pyautogui, "hotkey") as hotkey, \
             patch.object(computer_module.pyautogui, "write") as write, \
             patch.object(computer_module.pyautogui, "press") as press, \
             patch.object(computer_module.time, "sleep"), \
             patch.object(Computer, "focus_vscode", return_value=True), \
             patch.object(Computer, "_ensure_stream_editor_focus"), \
             patch.object(computer_module.pygetwindow, "getActiveWindow") as active_window:
            active_window.return_value.title = "Example.kt - TrackIt - Visual Studio Code"
            with patch("pathlib.Path.is_file", return_value=True):
                Computer.prepare_file_for_stream(
                    self.computer, "app/Example.kt", exists=True,
                    workspace="C:/Projects/TrackIt"
                )

            hotkey.assert_any_call("ctrl", "o")
            self.assertEqual(write.call_count, 1)
            self.assertIn("Example.kt", write.call_args.args[0])
            self.assertIn("C:", write.call_args.args[0])
            self.assertEqual(
                [call.args[0] for call in press.call_args_list],
                ["enter", "backspace"],
            )

    def test_prepare_file_stops_if_requested_tab_did_not_open(self):
        with patch.object(computer_module.pyautogui, "hotkey") as hotkey, \
             patch.object(computer_module.pyautogui, "write"), \
             patch.object(computer_module.pyautogui, "press") as press, \
             patch.object(computer_module.time, "sleep"), \
             patch.object(Computer, "focus_vscode", return_value=True), \
             patch.object(Computer, "_ensure_stream_editor_focus"), \
             patch.object(computer_module.pygetwindow, "getActiveWindow") as active_window:
            active_window.return_value.title = "Untitled-1 - Visual Studio Code"
            with patch("pathlib.Path.is_file", return_value=True):
                with self.assertRaisesRegex(RuntimeError, "did not open the requested file"):
                    Computer.prepare_file_for_stream(
                        self.computer, "app/Example.kt", exists=True,
                        workspace="C:/Projects/TrackIt"
                    )

            self.assertEqual(
                [call.args[0] for call in press.call_args_list],
                ["enter"],
            )
            hotkey.assert_called_once_with("ctrl", "o")


if __name__ == "__main__":
    unittest.main()
