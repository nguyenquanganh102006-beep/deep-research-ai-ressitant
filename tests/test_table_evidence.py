import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pymupdf

from src.scan_table import _localized_corrections
from src.table_evidence import (
    _grouped_table_rows,
    compare_table_rates,
    find_table_evidence,
    find_table_rate_note,
)


class NumberedTableTests(unittest.TestCase):
    def test_reads_table_below_caption_after_prose_with_numbers(self):
        path = self.path.with_name("caption-above.pdf")
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((45, 60), "The simulations started in 1998 and ran until 2020.")
            page.insert_text((45, 72), "In that time we made 1000 runs in 5 distinct scenarios.")
            page.insert_text((45, 100), "Table 11: Accuracy under alternative scenarios.")
            for y, row in [(123, ("Model", "Train", "Test")), (140, ("A", "75.0", "61.2")), (157, ("B", "71.0", "60.0"))]:
                for x, value in zip((45, 190, 290), row):
                    page.insert_text((x, y), value)
            document.save(path)

        result = find_table_evidence(path, "Find model B in Table 11", [{"page_start": 1, "page_end": 1}])

        self.assertTrue(result["caption_above"])
        self.assertIn("60.0", result["content"])
        self.assertNotIn("simulations", result["content"])
    def test_compare_rates_only_when_both_values_match_named_rows(self):
        table = {"page_start": 1, "content": "Table 10: Score\n\nJune 2024 Forecast    56.8%\nModel B 5-shot    61.2%"}
        q = "Có đúng dự báo tháng 6/2024 (56.8%) cao hơn điểm 5-shot của Model B (61.2%) trong Table 10 không?"
        self.assertIn("chênh lệch 4,4 điểm phần trăm [Trang 1]", compare_table_rates(q, table))
        self.assertTrue(compare_table_rates(q, table).startswith("Không"))
        self.assertTrue(compare_table_rates(q.replace("cao", "thấp"), table).startswith("Đúng"))
        self.assertIsNone(compare_table_rates(q.replace("6/2024", "7/2024"), table))
        self.assertIsNone(compare_table_rates(q.replace("5-shot", "10-shot"), table))
        self.assertIsNone(compare_table_rates(q.replace("56.8", "65.8"), table))
        self.assertIsNone(compare_table_rates(q, dict(table, text_source="ocr")))
        self.assertIsNone(compare_table_rates(q, dict(table, content=table["content"] + "\nModel B    63.2%")))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "table.pdf"
        with pymupdf.open() as document:
            for _ in range(2):
                page = document.new_page()
                page.insert_text((78, 65), "Figure 3: An unrelated plot reaches 87.0%.")
                for y, cells in [
                    (80, ["Model", "Steps", "Score"]),
                    (94, ["A", "100K", "93.0/87.0"]),
                    (108, ["B", "300K", "94.0/88.0"]),
                ]:
                    for x, cell in zip((80, 180, 280), cells):
                        page.insert_text((x, y), cell)
                page.insert_text((78, 128), "Table 10: Scores for both models.")
            document.save(self.path)

    def test_preserves_paired_values_and_exact_caption(self):
        evidence = [{"page_start": 1, "page_end": 1}]
        result = find_table_evidence(self.path, "Trong Bảng 10, giá trị thứ hai?", evidence)
        self.assertEqual(result["page_start"], 1)
        self.assertIn("giá trị thứ hai 88.0", result["content"])
        self.assertIn("300K", result["content"])
        self.assertNotIn("Figure 3", result["content"])
        self.assertGreater(result["bbox"][1], 65)
        self.assertIsNone(find_table_evidence(self.path, "Table 1", evidence))

    def test_keeps_units_only_from_a_paragraph_referring_to_the_same_table(self):
        table = {"section": "Table 1", "content": "Table 1: Accuracy\n\nModel A  11.5\nModel B  76.2\nModel C  80.0"}
        question = "What was the accuracy of Model B in Table 1?"
        note = "In Table 1, accuracy increases from 11.5% to 76.2%."
        chunks = [
            {"page_start": 6, "page_end": 6, "content": note.replace("Table 1", "Table 10")},
            {"page_start": 7, "page_end": 7, "content": note.replace("11.5%", "60.0%")},
            {"page_start": 8, "page_end": 8, "content": note + "\n\nMore paper text."},
        ]

        self.assertIsNone(find_table_rate_note(table, question, chunks[:2]))
        self.assertIsNone(find_table_rate_note(table, question.replace("Model B", "Model C"), chunks))
        result = find_table_rate_note(table, question, chunks)
        self.assertEqual(result["page_start"], 8)
        self.assertEqual(result["content"], note)

    def test_ambiguous_or_multi_table_question_uses_regular_evidence(self):
        evidence = [{"page_start": 1, "page_end": 2}]
        self.assertIsNone(find_table_evidence(self.path, "Table 10", evidence))
        self.assertIsNone(find_table_evidence(
            self.path, "Table 10", [{"page_start": 1, "page_end": 1}], search_pdf=True
        ))
        self.assertIsNone(find_table_evidence(self.path, "Table 10 vs Table 11", evidence[:1]))

    def test_fallback_finds_a_unique_caption_outside_retrieval(self):
        unique = self.path.with_name("unique.pdf")
        with pymupdf.open(self.path) as document:
            document.delete_page(1)
            document.new_page()
            document.save(unique)
        evidence = [{"page_start": 2, "page_end": 2}]
        self.assertIsNone(find_table_evidence(unique, "Table 10", evidence))
        result = find_table_evidence(unique, "Table 10", evidence, search_pdf=True)
        self.assertEqual(result["page_start"], 1)
        self.assertTrue(result["recovered_by_caption"])
        self.assertIsNone(find_table_evidence(self.path, "Table 10", [], search_pdf=True))

    def test_grouped_rows_use_the_left_label_for_each_group(self):
        bounds = pymupdf.Rect(0, 0, 500, 180)
        blocks = [
            (100, 80, 400, 90, "Model\nParameters\nAvg\n", 0, 0),
            (100, 91, 400, 110, "A\n42M\n11.2\nB\n22M\n11.3\n", 1, 0),
            (10, 92, 85, 106, "Dense\nE=256\n", 2, 0),
            (100, 111, 400, 130, "A\n39M\n12.4\nB\n19M\n12.6\n", 3, 0),
            (10, 112, 85, 126, "Dense\nE=128\n", 4, 0),
        ]

        body = _grouped_table_rows(blocks, bounds)

        self.assertEqual(body.splitlines(), [
            "Group | Model | Parameters | Avg",
            "Dense E=256 | A | 42M | 11.2",
            "Dense E=256 | B | 22M | 11.3",
            "Dense E=128 | A | 39M | 12.4",
            "Dense E=128 | B | 19M | 12.6",
        ])
        self.assertIsNone(_grouped_table_rows(blocks[:-1], bounds))

    def test_grouped_rows_allow_extra_model_sizes_and_boolean_columns(self):
        bounds = pymupdf.Rect(0, 0, 500, 180)
        blocks = [
            (100, 80, 400, 90, "Model\nParameters\nDepth\nShared\n", 0, 0),
            (100, 91, 400, 109, "Small\n30M\n12\nFalse\nLarge\n60M\n24\nFalse\n", 1, 0),
            (10, 92, 85, 106, "Dense\n", 2, 0),
            (100, 110, 400, 145, "Small\n12M\n12\nTrue\nLarge\n20M\n24\nTrue\nXL\n35M\n36\nTrue\n", 3, 0),
            (10, 121, 85, 137, "Compact\n", 4, 0),
        ]
        body = _grouped_table_rows(blocks, bounds)
        self.assertIn("Dense | Large | 60M | 24 | False", body)
        self.assertIn("Compact | Large | 20M | 24 | True", body)
        self.assertIn("Compact | XL | 35M | 36 | True", body)
        incompatible = blocks.copy()
        x0, y0, x1, y1, text, index, kind = incompatible[3]
        incompatible[3] = (x0, y0, x1, y1, text.replace("20M", "True"), index, kind)
        self.assertIsNone(_grouped_table_rows(incompatible, bounds))

    def test_scanned_rows_bind_repeated_labels_to_their_group(self):
        scan = self.path.with_name("scan.pdf")
        with pymupdf.open() as document:
            page = document.new_page(width=350, height=260)
            for y in (55, 75, 111):
                page.draw_line((40, y), (310, y), width=1)
            document.new_page(width=350, height=260)
            document.save(scan)

        def word(x, y, text):
            return [x, y - 3, x + len(text) * 4, y + 3, text]

        words = [word(70, 65, "Model"), word(160, 65, "Parameters"), word(250, 65, "Avg")]
        for y, label, size, score, group in (
            (86, "shared", "64M", "81.7", "E=128"), (102, "not-shared", "89M", "81.6", ""),
            (122, "shared", "83M", "81.6", "E=768"), (138, "not-shared", "108M", "82.3", ""),
        ):
            words.extend([word(95, y, label), word(165, y, size), word(253, y, score)])
            if group:
                words.append(word(45, y, group))
        heading = {"text": "Table 10: Comparison on all tasks.", "bbox": [31, 148, 319, 159]}
        scan_meta = {"page_number": 1, "ocr_regions": [heading], "ocr_words": words}
        query = "Table 10, compare shared and not-shared results with E=128."
        evidence = [{"page_start": 2, "page_end": 2}]
        table = find_table_evidence(scan, query, evidence, search_pdf=True, scan_pages=[scan_meta])
        self.assertTrue(table["recovered_by_caption"])
        self.assertEqual(table["page_start"], 1)
        self.assertEqual(table["text_source"], "ocr")
        self.assertIn("E=128 | shared | 64M | 81.7", table["content"])
        self.assertIn("E=768 | not-shared | 108M | 82.3", table["content"])
        self.assertIsNone(find_table_evidence(scan, query, evidence, search_pdf=True, scan_pages=[
            scan_meta, dict(scan_meta, page_number=2),
        ]))
        self.assertIsNone(find_table_evidence(scan, query, evidence, scan_pages=[scan_meta]))
        self.assertIsNone(find_table_evidence(scan, query, evidence, search_pdf=True, scan_pages=[
            dict(scan_meta, page_number=2),
        ]))

    def test_localized_table_ocr_requires_agreement_at_the_same_cell(self):
        with pymupdf.open() as document:
            page = document.new_page(width=240, height=150)
            bounds = page.rect
            word = (100, 40, 120, 49, "71.57")
            rows = [(44.5, [word])]
            proposal = ((110, 44.5, "77.57"),)
            packs = (("eng", "fixture"),)
            with patch("src.scan_table._ocr_crop", side_effect=[proposal, proposal]):
                self.assertEqual(_localized_corrections(page, bounds, rows, "packs", "eng", packs), {word: "77.57"})
            with patch("src.scan_table._ocr_crop", side_effect=[proposal, ((110, 44.5, "71.57"),)]):
                self.assertEqual(_localized_corrections(page, bounds, rows, "packs", "eng", packs), {})

    def test_numbered_continuation_keeps_exact_labels_columns_and_pages(self):
        for repeated_header in ("0.5", "0.7"):
            with self.subTest(repeated_header=repeated_header):
                path = self.path.with_name(f"continued_{repeated_header}.pdf")
                with pymupdf.open() as document:
                    for caption, dataset, score, column in (
                        ("Table 10: Results", "Red Valley", "0.18", "0.5"),
                        ("Table 10 - continued from previous page", "Green Hills", "0.42", "0.5"),
                        ("Table 10 (continued): Results", "Blue Lake", "-0.10", repeated_header),
                    ):
                        page = document.new_page()
                        page.insert_text((60, 66), caption)
                        for x in (60, 190, 270, 345, 420):
                            page.draw_line((x, 82), (x, 138))
                        for y in (82, 110, 138):
                            page.draw_line((60, y), (420, y))
                        for y, cells in ((100, ["Data", "Method", "0.0", column]),
                                         (128, [dataset, "Spline", "0.02", score])):
                            for x, cell in zip((68, 198, 278, 353), cells):
                                page.insert_text((x, y), cell)
                    document.save(path)
                question = "What did Spline score for Red Valley and Blue Lake at 0.5 in Table 10?"
                evidence = [{"page_start": 2, "page_end": 2}]
                result = find_table_evidence(path, question, evidence, search_pdf=True)
                if repeated_header == "0.7":
                    self.assertIsNone(result)
                    continue
                from general_qa.answer import ask
                from general_qa.evidence import collect

                tables = [r for r in collect(path, question, evidence) if r.kind == "table"]
                self.assertEqual([r.page for r in tables], [1, 3])
                self.assertFalse(any(r.single_page for r in tables))
                with pymupdf.open(path) as pdf:
                    for region, expected in zip(tables, ("0.18", "-0.10")):
                        page = pdf[region.page - 1]
                        self.assertIn(expected, page.get_text(clip=region.box))
                client = Mock()
                client.chat.return_value.done_reason = "stop"
                client.chat.return_value.message.content = json.dumps({
                    "claims": [{"answer": "0.18 and -0.10", "status": "supported", "sources": [1, 2]}]
                })
                with patch.dict("os.environ", {"DEEPRESEARCH_TABLE_VISION": "1"}):
                    answer = ask(question, path, evidence, "qwen3.5:4b", client)
                self.assertEqual(answer["citations"], [1, 3])
                self.assertEqual([r["page"] for r in answer["table_evidence"]["regions"]], [1, 3])
                client.chat.assert_called_once()
                first, last = result["parts"]
                self.assertEqual((first["page_start"], last["page_start"]), (1, 3))
                self.assertIn("Data | Method | 0.5\nRed Valley | Spline | 0.18", first["content"])
                self.assertIn("Blue Lake | Spline | -0.10", last["content"])
                self.assertNotIn("0.02", first["content"] + last["content"])


if __name__ == "__main__":
    unittest.main()
