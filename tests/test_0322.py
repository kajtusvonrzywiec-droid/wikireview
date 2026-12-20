# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression coverage for structured visual comparisons and guest navigation."""
import json
import unittest
from pathlib import Path
from rich_views import parse_rich, rich_compare, photo_url
from live_views import compare, COMPARE_VERSION
from test_live import fixture
import test_server

def nodes(value):
    if isinstance(value,dict):
        yield value
        for item in value.values():yield from nodes(item)
    elif isinstance(value,list):
        for item in value:yield from nodes(item)

class RichViewsTests(unittest.TestCase):
    def test_table_and_infobox_change_cell(self):
        a='<div class="mw-parser-output"><table class="infobox"><tr><th>Rok</th><td rowspan="2">2020</td></tr></table><p>Bez zmian</p></div>'
        b=a.replace('2020','2021')
        r=rich_compare(a,b)
        self.assertEqual(len(r),2)
        self.assertTrue(r[0]['changed']);self.assertFalse(r[1]['changed'])
        for side,year in [('old','2020'),('new','2021')]:
            t=r[0][side];self.assertEqual(t['tag'],'table');self.assertIn('infobox',t['attrs']['kinds'])
            cells=[x for x in nodes(t) if x.get('tag')=='td']
            self.assertEqual(cells[0]['attrs']['rowspan'],2)
            self.assertTrue(any(x.get('changed') and x.get('text')==year for x in nodes(cells[0])))
    def test_link_target_formatting_and_image_change(self):
        a='<p><b>Treść</b> <a href="/wiki/A">Link</a></p><figure><img src="//upload.wikimedia.org/wikipedia/commons/thumb/a/a1/A.jpg/200px-A.jpg" alt="A"><figcaption>Podpis</figcaption></figure>'
        b=a.replace('<b>','<i>').replace('</b>','</i>').replace('/wiki/A','/wiki/B').replace('A.jpg','B.jpg')
        r=rich_compare(a,b)
        self.assertTrue(all(x['changed'] for x in r))
        self.assertTrue(any(x.get('tag')=='a' and x.get('changed') for x in nodes(r[0]['new'])))
        self.assertTrue(any(x.get('tag')=='img' and x.get('changed') for x in nodes(r[1]['new'])))
    def test_reject_executable_html_and_arbitrary_urls(self):
        tree=parse_rich('<p onclick="evil()">Tekst<script>evil()</script><iframe src="https://evil.example">ukryte</iframe><img src="https://evil.example/x" onerror="evil()"><img src="https://upload.wikimedia.org.evil.example/wikipedia/x"></p><svg><script>bad</script></svg><table style="position:fixed"><tr><td colspan="3">dane</td></tr></table>')
        s=json.dumps(tree)
        for word in ('onclick','onerror','evil()','ukryte','evil.example','position:fixed','bad','iframe','script','svg'):
            self.assertNotIn(word,s)
        self.assertTrue(all(not x['attrs']['src'] for x in nodes(tree) if x.get('tag')=='img'))
        self.assertEqual(photo_url('https://upload.wikimedia.org@evil.example/wikipedia/a'),'')
        self.assertEqual(photo_url('http://upload.wikimedia.org/wikipedia/a'),'')
        self.assertEqual(photo_url('//upload.wikimedia.org/wikipedia/commons/thumb/a/IMG.jpg'),'https://upload.wikimedia.org/wikipedia/commons/thumb/a/IMG.jpg')
    def test_added_removed_and_reconstruction(self):
        rows=rich_compare('<p>Stałe</p><p>Usunięte</p>','<p>Stałe</p><figure><figcaption>Dodane</figcaption></figure>')
        self.assertFalse(rows[0]['changed'])
        self.assertEqual(rows[1]['old']['tag'],'p')
        self.assertEqual(rows[1]['new']['tag'],'figure')
        self.assertTrue(rows[1]['old']['changed'])
        self.assertTrue(rows[1]['new']['changed'])
    def test_exact_wikicode_including_original_dash(self):
        p={'pageid':1,'stable':2,'rev':3}
        source={2:'{{Szablon|x=1}}\n{|\n| treść — oryginał\n|}',3:'{{Szablon|x=2}}\n{|\n| treść — oryginał\n|}'}
        def fetch(q):return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':i,'sha1':'public','slots':{'main':{'content':source[i]}}} for i in (2,3)]}]}}
        result=compare(p,fetch,'code')
        self.assertNotIn('visual_blocks',result)
        for side,rid in [('old',2),('new',3)]:
            actual='\n'.join(''.join(p['text'] for p in r[side]) for r in result['rows'] if r[side+'_line'] is not None)
            self.assertEqual(actual,source[rid])
    def test_visual_fetch_only_two_parses_plus_visibility(self):
        p={'pageid':1,'stable':2,'rev':3};calls=[]
        def fetch(q):calls.append(q);return fixture(p)(q)
        result=compare(p,fetch,'visual')
        self.assertEqual(len(calls),3);self.assertEqual(COMPARE_VERSION,2)
        self.assertIn('visual_blocks',result);self.assertNotIn('rows',result)
    def test_limits_fail_closed(self):
        with self.assertRaises(ValueError):parse_rich('<div>'*70+'a'+'</div>'*70)

class GuestMenuTests(unittest.TestCase):
    def test_about_menu_for_guest_and_member(self):
        t=test_server.ServerTests();t.setUp()
        try:
            guest=t.call('/about')['body'].decode()
            nav=guest.split('<nav class="top-nav">')[1].split('</nav>')[0]
            self.assertIn('href="/login"',nav)
            self.assertIn('href="/about"',nav)
            for path in ('/new','/stats','/help','/my-help','/later','/my-reports'):
                self.assertNotIn('href="'+path+'"',nav)
            self.assertEqual(t.call('/api/pages')['status'],401)
            c,_=t.login('A');member=t.call('/about',cookie=c)
            self.assertIn(b'href="/my-reports"',member['body'])
            self.assertNotIn(b'href="/login"',member['body'])
            self.assertIn("img-src 'self' https://upload.wikimedia.org",member['headers']['Content-Security-Policy'])
        finally:t.tearDown()
    def test_interface_uses_half_dash(self):
        root=Path(__file__).resolve().parents[1]
        for p in list((root/'static').glob('*.js'))+list((root/'templates').glob('*.html')):
            self.assertNotIn('—',p.read_text(encoding='utf-8'),str(p))
