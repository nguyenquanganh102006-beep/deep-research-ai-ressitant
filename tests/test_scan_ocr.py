import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf
from httpx import ReadTimeout

from src.chunker import create_chunks
from src.llm import answer_question, needs_visual_evidence
from src.parser import parse_pdf, render_evidence_pages
from src.scan_ocr import focus_scan_region, ocr_fingerprint, scan_regions


def ocr_line(x, y, text):
    chars = [{"c": letter, "bbox": (x + 5 * i, y, x + 5 * (i + 1), y + 9)}
             for i, letter in enumerate(text)]
    return {"bbox": (x, y, x + 5 * len(text), y + 9), "spans": [{"chars": chars}]}


class ScanOCRTests(unittest.TestCase):
    def test_vietnamese_scan_translation_is_only_used_for_matching_supported_regions(self):
        evidence = [{
            "chunk_id": "p0001-c001", "page_start": 1, "page_end": 1, "text_source": "ocr",
            "content": "The best values for ModelNode-7 are a = 1.2 and b = 1.1, which we use throughout.",
            "ocr_regions": [{
                "text": "The best values for ModelNode-7 are a = 1.2 and b = 1.1, which we use throughout.",
                "bbox": [7, 50, 155, 70],
            }],
        }]
        question = "Các hệ số tốt nhất của ModelNode-7 là bao nhiêu?"
        response = SimpleNamespace(message=SimpleNamespace(content="Đoạn nguồn ghi hai giá trị [Trang 1]."),
                                   total_duration=0, prompt_eval_count=60, eval_count=12)
        for text, expected_region in (
            ("What are the best coefficients for ModelNode-7?", True),
            ("What are the best coefficients for ModelNode-8?", False),
            ("Which telescope did ModelNode-7 use?", False),
            (ReadTimeout("translation timed out"), False),
        ):
            with self.subTest(text=text), patch("src.llm.ollama_client") as client, \
                    patch("src.llm.SCAN_OCR_LANGUAGE", "eng"), \
                    patch("src.parser.render_page_png", return_value=b"region") as render:
                translation = text if isinstance(text, Exception) else SimpleNamespace(
                    message=SimpleNamespace(content=text), done_reason="stop"
                )
                client.return_value.chat.side_effect = [translation, response]
                result = answer_question(question, evidence, [(1, b"page")], scan_pdf_path=Path("scan.pdf"))
                translation_call, answer_call = client.return_value.chat.call_args_list
                self.assertEqual(translation_call.kwargs["messages"][-1]["content"], question)
                message = answer_call.kwargs["messages"][-1]
                self.assertIn(question, message["content"])
                if isinstance(text, str):
                    self.assertNotIn(text, message["content"])
                self.assertEqual(message["images"], [b"region"] if expected_region else [b"page"])
                self.assertEqual(result["scan_query_translation"]["used_for_crop"], expected_region)
                self.assertEqual(render.called, expected_region)

    def test_ocr_layout_keeps_columns_separate_and_refuses_an_obstructed_gutter(self):
        header_text = "A title that spans the middle of the full research document"
        header = ocr_line(60, 10, header_text)
        left = [ocr_line(20, y, "More scientific material in the left column.") for y in range(30, 110, 10)]
        right = [ocr_line(310, y, "The reported settings appear in the right column.") for y in range(30, 110, 10)]
        left.append(ocr_line(20, 110, "All left observations are grouped here."))
        right.append(ocr_line(310, 110, "The mean calibration parameter on Fold 2 was 0.55."))
        merged = {
            "bbox": (left[2]["bbox"][0], 50, right[2]["bbox"][2], 59),
            "spans": [*left[2]["spans"], *ocr_line(288, 50, "|")["spans"], *right[2]["spans"]],
        }
        rows = [line for index, pair in enumerate(zip(left, right)) for line in ((merged,) if index == 2 else pair)]
        scan = [{"lines": [header]}, {"lines": rows}]
        title, first, second = scan_regions(scan)
        self.assertEqual(title["text"], header_text)
        self.assertIn("All left observations", first["text"])
        self.assertIn("Fold 2 was 0.55", second["text"])
        self.assertLess(first["bbox"][2], second["bbox"][0])
        question = "What mean calibration parameter was used for Fold 2?"
        self.assertIsNone(focus_scan_region(question, [
            {"page_start": page, "ocr_regions": [second]} for page in (1, 2)
        ]))
        scan[1]["lines"].append(ocr_line(100, 75, "This sentence runs across both supposed columns."))
        self.assertEqual(len(scan_regions(scan)), 2)

    def test_mixed_pdf_ocr_preserves_pages_and_marks_source_for_visual_check(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mixed.pdf"
            with pymupdf.open() as document:
                page = document.new_page(width=200, height=200)
                page.insert_text((40, 60), "Native paragraph on page one.")
                raster = page.get_pixmap()
                page = document.new_page(width=200, height=200)
                page.insert_image(page.rect, pixmap=raster)
                page.insert_text((95, 190), "2")
                document.new_page(width=200, height=200)
                document.save(path)

            native, _ = parse_pdf(path, 3)
            missing, _ = parse_pdf(path, 3, ocr_tessdata=folder)
            self.assertTrue(missing[1]["ocr_failed"])
            self.assertEqual(missing[1]["markdown"], native[1]["markdown"])
            self.assertNotIn("ocr_failed", missing[2])
            missing_key = ocr_fingerprint(folder, "eng")
            (Path(folder) / "eng.traineddata").write_bytes(b"fixture")
            self.assertNotEqual(ocr_fingerprint(folder, "eng"), missing_key)

            ocr_page = object()
            recognized_pages = []
            native_get_text = pymupdf.Page.get_text

            def recognize(page, **kwargs):
                recognized_pages.append(page.number + 1)
                return ocr_page

            def get_text(page, *args, **kwargs):
                if kwargs.get("textpage") is ocr_page:
                    if args == ("words",):
                        return [(7, 50, 52, 59, "The study", 0, 0, 0)]
                    return {"blocks": [
                        {"lines": [ocr_line(7, 50, "The study enrolled 137 participants:")]},
                        {"lines": [ocr_line(10, 65, "72 women and 65 men.")]},
                    ]}
                return native_get_text(page, *args, **kwargs)

            with patch.object(pymupdf.Page, "get_textpage_ocr", autospec=True, side_effect=recognize), \
                    patch.object(pymupdf.Page, "get_text", get_text):
                pages, markdown = parse_pdf(path, 3, ocr_tessdata=folder)
            self.assertEqual(recognized_pages, [2])
            self.assertEqual(pages[0], native[0])
            self.assertEqual(pages[2], native[2])
            self.assertIn("<!-- Page 2 -->\n\nThe study enrolled 137 participants:", markdown)

            evidence = create_chunks(pages)
            question = "How many enrolled participants were reported?"
            self.assertTrue(needs_visual_evidence(question, evidence))
            self.assertEqual(evidence[1]["text_source"], "ocr")
            images = render_evidence_pages(path, evidence, question=question, max_pages=1)
            self.assertEqual([page for page, _ in images], [2])
            response = SimpleNamespace(message=SimpleNamespace(content="137 người [Trang 2]."),
                                       total_duration=0, prompt_eval_count=60, eval_count=12)
            with patch("src.llm.ollama_client") as client:
                client.return_value.chat.return_value = response
                result = answer_question(question, evidence, images, scan_pdf_path=path)
            prompt = client.return_value.chat.call_args.kwargs["messages"][-1]["content"]
            self.assertIn("đối chiếu chữ, số và ký hiệu", prompt)
            self.assertIn("137 participants", prompt)
            self.assertIn("Native paragraph on page one", prompt)
            self.assertEqual(result["evidence_pages"], [1, 2])
            self.assertEqual(result["scan_evidence"]["page"], 2)
            self.assertGreaterEqual(result["scan_evidence"]["bbox"][3], 74)
