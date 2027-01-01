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
from mydev.computer import Computer
from mydev.streaming import normalize_escaped_newlines, strip_markdown_fences, unwrap_serialized_source


class TestComputerStreaming(unittest.TestCase):

    def setUp(self):
        self.computer = Computer.__new__(Computer)
        self.computer.tab_size = 4
        self.computer.min_char_delay = 0.30
        self.computer.max_char_delay = 0.45
        self.computer.min_space_delay = 0.15
        self.computer.max_space_delay = 0.25
        self.computer.min_line_delay = 0.8
        self.computer.max_line_delay = 1.2
        self.computer.min_tab_delay = 0.30
        self.computer.max_tab_delay = 0.45
        self.computer.min_punctuation_delay = 0.35
        self.computer.max_punctuation_delay = 0.55
        self.computer.min_symbol_delay = 0.25
        self.computer.max_symbol_delay = 0.40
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
            ["escape", "enter", "escape", "enter"],
        )

    def test_auto_indent_cleanup_clears_current_line_without_merging_lines(self):
        Computer.set_line_indentation(
            self.computer,
            "    return value",
            2,
            "",
        )

        press = self.computer.press
        hotkey = self.computer.hotkey

        self.assertEqual(
            [call.args[0] for call in press.call_args_list[:2]],
            ["home", "home"],
        )
        hotkey.assert_called_once_with("shift", "end")
        self.assertEqual(
            [call.args[0] for call in press.call_args_list],
            ["home", "home", "delete", "tab"],
        )

    def test_types_jsx_and_expression_symbols_with_shifted_keys(self):
        expected = {
            "<": ",",
            ">": ".",
            "{": "[",
            "}": "]",
            '"': "'",
        }

        keyboard = Computer.type_character.__globals__["pyautogui"]
        with patch.object(keyboard, "hotkey") as keyboard_hotkey, \
             patch.object(keyboard, "write") as keyboard_write:
            for character in expected:
                Computer.type_character(self.computer, character)

        self.assertEqual(
            keyboard_hotkey.call_args_list,
            [unittest.mock.call("shift", key) for key in expected.values()],
        )
        keyboard_write.assert_not_called()

    def test_types_regular_characters_without_shifted_key_mapping(self):
        keyboard = Computer.type_character.__globals__["pyautogui"]
        with patch.object(keyboard, "write") as keyboard_write, \
             patch.object(keyboard, "hotkey") as keyboard_hotkey:
            Computer.type_character(self.computer, "p")

        keyboard_write.assert_called_once_with("p")
        keyboard_hotkey.assert_not_called()

    def test_press_delegates_to_real_pyautogui_keyboard_api(self):
        keyboard = Computer.press.__globals__["pyautogui"]
        with patch.object(keyboard, "press") as keyboard_press:
            Computer.press(self.computer, "enter")
        keyboard_press.assert_called_once_with("enter")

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
            ["escape", "enter", "escape", "enter"],
        )

    def test_normal_source_starting_with_docstring_stays_incremental(self):
        source = ['"Module documentation"\n', "def run():\n", "    pass"]
        prepared = unwrap_serialized_source(source)
        self.computer.type_code_stream(prepared)
        self.assertEqual(
            [call.args[0] for call in self.computer.press.call_args_list],
            ["escape", "enter", "escape", "enter"],
        )


if __name__ == "__main__":
    unittest.main()
