import unittest

from mydev.ai_engine import AIEngine


class TestLanguageValidation(unittest.TestCase):

    def test_rejects_python_import_before_tsx_is_typed(self):
        with self.assertRaisesRegex(ValueError, "contains Python syntax"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                "from pathlib import Path",
            )

    def test_rejects_python_function_before_tsx_is_typed(self):
        with self.assertRaisesRegex(ValueError, "contains Python syntax"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                "def stream_and_apply_plan():",
            )

    def test_allows_valid_typescript_react_prefix(self):
        AIEngine._validate_stream_prefix(
            "src/Counter.tsx",
            "import React from 'react';\nexport default function Counter() {",
        )

    def test_does_not_apply_typescript_rules_to_python(self):
        AIEngine._validate_stream_prefix(
            "mydev/main.py",
            "from pathlib import Path",
        )


if __name__ == "__main__":
    unittest.main()
