import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.structured import graph_extract as ge

ROW = dict(i=0, n="Example Model", t="Model", p="USES")
LINE = "We use Example Model (EM) in our experiments."


class CompactTests(unittest.TestCase):
    def test_explicit_alias(self):
        raw = ge.expand_fields(json.dumps({"claims": [ROW]}), [LINE])
        item = ge.Extraction.model_validate_json(raw).claims[0]
        self.assertEqual((item.name, item.aliases), ("Example Model", ["EM"]))

    def test_unique_relocation_is_mention_only(self):
        raw = ge.expand_fields(json.dumps({"claims":[ROW]}), ["Another sentence.", LINE])
        item = ge.Extraction.model_validate_json(raw).claims[0]
        self.assertEqual((item.sentence_index, item.predicate), (1, "MENTIONS"))
        for lines in [["Other.", LINE, LINE], ["Other.", "Example Model-X is used."]]:
            with self.assertRaises(ValueError):
                ge.expand_fields(json.dumps({"claims":[ROW]}), lines)

    def test_invalid_pair_does_not_assert_or_discard_siblings(self):
        rows = [dict(ROW, n="Missing"), dict(ROW, p="EVALUATED_ON"), ROW]
        raw = ge.expand_fields(json.dumps({"claims": rows}), [LINE])
        items = ge.Extraction.model_validate_json(raw).claims
        self.assertEqual([x.predicate for x in items], ["MENTIONS", "USES"])

    @patch.dict("os.environ", KG_FAST="1")
    @patch("src.llm.ollama_client")
    def test_unsupported_response_stays_partial_and_uncached(self, client):
        paper = dict(paper_id="p", active_revision="rev")
        ch = dict(paper_id="p", revision="rev", chunk_id="c", section_id="s",
                  content=LINE, section_type="EXPERIMENT")
        chat = client.return_value.chat
        chat.return_value.message.content = json.dumps({"claims": [dict(ROW, n="Missing")]})
        with TemporaryDirectory() as tmp, patch.object(ge, "DATA_ROOT", Path(tmp)), \
                patch.object(ge, "batches", return_value=[(ch, [LINE])]):
            with self.assertRaisesRegex(ValueError, "Unvalidated extraction batches"):
                list(ge.extract_llm(paper, [ch]))
            self.assertEqual(chat.call_count, 2)
            self.assertFalse(list(Path(tmp).rglob("*.json")))

    def test_emphasis_is_mention_only_with_original_quote(self):
        from src.structured.graph import semantic_ok
        paper = dict(paper_id="p", active_revision="rev")
        line = "We use _Example_ _Model_ and **NPE** for evaluation."
        ch = dict(paper_id="p", revision="rev", chunk_id="c", section_id="s",
                  content=line, section_type="EXPERIMENT")
        rows = [ROW, dict(ROW, n="NPE")]
        raw = ge.expand_fields(json.dumps({"claims": rows}), [line])
        parsed = ge.expand(raw, ch, [line])
        edges = ge.validate(paper, [ch], parsed.model_dump_json())
        self.assertEqual(len(edges), 2)
        for edge in edges:
            self.assertEqual(edge["predicate"], "MENTIONS")
            self.assertEqual(edge["props"]["evidence_text"], line)
            self.assertTrue(semantic_ok("MENTIONS", None, edge["target"], edge["props"], ch))
        legacy = dict(edges[0]["target"], label="_Example_ _Model_", aliases=[])
        self.assertTrue(semantic_ok("MENTIONS", None, legacy, edges[0]["props"], ch))
        with self.assertRaises(ValueError):
            ge.expand_fields(json.dumps({"claims": [ROW]}), ["not_Example_ _Model_extra"])

    def test_compound_emphasis_keeps_original_evidence(self):
        line = "We introduce _a two-phase solver_ here."
        raw = ge.expand_fields(json.dumps({"claims":[dict(ROW,n="two-phase solver")]}), [line, line])
        item = ge.Extraction.model_validate_json(raw).claims[0]
        self.assertEqual(item.predicate, "MENTIONS")
        self.assertEqual(ge.plain_terms("my_foo bar_id"), "my_foo bar_id")
        self.assertEqual(ge.plain_terms("_model_ _selection step_"), "model selection step")

    def test_pdf_apostrophe_and_line_break(self):
        text = "_Author’s_ _Dis-_ _covery_ uses a pre-trained model."
        self.assertEqual(ge.plain_terms(text), "Author's Discovery uses a pre-trained model.")
        self.assertEqual(ge.plain_terms("Alpha Beta"), "Alpha Beta")

    def test_legacy_markdown_and_dash_require_exact_quote(self):
        from src.structured.graph import semantic_ok
        quote = "We discuss _data_ _effi-_ _ciency_ and A–B."
        props = dict(source_type="llm_extraction", evidence_text=quote)
        for label in ("data _effi-_ ciency", "A-B"):
            node = dict(type="Concept",label=label)
            self.assertTrue(semantic_ok("MENTIONS", None, node, props, dict(content=quote)))
            self.assertFalse(semantic_ok("MENTIONS", None, node, props, dict(content="Unrelated A-B.")))

    def test_emphasized_greek_prefix(self):
        line = "Use an _α_ -level test."
        self.assertEqual(ge.plain_terms(line), "Use an α-level test.")
        self.assertEqual(ge.plain_terms("rate_α_ -level"), "rate_α_ -level")
        raw = ge.expand_fields(json.dumps({"claims":[dict(ROW,n="α-level")]}),[line])
        self.assertEqual(ge.Extraction.model_validate_json(raw).claims[0].predicate,"MENTIONS")

    def test_invalid_output(self):
        for row in (dict(ROW, i=1), dict(ROW, n=None), {}, dict(ROW, source="x")):
            with self.assertRaises(ValueError):
                ge.expand_fields(json.dumps({"claims": [row]}), [LINE])

    @patch.dict("os.environ", KG_FAST="1")
    @patch("src.llm.ollama_client")
    def test_scope_validation_retry_and_cache(self, client):
        paper = dict(paper_id="p", active_revision="rev")
        ch = dict(paper_id="p", revision="rev", chunk_id="c", section_id="s",
                  content=LINE, section_type="EXPERIMENT")
        from types import SimpleNamespace
        def response(row):
            return SimpleNamespace(message=SimpleNamespace(content=json.dumps({"claims":[row]})))
        chat = client.return_value.chat
        chat.side_effect = [response(dict(ROW, n="Other Model")), response(dict(ROW, p="MENTIONS"))]
        with TemporaryDirectory() as tmp, patch.object(ge, "DATA_ROOT", Path(tmp)), \
                patch.object(ge, "batches", return_value=[(ch, [LINE])]):
            edges = list(ge.extract_llm(paper,[ch]))
            self.assertEqual(edges[0]["props"]["chunk_id"], "c")
            self.assertEqual(edges, list(ge.extract_llm(paper,[ch])))
            self.assertEqual(chat.call_count, 2)
            self.assertEqual(edges[0]["predicate"], "MENTIONS")
            self.assertEqual(json.loads(chat.call_args.kwargs["messages"][1]["content"]), {"0": LINE})
