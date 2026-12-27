import json
import unittest
from unittest.mock import Mock, patch

from mydev.ai_engine import AIEngine


class FakeStreamingResponse:

    def __init__(self, packets):
        self.packets = packets

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def __iter__(self):
        for packet in self.packets:
            yield (json.dumps(packet) + "\\n").encode("utf-8")


class TestAIEngineStreaming(unittest.TestCase):

    def setUp(self):
        self.engine = AIEngine()

    def test_plan_changes_validates_and_normalizes_file_targets(self):
        self.engine._request = Mock(return_value=json.dumps({
            "summary": "Add a payment helper.",
            "files": [{
                "path": "src\\services\\payment.py",
                "action": "create",
                "reason": "The service does not exist yet.",
            }],
        }))

        plan = self.engine.plan_changes(
            "Add payment processing",
            "PROJECT TECHNOLOGIES: Python",
        )

        self.assertEqual(plan["summary"], "Add a payment helper.")
        self.assertEqual(plan["files"][0]["path"], "src/services/payment.py")

    def test_plan_rejects_parent_directory_traversal(self):
        self.engine._request = Mock(return_value=json.dumps({
            "summary": "Unsafe plan",
            "files": [{
                "path": "../outside.py",
                "action": "create",
                "reason": "Unsafe",
            }],
        }))

        with self.assertRaises(ValueError):
            self.engine.plan_changes("Make a change", "Project context")

    def test_stream_file_content_yields_incremental_ollama_fragments(self):
        response = FakeStreamingResponse([
            {"message": {"content": "def answer():\\n"}},
            {"message": {"content": "    return 42\\n"}, "done": False},
            {"message": {}, "done": True},
        ])

        with patch("urllib.request.urlopen", return_value=response):
            fragments = list(self.engine.stream_file_content(
                "Add an answer helper",
                "PROJECT TECHNOLOGIES: Python",
                {
                    "path": "src/answer.py",
                    "action": "create",
                    "reason": "New helper module",
                },
            ))

        self.assertEqual(
            fragments,
            ["def answer():\\n", "    return 42\\n"],
        )


if __name__ == "__main__":
    unittest.main()
