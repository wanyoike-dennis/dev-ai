import unittest

from mydev.streaming import strip_markdown_fences


class TestMarkdownFenceStreaming(unittest.TestCase):

    def test_strips_opening_and_closing_fences_across_fragments(self):
        fence = chr(96) * 3
        fragments = [
            fence + "py",
            "thon\n",
            "def add(a, b):\n",
            "    return a + b\n",
            fence[:2],
            fence[2:],
        ]
        self.assertEqual(
            "".join(strip_markdown_fences(fragments)),
            "def add(a, b):\n    return a + b\n",
        )

    def test_preserves_unfenced_source_incrementally(self):
        fragments = ["def add(a, b):\n", "    return a + b\n"]
        self.assertEqual(
            "".join(strip_markdown_fences(fragments)),
            "def add(a, b):\n    return a + b\n",
        )

    def test_strips_fence_without_language_label(self):
        fence = chr(96) * 3
        fragments = [fence + "\nprint('hello')\n" + fence + "\n"]
        self.assertEqual(
            "".join(strip_markdown_fences(fragments)),
            "print('hello')\n",
        )

    def test_preserves_source_when_first_line_is_not_a_fence(self):
        source = "value = 42\nprint(value)\n"
        self.assertEqual("".join(strip_markdown_fences([source])), source)

    def test_discards_a_lone_opening_fence(self):
        self.assertEqual(list(strip_markdown_fences([chr(96) * 3 + "python"])), [])


if __name__ == "__main__":
    unittest.main()
