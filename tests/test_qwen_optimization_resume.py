import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import run_qwen_optimization as runner


class QwenOptimizationResumeTests(unittest.TestCase):
    def test_ram_interruption_retries_only_unfinished_cases(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pdf = root / "source.pdf"
            pdf.write_bytes(b"%PDF-fixture")
            fixtures = root / "cases.jsonl"
            cases = [{"id": case, "question": f"Question {case}", "pdf_path": str(pdf)}
                     for case in ("first", "second")]
            fixtures.write_text("\n".join(json.dumps(row) for row in cases) + "\n", encoding="utf-8")
            output = root / "predictions.jsonl"
            model = SimpleNamespace(model="qwen3.5:4b", digest="same-runtime",
                                    details=SimpleNamespace(quantization_level="Q4_K_M"))
            client = SimpleNamespace(list=lambda: SimpleNamespace(models=[model]),
                                     ps=lambda: SimpleNamespace(models=[]))
            evidence = [{"chunk_id": "p0001-c001", "page_start": 1, "page_end": 1, "content": "Source."}]

            def guarded(_model, answer, record):
                if record["id"] == "second" and not output.with_suffix(".ram-errors.jsonl").exists():
                    record.update(ram_floor_hit=True, minimum_available_ram_bytes=1024)
                    raise RuntimeError("RAM floor reached during generation")
                return answer()

            with (
                patch("src.llm.ollama_client", return_value=client),
                patch("src.llm.answer_question", return_value={"answer": "Response [Trang 1]"}) as answer,
                patch.object(runner, "ingest_pdf_bytes", return_value=({"document_id": "test"}, True)),
                patch.object(runner, "retrieve", return_value=evidence),
                patch.object(runner, "guarded_answer", side_effect=guarded),
                patch.object(runner.psutil, "virtual_memory", return_value=SimpleNamespace(available=8 * 2**30)),
                patch.object(runner.time, "sleep"),
            ):
                with self.assertRaisesRegex(SystemExit, "Paused at the 1 GiB RAM floor"):
                    runner.run(fixtures, output, generate=True)
                completed_before_resume = output.read_bytes()
                self.assertEqual([row["id"] for row in runner.rows(output)], ["first"])
                runner.run(fixtures, output, generate=True, resume=True)
                self.assertTrue(output.read_bytes().startswith(completed_before_resume))
                self.assertEqual([row["id"] for row in runner.rows(output)], ["first", "second"])
                failures = runner.rows(output.with_suffix(".ram-errors.jsonl"))
                self.assertEqual([row["id"] for row in failures], ["second"])
                self.assertTrue(failures[0]["ram_floor_hit"])
                runner.run(fixtures, output, generate=True, resume=True)
                self.assertEqual([call.args[0] for call in answer.call_args_list], ["Question first", "Question second"])


if __name__ == "__main__":
    unittest.main()
