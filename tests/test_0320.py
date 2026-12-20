# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

from app import Store, Service, handler, ThreadingHTTPServer
import test_server


class AboutAuthorTests(unittest.TestCase):
    def assert_author(self, html):
        self.assertIn('<h2>Od autora</h2>', html)
        self.assertIn('Liczba artykułów oczekujących na przejrzenie', html)
        self.assertIn('Celem projektu nie jest tworzenie nowych procedur', html)
        self.assertIn('Kajtus von Rzywiec', html)
        self.assertLess(html.index('<h2>Od autora</h2>'), html.index('<h2>Opiekun projektu</h2>'))
        for heading in ('O projekcie', 'Opiekun projektu', 'Skróty klawiszowe',
                        'Wykorzystane rozwiązania Wikipedii', 'Zgłaszanie do usunięcia',
                        'Współpraca', 'Prywatność'):
            self.assertIn(f'<h2>{heading}</h2>', html)
        self.assertIn('PL · 0.3.21', html)

    def test_local_about(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Service(Store(Path(tmp) / 'demo.sqlite3'), True)
            with ThreadingHTTPServer(('127.0.0.1', 0), handler(service)) as http:
                t = threading.Thread(target=http.serve_forever, daemon=True)
                t.start()
                try:
                    opener = build_opener(ProxyHandler({}))
                    with opener.open(f'http://127.0.0.1:{http.server_port}/about', timeout=5) as r:
                        self.assert_author(r.read().decode())
                finally:
                    http.shutdown()
                    t.join()

    def test_server_about(self):
        server = test_server.ServerTests()
        server.setUp()
        try:
            r = server.call('/about')
            self.assertEqual(r['status'], 200)
            self.assert_author(r['body'].decode())
            cookie, _ = server.login('A')
            self.assert_author(server.call('/about', cookie=cookie)['body'].decode())
        finally:
            server.tearDown()
