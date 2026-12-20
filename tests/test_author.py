# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import Service,Store,DEMO,demo_meta

class AuthorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True)
    def tearDown(self):self.tmp.cleanup()
    def test_demo_author_ignores_thematic_filter_and_excludes_origin(self):
        self.assertEqual(self.s.get({'search':['Tramwaje']})['pages'][0]['pageid'],100)
        q={'search':['Tramwaje'],'filtersets':['[{"category":"Tramwaje"}]'],'author':['Autor demo 1'],'author_exclude':['100']}
        r=self.s.get(q);self.assertEqual({p['pageid'] for p in r['pages']},{101,103});self.assertTrue(r['author_complete'])
        self.assertEqual(self.s.get({'search':['Tramwaje']})['pages'][0]['pageid'],100);self.assertEqual(self.store.skip_counts(),{})
        self.assertEqual(self.s.details({'pageid':['101'],'rev':['201'],'stable':['101']})['authors'],['Autor demo 1','Autor demo 2'])
    def test_live_exact_ranges_and_continuation(self):
        self.s.demo=False;self.s.pages=DEMO[:3];self.s.cache_at=123
        self.s.load=lambda *a:self.s.pages
        responses=[{'query':{'usercontribs':[{'pageid':100,'revid':100},{'pageid':101,'revid':150},{'pageid':102,'revid':250}]},'continue':{'uccontinue':'next'}},{'query':{'usercontribs':[{'pageid':100,'revid':199},{'pageid':101,'revid':199}]}}]
        def details(q):return {'authors':['A'] if q['pageid']==['100'] else ['B'],'complete':True}
        with patch('app.api',side_effect=responses) as api,patch.object(self.s,'details',side_effect=details) as d:
            r=self.s.get({'author':['A']});self.assertEqual([p['pageid'] for p in r['pages']],[100]);self.assertEqual(api.call_count,2);self.assertEqual(d.call_count,2)
            self.assertEqual(api.call_args_list[1].args[0]['uccontinue'],'next');self.s.get({'author':['A']});self.assertEqual(api.call_count,2)
    def test_hidden_or_incomplete_history_not_false_complete(self):
        self.s.demo=False;self.s.pages=DEMO[:1];self.s.load=lambda *a:self.s.pages
        with patch('app.api',return_value={'query':{'usercontribs':[{'pageid':100,'revid':199}]}}),patch.object(self.s,'details',return_value={'authors':[],'complete':False}):
            r=self.s.get({'author':['A']});self.assertFalse(r['author_complete']);self.assertEqual(r['pages'],[])
    def test_invalid_author(self):
        with self.assertRaises(ValueError):self.s.get({'author':['A|B']})
