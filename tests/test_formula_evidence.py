import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pymupdf

from src.formula_evidence import (
    _restore_standalone_radicals, find_derived_equation, find_existence_bound, find_formula_addend,
    find_formula_implication,
    find_numbered_statement,
    find_parameter_assignments,
)
from src.llm import answer_question


class DerivedEquationTests(unittest.TestCase):
    def test_numbered_statement_excludes_a_different_proof_and_disambiguates_references(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "statements.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 65), "Corollary 4.6 is cited later in the discussion.")
                page.insert_text((72, 95), "Corollary 4.60. For every input, three classes suffice.", fontname="hebo")
                page = document.new_page()
                page.insert_text((72, 65), "Corollary 4.6. For every positive input, two classes suffice.", fontname="hebo")
                page.insert_text((72, 88), "Proof. The matrix A is lower triangular, that is, all entries with i < j vanish.")
                page.insert_text((72, 101), "The two cases are even and odd.")
                page.insert_text((72, 119), "Proof of Theorem 4.7. A different statement uses four classes.", fontname="hebo")
                document.save(path)
            summary = find_numbered_statement(path, "Hệ quả 4.6 nêu điều kiện và kết luận gì?")
            self.assertEqual(summary["page_start"], 2)
            self.assertIn("two classes suffice", summary["content"])
            self.assertNotIn("Proof.", summary["content"])
            proof = find_numbered_statement(path, "Why does the proof of Corollary 4.6 establish the result?")
            self.assertTrue(proof["includes_proof"])
            self.assertIn("even and odd", proof["content"])
            self.assertEqual(proof["proof_relation"], "The matrix A is lower triangular, that is, all entries with i < j vanish")
            self.assertNotIn("four classes", proof["content"])
            self.assertIsNone(find_numbered_statement(path, "What do Corollary 4.6 and Theorem 4.7 say?"))
            self.assertIsNone(find_numbered_statement(path, "How many classes does Corollary 4.6 require?"))
            self.assertIsNone(find_numbered_statement(path, "What is the proof of Corollary 4.60?"))

            with pymupdf.open(path) as document:
                document.fullcopy_page(1)
                document.saveIncr()
            self.assertIsNone(find_numbered_statement(path, "What does Corollary 4.6 state?"))

    def test_implication_keeps_the_local_relation_and_quoted_equality(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "formula.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                for x, y, text in (
                    (72, 80, "For scalar observations the linear model has the local curvature given below."),
                    (125, 110, "H := A(t) = B"),
                    (72, 142, "The Hessian is independent of w. All global minima have the same curvature."),
                    (72, 185, "The centered transform is invariant under a change of scale in this setting."),
                    (140, 214, "F(t) = F(at)"),
                    (140, 260, "dF(t)/dt = c"),
                ):
                    page.insert_text((x, y), text)
                document.save(path)
            evidence = [{"page_start": 1, "page_end": 1}]
            question = "What is the Hessian here and what does that imply about the optima?"
            region = find_formula_implication(path, question, evidence)
            self.assertEqual(region["stated_relation"], "The Hessian is independent of w.")
            self.assertIn("H := A(t) = B", region["content"])
            self.assertNotIn("centered transform", region["content"])
            transform = find_formula_implication(path, "What changes in F(t), and what does it show?", evidence)
            self.assertIn("F(t) = F(at)", transform["content"])
            self.assertNotIn("dF(t)/dt", transform["content"])
            self.assertIsNone(find_formula_implication(path, "What is the Hessian?", evidence))
            self.assertIsNone(find_formula_implication(path, "What does this imply about the Hessian?", evidence))

            response = SimpleNamespace(message=SimpleNamespace(content="Công thức và lý do [Trang 1]."),
                                       total_duration=0, prompt_eval_count=110, eval_count=10)
            with patch("src.llm.ollama_client") as client:
                client.return_value.chat.return_value = response
                result = answer_question(question, evidence, formula_pdf_path=path)
            message = client.return_value.chat.call_args.kwargs["messages"][-1]
            self.assertIn("«The Hessian is independent of w.»", message["content"])
            self.assertEqual(len(message["images"]), 1)
            self.assertEqual(result["formula_evidence"]["page"], 1)

            with pymupdf.open(path) as document:
                document.fullcopy_page(0)
                document.saveIncr()
            self.assertIsNone(find_formula_implication(path, question, [{"page_start": 1, "page_end": 2}]))

    def test_named_addend_recovers_the_assignment_on_a_page_outside_retrieval(self):
        question = "Fβ(t) cộng thêm gì ngoài giá trị trung bình?"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "addend.pdf"
            with pymupdf.open() as document:
                for rows in (
                    [(72, 110, "Fβ(t) − C"), (72, 132, "Fγ(t) = m + u")],
                    [(300, 110, "Fβ(t) = m + w"), (72, 110, "Left column"), (300, 135, "Unrelated")],
                ):
                    page = document.new_page()
                    writer = pymupdf.TextWriter(page.rect)
                    for x, y, line in rows:
                        writer.append((x, y), line)
                    writer.write_text(page)
                document.save(path)

            result = find_formula_addend(path, question)
            self.assertEqual(result["page_start"], 2)
            self.assertEqual(result["content"], "Fβ(t) = m +")
            self.assertGreater(result["bbox"][0], 280)
            self.assertLess(result["bbox"][3], 130)
            self.assertIsNone(find_formula_addend(path, question.replace("Fβ", "Fα")))
            self.assertIsNone(find_formula_addend(path, question + " Và giải thích tại sao?"))
            reply = SimpleNamespace(message=SimpleNamespace(content="$w$ [Trang 2]."),
                                    total_duration=0, prompt_eval_count=100, eval_count=12)
            with patch("src.llm.ollama_client") as client:
                client.return_value.chat.return_value = reply
                answer = answer_question(question, [{"page_start": 1, "page_end": 1}], formula_pdf_path=path)
            request = client.return_value.chat.call_args.kwargs["messages"]
            self.assertIn("following the plus sign", request[0]["content"])
            self.assertEqual(len(request[1]["images"]), 1)
            self.assertEqual(answer["evidence_pages"], [2])
            self.assertEqual(answer["formula_evidence"]["page"], 2)

            with pymupdf.open(path) as document:
                document.new_page().insert_text((72, 110), "Fb(t) = b + z")
                document.new_page().insert_text((72, 110), "Fb(t) = a + y")
                document.saveIncr()
            self.assertIsNone(find_formula_addend(path, "What is added in Fb(t)?"))

    def test_pdf_radical_bar_preserves_operand_boundary(self):
        lines = [
            (pymupdf.Rect(2, 14, 21, 25), "α =", []),
            (pymupdf.Rect(24, 10, 30, 28), "p", [{"font": "CMEX10", "origin": (24, 14)}]),
            (pymupdf.Rect(30, 15, 70, 25), "z + ε", []),
        ]
        page = Mock()
        page.get_bboxlog.return_value = [("stroke-path", (30, 13.6, 70, 14))]
        page.get_text.side_effect = lambda *, clip: "z + ε" if clip.x1 >= 70 else "z"
        self.assertEqual(_restore_standalone_radicals(page, lines), "α = sqrt(z + ε)")
        page.get_bboxlog.return_value = [("stroke-path", (30, 13.6, 36, 14))]
        self.assertEqual(_restore_standalone_radicals(page, lines), "α = sqrt(z) + ε")
        page.get_bboxlog.return_value = []
        self.assertEqual(_restore_standalone_radicals(page, lines), "α =\np\nz + ε")

    def test_parameter_pair_keeps_assignments_and_reason_in_the_source_crop(self):
        question = "Why do both appear, and what values of alpha and lambda were used?"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "parameters.pdf"
            with pymupdf.open() as document:
                for rows in (
                    [(70, 90, "Both values control the fit."), (70, 112, "α = 0.25 and"), (70, 135, "λ = 0.9.")],
                    [(70, 112, "α = 0.25 and λ = 0.9."), (70, 220, "Another setting uses α = 0.75.")],
                    [(70, 112, "α = 0.25"), (330, 112, "λ = 0.9.")],
                ):
                    page = document.new_page()
                    writer = pymupdf.TextWriter(page.rect)
                    for x, y, line in rows:
                        writer.append((x, y), line)
                    writer.write_text(page)
                document.save(path)
            evidence = [{"page_start": 1, "page_end": 1, "content": "Other source text."}]
            result = find_parameter_assignments(path, question, evidence)
            self.assertEqual(result["page_start"], 1)
            self.assertIn("α = 0.25", result["content"])
            self.assertIn("λ = 0.9", result["content"])
            self.assertIn("Both values control the fit", result["content"])
            self.assertIsNone(find_parameter_assignments(path, "What is alpha and lambda?", evidence))
            self.assertIsNone(find_parameter_assignments(path, question, [{"page_start": 2, "page_end": 3}]))

            reply = SimpleNamespace(message=SimpleNamespace(content="Hai giá trị [Trang 1]."),
                                    total_duration=0, prompt_eval_count=100, eval_count=12)
            with patch("src.llm.ollama_client") as client:
                client.return_value.chat.return_value = reply
                result = answer_question(question, evidence, formula_pdf_path=path)
            message = client.return_value.chat.call_args.kwargs["messages"][-1]
            self.assertIn("α = 0.25", message["content"])
            self.assertIn("lý do nếu câu hỏi yêu cầu", message["content"])
            self.assertEqual(len(message["images"]), 1)
            self.assertEqual(result["formula_evidence"]["page"], 1)
            self.assertEqual(result["citations"], [1])

    def test_reads_a_raised_glyph_and_keeps_the_surrounding_explanation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "equation.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 80), "Using Aw = b, substitute into the linear system and obtain")
                page.insert_text((230, 105), "AA", fontsize=12)
                page.insert_text((246, 101), "T", fontsize=8)
                page.insert_text((252, 105), "z = b", fontsize=12)
                page.insert_text((72, 125), "The product is the Gram matrix of the rows.")
                document.save(path)
            matches = [{"page_start": 1, "page_end": 1}]
            result = find_derived_equation(path, "Given Aw=b, derive the equation.", matches)
            self.assertEqual(result["page_start"], 1)
            self.assertIn("AA^{T}", result["content"])
            self.assertIn("Gram matrix", result["content"])
            self.assertIsNone(find_derived_equation(path, "Given Aw=b+c, derive the equation.", matches))
            self.assertIsNone(find_derived_equation(path, "Given Aw=b and Cr=d, derive the equation.", matches))
            self.assertIsNone(find_derived_equation(path, "What is the equation?", matches))

    def test_existence_bound_keeps_constructive_count_separate_from_minimum(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "existence.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 65), "As described in Theorem 2, we show existence.")
                page = document.new_page()
                page.insert_text((72, 65), "Theorem 2. There exists a classifier with 4n+1 parameters.", fontname="hebo")
                page.insert_text((72, 115), "Theorem 3. There exists an optimal encoder with 5 parameters.", fontname="hebo")
                document.save(path)

            request = "According to Theorem 2, how many parameters does the classifier need?"
            supported = find_existence_bound(path, request)
            self.assertEqual(supported["page"], 2)
            self.assertIn("$4n+1$ tham số", supported["answer"])
            minimum = find_existence_bound(path, request.replace("how many", "the minimum number of"))
            self.assertIn("chưa xác lập số tối thiểu", minimum["answer"])
            self.assertIsNone(find_existence_bound(path, request.replace("Theorem 2", "Theorem 3")))
            self.assertIsNone(find_existence_bound(path, request + " And how is it proved?"))
            self.assertIsNone(find_existence_bound(path, request.replace("parameters", "weights")))


if __name__ == "__main__":
    unittest.main()
