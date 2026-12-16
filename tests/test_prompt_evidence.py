import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.prompt_evidence import find_prompt_evidence


class PromptEvidenceTests(unittest.TestCase):
    def test_exact_prompt_uses_printed_box_and_preserves_example_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prompt.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.draw_rect(pymupdf.Rect(45, 62, 360, 177), fill=(0.96, 0.96, 0.96))
                page.insert_text((58, 83), "[System Prompt] Classify the user's example into one group.")
                page.insert_text((58, 105), "[User Prompt] Apply both examples below to the question.")
                page.insert_text((58, 128), "Example 1: Maple -> tree")
                page.insert_text((58, 151), "Example 2: Quartz -> mineral")
                page.insert_text((51, 192), "Figure 2: Prompt template used for tagging.")
                page.insert_text((51, 225), "Results and discussion.")
                document.save(path)
            result, source = find_prompt_evidence(path, "Quote the full prompt in Figure 2.")
            self.assertEqual(source["page"], 1)
            self.assertLess(result.index("Maple"), result.index("Quartz"))
            self.assertIn("[User Prompt]", result)
            self.assertNotIn("Results and discussion", result)
            system_prompt, _ = find_prompt_evidence(path, "Quote the full system prompt in Figure 2.")
            self.assertIn("[System Prompt]", system_prompt)
            self.assertNotIn("[User Prompt]", system_prompt)
            self.assertIsNone(find_prompt_evidence(path, "Quote the full prompt in Figure 20."))

    def test_evaluation_caption_only_supports_a_scoped_missing_prompt_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "score.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((70, 90), "Baseline 3-shot 46.7%")
                page.insert_text((54, 122), "Table 4: XYZ average 3-shot accuracy.")
                document.save(path)
            question = "What is the full prompt including the ordered examples for XYZ 3-shot?"
            answer, source = find_prompt_evidence(path, question)
            self.assertIn("chưa cung cấp", answer)
            self.assertNotIn("46.7", answer)
            self.assertEqual(source["page"], 1)
            self.assertLess(source["bbox"][1], 90)
            self.assertIsNone(find_prompt_evidence(path, "What is the XYZ 3-shot accuracy?"))
            self.assertIsNone(find_prompt_evidence(path, question.replace("3-shot", "5-shot")))


if __name__ == "__main__":
    unittest.main()
