import sys
import unittest
from unittest.mock import MagicMock, patch

from mydev import computer as computer_module
from mydev.computer import Computer

clipboard = computer_module.pyperclip
computer_module.pyautogui.hotkey = MagicMock()
clipboard.copy = MagicMock()
clipboard.paste = MagicMock(return_value="saved clipboard")


class TestComputerStreaming(unittest.TestCase):
    def setUp(self):
        clipboard.copy.reset_mock()
        clipboard.paste.return_value = "saved clipboard"
        self.computer = Computer.__new__(Computer)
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
        self.computer.press = MagicMock()
        self.computer.hotkey = MagicMock()

    def test_stream_inserts_characters_and_newlines_as_literal_pastes(self):
        self.computer.type_code_stream(["first", "\nsec", "ond\r", "\nthird"])
        pasted = [call.args[0] for call in clipboard.copy.call_args_list]
        self.assertEqual("".join(x for x in pasted if x not in {"\n", "saved clipboard"}), "firstsecondthird")
        self.assertEqual(pasted.count("\n"), 2)
        self.assertEqual(pasted[-1], "saved clipboard")
        self.assertEqual(self.computer.type_character.call_count, 0)
        self.assertEqual(self.computer.press.call_count, 0)
        self.assertEqual(
            computer_module.pyautogui.hotkey.call_args_list.count(unittest.mock.call("ctrl", "v")),
            18,
        )

    def test_stream_preserves_indentation_and_jsx_characters(self):
        source = 'function App() {\n    return (<div>Hello</div>);\n}'
        self.computer.type_code_stream([source])
        pasted = [call.args[0] for call in clipboard.copy.call_args_list]
        reconstructed = "".join(x for x in pasted if x != "saved clipboard")
        self.assertEqual(reconstructed, source)
        self.assertIn("<", pasted)
        self.assertIn(">", pasted)

    def test_empty_stream_is_rejected_and_clipboard_restored(self):
        with self.assertRaises(RuntimeError):
            self.computer.type_code_stream([])
        clipboard.copy.assert_called_with("saved clipboard")

    def test_non_text_fragments_are_rejected_and_clipboard_restored(self):
        with self.assertRaises(ValueError):
            self.computer.type_code_stream([b"not text"])
        clipboard.copy.assert_called_with("saved clipboard")

    def test_indentation_helper_remains_available_to_legacy_writer(self):
        self.computer.tab_size = 4
        self.computer.min_tab_delay = 0.30
        self.computer.max_tab_delay = 0.45
        self.computer.min_space_delay = 0.15
        self.computer.max_space_delay = 0.25
        result = self.computer.set_line_indentation("    return value", 2, "")
        self.assertEqual(result, "return value")


if __name__ == "__main__":
    unittest.main()
