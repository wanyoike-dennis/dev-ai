import unittest

from mydev.ai_engine import AIEngine


class TestStreamedFileGenerationSafety(unittest.TestCase):

    def test_rejects_development_plan_json_as_python_source(self):
        plan = """{
  "summary": "Implement a calculator.",
  "files": [
    {
      "path": "calculator.py",
      "action": "replace",
      "reason": "Add calculator functionality."
    }
  ]
}"""
        with self.assertRaisesRegex(ValueError, "development plan instead of Python source"):
            AIEngine._validate_generated_content("calculator.py", plan)

    def test_accepts_valid_python_source(self):
        source = "def add(a, b):\n    return a + b\n"
        self.assertIsNone(
            AIEngine._validate_generated_content("calculator.py", source)
        )

    def test_excludes_target_file_but_keeps_other_project_context(self):
        context = (
            "PROJECT TECHNOLOGIES:\nPython"
            "\n\nFILE: calculator.py\nCONTENT:\n{ stale plan }"
            "\n\nFILE: helpers.py\nCONTENT:\ndef helper(): pass"
        )
        filtered = AIEngine._exclude_target_file_context(
            context,
            "calculator.py",
        )
        self.assertNotIn("stale plan", filtered)
        self.assertNotIn("FILE: calculator.py", filtered)
        self.assertIn("FILE: helpers.py", filtered)
        self.assertIn("def helper(): pass", filtered)


if __name__ == "__main__":
    unittest.main()
