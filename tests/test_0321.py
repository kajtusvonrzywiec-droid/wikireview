# SPDX-License-Identifier: AGPL-3.0-or-later
"""License separation and ordered preset delivery regressions (offline)."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler

from app import Store, Service, handler, ThreadingHTTPServer
import draft_wr
import triage_wr
import test_server

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "third_party"


class LicenseAndPresetsTests(unittest.TestCase):
    def test_attribution_and_license(self):
        for name, oldid in (
            ("move_to_sandbox_labels.json", "79985880"),
            ("ajax_quick_delete_ek_reasons.json", "80882541"),
        ):
            with self.subTest(name=name):
                doc = json.loads((DATA / name).read_text(encoding="utf-8"))
                self.assertEqual(doc["license"], "CC-BY-SA-4.0")
                self.assertEqual(doc["license_url"], "https://creativecommons.org/licenses/by-sa/4.0/")
                self.assertIn("oldid=" + oldid, doc["source"])
                for key in ("authors", "history", "changes"):
                    self.assertTrue(doc[key])
                self.assertIn(name, (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"))
        self.assertIn("AGPL-3.0-or-later", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "LICENSE").is_file())
        for folder in (ROOT, ROOT / "static", ROOT / "templates", ROOT / "tests", ROOT / "tools"):
            for p in folder.iterdir():
                if p.suffix in (".py", ".js", ".css", ".html"):
                    self.assertIn("SPDX-License-Identifier: AGPL-3.0-or-later", p.read_text(encoding="utf-8")[:180], str(p))

    def test_presets_are_the_data_files(self):
        ds = json.loads((DATA / "move_to_sandbox_labels.json").read_text(encoding="utf-8"))["entries"]
        ek = json.loads((DATA / "ajax_quick_delete_ek_reasons.json").read_text(encoding="utf-8"))["entries"]
        self.assertEqual(draft_wr.QUICK_LABELS, ds)
        self.assertEqual([x[0] for x in ds], ["refs", "format", "categories", "links", "ency", "translation", "expand", "style", "npov", "ai"])
        self.assertEqual(len(draft_wr.REASONS), 11)
        self.assertEqual(list(draft_wr.REASONS.items())[:-1], [tuple(x) for x in ds])
        self.assertEqual(triage_wr.EK_REASONS, ek)
        self.assertEqual(len(ek), 20)
        self.assertEqual(len(set(ek)), 20)

    def test_local_api_presets(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Service(Store(Path(tmp) / "demo.sqlite3"), True)
            page = s.get({"queue": ["new"]})["pages"][0]
            with ThreadingHTTPServer(("127.0.0.1", 0), handler(s)) as http:
                t = threading.Thread(target=http.serve_forever, daemon=True)
                t.start()
                try:
                    opener = build_opener(ProxyHandler({}))
                    def get(path):
                        with opener.open(f"http://127.0.0.1:{http.server_port}{path}", timeout=5) as res:
                            return json.load(res)
                    self.assertEqual(get("/api/config")["draft_quick_labels"], draft_wr.QUICK_LABELS)
                    args = urlencode({k: page[k] for k in ("pageid", "rev", "stable")})
                    self.assertEqual(get("/api/deletion-form?" + args)["presets"], triage_wr.EK_REASONS)
                finally:
                    http.shutdown()
                    t.join()

    def test_wsgi_config(self):
        server = test_server.ServerTests()
        server.setUp()
        try:
            self.assertEqual(server.call("/api/config")["status"], 401)
            cookie, _ = server.login("A")
            resp = server.call("/api/config", cookie=cookie)
            self.assertEqual(resp["status"], 200)
            self.assertEqual(resp["body"]["draft_quick_labels"], draft_wr.QUICK_LABELS)
        finally:
            server.tearDown()
