import unittest

from mydev.ai_engine import AIEngine


class TestLanguageValidation(unittest.TestCase):

    def test_rejects_python_import_before_tsx_is_typed(self):
        with self.assertRaisesRegex(ValueError, "Python syntax"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                "from pathlib import Path",
            )

    def test_rejects_python_function_before_tsx_is_typed(self):
        with self.assertRaisesRegex(ValueError, "Python syntax"):
            AIEngine._validate_stream_prefix(
                "src/Counter.tsx",
                "def stream_and_apply_plan():",
            )

    def test_allows_valid_typescript_react_prefix(self):
        AIEngine._validate_stream_prefix(
            "src/Counter.tsx",
            "import React from 'react';\nexport default function Counter() {",
        )

    def test_tsx_uses_react_typescript_generator_instead_of_generic_agent_prompt(self):
        prompt = AIEngine._source_system_instructions("src/Counter.tsx")

        self.assertIn("expert React and TypeScript code generator", prompt)
        self.assertIn("ONLY task is to write the complete source code", prompt)
        self.assertIn("Never output Python syntax", prompt)
        self.assertNotIn("You are MyDev AI", prompt)

    def test_typescript_uses_target_language_prompt(self):
        prompt = AIEngine._source_system_instructions("src/types.ts")

        self.assertIn("expert TypeScript source-code generator", prompt)
        self.assertIn("Never output Python", prompt)

    def test_does_not_apply_typescript_rules_to_python(self):
        AIEngine._validate_stream_prefix(
            "mydev/main.py",
            "from pathlib import Path",
        )


if __name__ == "__main__":
    unittest.main()
