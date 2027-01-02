import unittest

from mydev.source_cleaner import strip_markdown_emphasis


class TestMarkdownEmphasisCleanup(unittest.TestCase):

    def test_removes_markdown_wrappers_from_kotlin_tokens(self):
        source = (
            'val result = prefs.getString(KEY, "fallback").*orEmpty*()\n'
            'Intent(context, Receiver::class.*java*)\n'
            'PendingIntent.*FLAG_UPDATE_CURRENT* or PendingIntent.*FLAG_IMMUTABLE*\n'
        )
        expected = (
            'val result = prefs.getString(KEY, "fallback").orEmpty()\n'
            'Intent(context, Receiver::class.java)\n'
            'PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE\n'
        )
        self.assertEqual("".join(strip_markdown_emphasis([source])), expected)

    def test_removes_bold_wrappers_around_kotlin_blocks_and_calls(self):
        source = (
            'resolver.openOutputStream(uri)?.*bufferedWriter*()?._use _**{ it**.write(json) **}\n'
            '**try { runCatching { backup() }.onFailure { record(it) } }**\n'
        )
        expected = (
            'resolver.openOutputStream(uri)?.bufferedWriter()?.use { it.write(json) }\n'
            'try { runCatching { backup() }.onFailure { record(it) } }\n'
        )
        self.assertEqual("".join(strip_markdown_emphasis([source])), expected)

    def test_handles_markdown_delimiters_split_across_fragments(self):
        fragments = ["value = obj.", "*or", "Empty*()\n"]
        self.assertEqual(
            "".join(strip_markdown_emphasis(fragments)),
            "value = obj.orEmpty()\n",
        )

    def test_preserves_multiplication_exponentiation_and_identifiers(self):
        source = "product = left * right\npower = base ** exponent\n_private_name = 1\n"
        self.assertEqual("".join(strip_markdown_emphasis([source])), source)

    def test_preserves_unicode_and_string_contents(self):
        source = 'label = "✕ ☰ *literal* text"\n'
        self.assertEqual("".join(strip_markdown_emphasis([source])), source)

    def test_preserves_final_line_without_newline(self):
        self.assertEqual(
            "".join(strip_markdown_emphasis(["value = obj.", "*orEmpty*()"])),
            "value = obj.orEmpty()",
        )


if __name__ == "__main__":
    unittest.main()
