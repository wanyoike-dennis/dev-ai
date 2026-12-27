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
    from mydev.computer import Computer


class TestComputerStreaming(unittest.TestCase):

    def setUp(self):
        self.computer = Computer.__new__(Computer)
        self.computer.tab_size = 4
        self.computer.min_line_delay = 0.8
        self.computer.max_line_delay = 1.2
        self.computer.pause = MagicMock()
        self.computer._ensure_stream_editor_focus = MagicMock()
        self.computer.type_character = MagicMock()
        self.computer.set_line_indentation = MagicMock(
            side_effect=lambda line, line_index, previous_line: line
        )

    def test_types_fragments_as_lines_arrive(self):
        with patch("mydev.computer.pyautogui.press") as press:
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
            [call.args[0] for call in press.call_args_list],
            ["enter", "enter"],
        )

    def test_rejects_empty_stream(self):
        with self.assertRaises(RuntimeError):
            self.computer.type_code_stream([])

    def test_rejects_non_text_fragments(self):
        with self.assertRaises(ValueError):
            self.computer.type_code_stream([b"not text"])


if __name__ == "__main__":
    unittest.main()
