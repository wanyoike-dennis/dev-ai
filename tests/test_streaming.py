import unittest

from mydev.ai_engine import AIEngine

from mydev.streaming import normalize_escaped_newlines, strip_markdown_fences, unwrap_serialized_source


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


    def test_converts_escaped_line_breaks_incrementally(self):
        slash = chr(92)
        fragments = ["def add(a, b):" + slash, "n    return a + b" + slash, "n"]
        self.assertEqual(
            "".join(normalize_escaped_newlines(fragments)),
            "def add(a, b):\n    return a + b\n",
        )

    def test_preserves_escaped_newlines_inside_python_strings(self):
        slash = chr(92)
        source = ('message = "first' + slash + 'nsecond"\n'
                  + "doc = '''first" + slash + "nsecond'''\n")
        self.assertEqual(
            "".join(normalize_escaped_newlines([source])),
            source,
        )

    def test_converts_escaped_line_breaks_in_comments(self):
        source = "# generated comment" + chr(92) + "nprint('ready')"
        self.assertEqual(
            "".join(normalize_escaped_newlines([source])),
            "# generated comment\nprint('ready')",
        )

    def test_normalizes_escaped_newlines_before_markdown_fence_removal(self):
        fence = chr(96) * 3
        slash = chr(92)
        source = fence + "python" + slash + "nprint('ready')" + slash + "n" + fence
        normalized = normalize_escaped_newlines([source])
        self.assertEqual(
            "".join(strip_markdown_fences(normalized)),
            "print('ready')\n",
        )


    def test_converts_double_escaped_line_breaks_incrementally(self):
        slash = chr(92)
        fragments = [
            "def add(a, b):" + slash,
            slash + "n    return a + b" + slash + slash,
            "n",
        ]
        self.assertEqual(
            "".join(normalize_escaped_newlines(fragments)),
            "def add(a, b):\n    return a + b\n",
        )

    def test_preserves_double_escaped_newlines_inside_python_strings(self):
        slash = chr(92)
        source = 'message = "first' + slash + slash + 'nsecond"'
        self.assertEqual(
            "".join(normalize_escaped_newlines([source])),
            source,
        )

    def test_converts_double_escaped_line_breaks_in_comments(self):
        slash = chr(92)
        source = "# generated comment" + slash + slash + "nprint('ready')"
        self.assertEqual(
            "".join(normalize_escaped_newlines([source])),
            "# generated comment\nprint('ready')",
        )


    def test_unwraps_json_serialized_python_source_incrementally(self):
        slash = chr(92)
        fragments = [
            '"def add(a, b):' + slash,
            'n    message = ' + slash + '"ready' + slash + slash + 'nnow' + slash + '"' + slash,
            'n    return a + b' + slash + 'n"',
        ]
        decoded = unwrap_serialized_source(normalize_escaped_newlines(fragments))
        self.assertEqual(
            "".join(decoded),
            'def add(a, b):\n    message = "ready' + slash + 'nnow"\n    return a + b\n',
        )

    def test_does_not_unwrap_an_ordinary_python_string_literal(self):
        slash = chr(92)
        source = '"hello' + slash + 'nworld"'
        self.assertEqual(
            "".join(unwrap_serialized_source([source])),
            source,
        )


    def test_rejects_json_wrapped_tsx_before_editor_typing(self):
        with self.assertRaisesRegex(ValueError, "JSON plan or serialized response"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                '{\n  "summary": "Create a counter",\n',
            )

    def test_rejects_plain_json_content_object_as_tsx(self):
        with self.assertRaisesRegex(ValueError, "JSON plan or serialized response"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                '{"path":"src/Counter.tsx","content":"<div />"}',
            )

    def test_accepts_normal_tsx_source_prefix(self):
        AIEngine._validate_stream_prefix(
            "src/Counter.tsx",
            "import { useState } from 'react';\\n",
        )

if __name__ == "__main__":
    unittest.main()
