import unittest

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

if __name__ == "__main__":
    unittest.main()

class TestLanguageAwareSourceStream(unittest.TestCase):

    def test_javascript_is_not_processed_by_python_escape_normalizer(self):
        from mydev.streaming import prepare_source_stream
        source = 'const message = "first\\nsecond";\nconst ratio = left / right;\n'
        self.assertEqual("".join(prepare_source_stream([source], "src/app.js")), source)

    def test_typescript_preserves_markdown_like_operators_and_identifiers(self):
        from mydev.streaming import prepare_source_stream
        source = "const product = left * right;\nconst power = base ** exponent;\nconst _private = 1;\n"
        self.assertEqual("".join(prepare_source_stream([source], "src/app.ts")), source)

    def test_kotlin_preserves_references_and_symbols(self):
        from mydev.streaming import prepare_source_stream
        source = 'val type = Receiver::class.java\nval label = "✕ ☰"\n'
        self.assertEqual("".join(prepare_source_stream([source], "MainActivity.kt")), source)

    def test_html_and_css_are_passed_through_without_rewriting(self):
        from mydev.streaming import prepare_source_stream
        html = '<div class="content" data-value="a_b">Hello</div>\n'
        css = ".card { --surface-color: #151D2E; width: calc(100% - 2rem); }\n"
        self.assertEqual("".join(prepare_source_stream([html], "index.html")), html)
        self.assertEqual("".join(prepare_source_stream([css], "styles.css")), css)

    def test_python_legacy_serialized_newline_handling_remains_enabled(self):
        from mydev.streaming import prepare_source_stream
        slash = chr(92)
        source = "def ready():" + slash + "n    return True" + slash + "n"
        self.assertEqual("".join(prepare_source_stream([source], "module.py")), "def ready():\n    return True\n")

    def test_outer_markdown_fence_is_removed_for_any_language(self):
        from mydev.streaming import prepare_source_stream
        fence = chr(96) * 3
        source = fence + "javascript\nconst ready = true;\n" + fence
        self.assertEqual(
            "".join(prepare_source_stream([source], "src/app.js")),
            "const ready = true;\n",
        )

