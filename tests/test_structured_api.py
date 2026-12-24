import os
import unittest
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
    from src.structured.api import app
except ImportError:
    app = None


@unittest.skipUnless(app, "Install requirements-structured.txt")
class Contract(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_invalid(self):
        for data in ({"query":" "},{"query":"a","mode":"oops"},{"query":"a","limit":1000},
                     {"query":"x","filters":{"year_from":2025,"year_to":2000}},
                     {"query":"x","filters":{"content_types":["bogus"]}}):
            self.assertEqual(self.client.post("/api/search", json=data).status_code, 422)
        self.assertEqual(self.client.get("/api/graph/neighbors?node_id=x&depth=3").status_code,422)
        self.assertEqual(self.client.get("/api/sections/bad").status_code,422)

    def test_unavailable(self):
        with patch("src.structured.api.db.connect", side_effect=OSError("private")):
            r = self.client.get("/api/papers/abc")
            self.assertEqual(r.status_code,503)
            self.assertNotIn("private",r.text)

    def test_chat_modes(self):
        for mode, name in (("legacy","legacy_chat"),("structured","chat")):
            with patch.dict(os.environ, RETRIEVAL_MODE=mode), patch(
                    "src.structured.retrieval."+name,return_value={"answer":"ok"}) as handler:
                self.assertEqual(self.client.post("/api/chat",json={"question":"test"}).json()["answer"],"ok")
                handler.assert_called_once()

    def test_empty(self):
        with patch("src.structured.api.search.search",return_value={"results":[]}):
            r = self.client.post("/api/search",json={"query":"unseen"})
            self.assertEqual((r.status_code,r.json()["results"]),(200,[]))
