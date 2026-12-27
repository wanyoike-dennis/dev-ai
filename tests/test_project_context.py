import tempfile
import unittest
from pathlib import Path

from mydev.project import ProjectInspector


class TestRelevantProjectContext(unittest.TestCase):

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary_directory.name)
        (self.workspace / "src").mkdir()
        (self.workspace / "tests").mkdir()
        (self.workspace / ".venv" / "Lib").mkdir(parents=True)

        (self.workspace / "src" / "payment_service.py").write_text(
            "class PaymentService:\n"
            "    def process_payment(self, amount):\n"
            "        return amount\n",
            encoding="utf-8",
        )
        (self.workspace / "src" / "unrelated.py").write_text(
            "def render_calendar():\n"
            "    return []\n",
            encoding="utf-8",
        )
        (self.workspace / "tests" / "test_indentation.py").write_text(
            "class TestIndentation(unittest.TestCase):\n"
            "    def test_method_indentation(self):\n"
            "        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        (self.workspace / "tests" / "test_payment_service.py").write_text(
            "class TestPaymentService(unittest.TestCase):\n"
            "    def test_process_payment(self):\n"
            "        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        (self.workspace / ".env").write_text(
            "API_TOKEN=must-not-enter-context\n",
            encoding="utf-8",
        )
        (self.workspace / ".venv" / "Lib" / "secret.py").write_text(
            "PRIVATE_VALUE = 'must-not-enter-context'\n",
            encoding="utf-8",
        )

        self.inspector = ProjectInspector()
        self.inspector.set_workspace(self.workspace)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_context_includes_relevant_source_contents(self):
        context = self.inspector.get_relevant_context(
            "update payment service processing",
            refresh_index=True,
        )

        self.assertIn("FILE: src/payment_service.py", context)
        self.assertIn("class PaymentService:", context)
        self.assertIn("process_payment", context)

    def test_context_excludes_environment_and_ignored_directories(self):
        context = self.inspector.get_relevant_context(
            "payment service",
            refresh_index=True,
        )

        self.assertNotIn("must-not-enter-context", context)
        self.assertNotIn(".venv", context)

    def test_context_respects_character_budget(self):
        context = self.inspector.get_relevant_context(
            "payment service",
            maximum_characters=500,
            refresh_index=True,
        )

        self.assertLessEqual(len(context), 500)

    def test_unrelated_source_files_are_not_selected_by_extension_alone(self):
        relevant_files = self.inspector.get_relevant_files(
            "Create a Python file named indentation_test.py containing "
            "a class with three methods, each method containing one "
            "statement. Include blank lines between methods.",
            refresh_index=True,
        )

        selected_paths = {item["path"] for item in relevant_files}

        self.assertNotIn("src/payment_service.py", selected_paths)
        self.assertNotIn("src/unrelated.py", selected_paths)
        self.assertNotIn("tests/test_indentation.py", selected_paths)
        self.assertNotIn("tests/test_payment_service.py", selected_paths)

    def test_explicit_testing_request_includes_relevant_test_file(self):
        relevant_files = self.inspector.get_relevant_files(
            "add unit tests for payment service processing",
            refresh_index=True,
        )

        selected_paths = {item["path"] for item in relevant_files}

        self.assertIn("tests/test_payment_service.py", selected_paths)


if __name__ == "__main__":
    unittest.main()
