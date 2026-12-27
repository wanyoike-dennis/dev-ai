import tempfile
import unittest
from pathlib import Path

from mydev.project import ProjectInspector


class TestRelevantProjectContext(unittest.TestCase):

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary_directory.name)
        (self.workspace / "src").mkdir()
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
        self.assertNotIn("unrelated.py", context)

    def test_context_respects_character_budget(self):
        context = self.inspector.get_relevant_context(
            "payment service",
            maximum_characters=500,
            refresh_index=True,
        )

        self.assertLessEqual(len(context), 500)


if __name__ == "__main__":
    unittest.main()
