import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class KnowledgeSearchTests(unittest.TestCase):
    def test_returns_relevant_passage_and_source(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            knowledge_dir = root / "knowledge"
            knowledge_dir.mkdir()
            (knowledge_dir / "handover.md").write_text(
                "# Unit A-101\n\nThe handover date is 30 June 2027.",
                encoding="utf-8",
            )

            result = server.ask("What is the handover date for A-101?", knowledge_dir)

        self.assertTrue(result["knowledge_found"])
        self.assertIn("30 June 2027", result["reply"])
        self.assertEqual(result["sources"], ["knowledge/handover.md"])

    def test_ignores_unsupported_files_and_unrelated_passages(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            knowledge_dir = Path(temporary_directory)
            (knowledge_dir / "secrets.json").write_text(
                '{"password": "not searchable"}',
                encoding="utf-8",
            )
            (knowledge_dir / "office.txt").write_text(
                "The office is closed on Friday.",
                encoding="utf-8",
            )

            result = server.search_knowledge("What is the handover date?", knowledge_dir)

        self.assertEqual(result, [])

    def test_uses_rule_based_bot_when_no_knowledge_matches(self):
        class FakeRuntime:
            def turn(self, message, memory):
                return {"reply": "fallback reply", "module": "greeting"}

        with tempfile.TemporaryDirectory() as temporary_directory:
            knowledge_dir = Path(temporary_directory)
            with patch("server.runtime", return_value=FakeRuntime()):
                result = server.ask("hello there", knowledge_dir)

        self.assertFalse(result["knowledge_found"])
        self.assertEqual(result["reply"], "fallback reply")
        self.assertEqual(result["sources"], [])


if __name__ == "__main__":
    unittest.main()
