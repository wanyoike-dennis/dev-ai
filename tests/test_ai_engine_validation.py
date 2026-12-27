import unittest

from mydev.ai_engine import AIEngine


class TestAIEngineValidation(unittest.TestCase):

    def setUp(self):
        self.engine = AIEngine()

    def test_rejects_parent_directory_traversal(self):
        with self.assertRaises(ValueError):
            self.engine._validate_path("../outside.py")

    def test_rejects_absolute_paths(self):
        with self.assertRaises(ValueError):
            self.engine._validate_path("C:\\temp\\outside.py")

    def test_rejects_environment_files(self):
        with self.assertRaises(ValueError):
            self.engine._validate_path(".env.production")

    def test_normalizes_windows_separators(self):
        self.assertEqual(
            self.engine._validate_path("src\\services\\payments.py"),
            "src/services/payments.py",
        )

    def test_parses_valid_complete_file_proposal(self):
        proposal = self.engine._parse_proposal(
            '{"summary":"Add a helper","changes":['
            '{"path":"src/helper.py","action":"create",'
            '"content":"def answer():\\n    return 42"}]}'
        )

        self.assertEqual(proposal["summary"], "Add a helper")
        self.assertEqual(len(proposal["changes"]), 1)
        self.assertEqual(
            proposal["changes"][0]["content"],
            "def answer():\n    return 42\n",
        )

    def test_rejects_duplicate_paths(self):
        answer = (
            '{"summary":"Duplicate","changes":['
            '{"path":"src/helper.py","action":"create","content":"x"},'
            '{"path":"src/helper.py","action":"replace","content":"y"}]}'
        )

        with self.assertRaises(RuntimeError):
            self.engine._parse_proposal(answer)


if __name__ == "__main__":
    unittest.main()
