# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import Service, Store, DEMO
from live_views import revision_chain

class Release039(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.service=Service(Store(Path(self.tmp.name)/'test.sqlite3'),True);self.service.load(50)
        self.p=DEMO[1];self.q={k:[str(self.p[k])] for k in ('pageid','rev','stable')}
    def tearDown(self):self.tmp.cleanup()
    def test_demo_chain_and_consistency(self):
        chain=self.service.revisions(self.q)['revisions'];self.assertEqual(len(chain),3)
        self.assertEqual(chain[0]['old'],self.p['stable']);self.assertEqual(chain[-1]['new'],self.p['rev'])
        views=[self.service.view({**self.q,'step':[str(i)]}) for i in range(len(chain))]
        def text(view,side):return '\n'.join(''.join(x['text'] for x in r[side]) for r in view['rows'] if r[side+'_line'] is not None)
        whole=self.service.view(self.q);self.assertEqual(text(views[0],'old'),text(whole,'old'));self.assertEqual(text(views[-1],'new'),text(whole,'new'))
        for x,y in zip(views,views[1:]):self.assertEqual(text(x,'new'),text(y,'old'))
        self.assertEqual(sum(r['delta'] for r in chain),len(text(whole,'new').encode())-len(text(whole,'old').encode()))
    def test_bounds_and_unknown_article(self):
        for i in ('-1','3','x'):
            with self.assertRaises(ValueError):self.service.view({**self.q,'step':[i]})
        with self.assertRaises(ValueError):self.service.revisions({**self.q,'rev':['999']})
    def test_readonly_local(self):
        with self.assertRaises(ValueError):self.service.post({'actor':'Wikipedysta (bez uprawnień)','action':'report','reason':'technical',**{k:self.p[k] for k in ('pageid','rev','stable')}})
    def test_chain_pagination_hidden_metadata(self):
        p={'pageid':7,'stable':1,'rev':3}
        def fetch(q):
            if 'rvcontinue' not in q:return {'query':{'pages':[{'pageid':7,'revisions':[{'revid':3,'parentid':2,'size':15,'user':'A','comment':'hidden','commenthidden':True}]}]},'continue':{'rvcontinue':'x','continue':'||'}}
            return {'query':{'pages':[{'pageid':7,'revisions':[{'revid':2,'parentid':1,'size':12,'user':'B','userhidden':True},{'revid':1,'size':10}]}]}}
        chain=revision_chain(p,fetch);self.assertEqual([(x['old'],x['new']) for x in chain],[(1,2),(2,3)]);self.assertIsNone(chain[0]['author']);self.assertIsNone(chain[1]['comment']);self.assertEqual(chain[1]['delta'],3)
    def test_incomplete_or_discontinuous_chain_rejected(self):
        p={'pageid':7,'stable':1,'rev':3}
        for revisions in ([{'revid':3,'parentid':2},{'revid':1}], [{'revid':3,'parentid':1}], [{'revid':3,'parentid':1},{'revid':1},{'revid':1}]):
            with self.assertRaises(ValueError):revision_chain(p,lambda q:{'query':{'pages':[{'pageid':7,'revisions':revisions}]}})
    def test_live_step_only_verified_pair(self):
        self.service.demo=False;self.service.pages=[{'pageid':7,'stable':1,'rev':3}];q={'pageid':['7'],'stable':['1'],'rev':['3'],'step':['1']}
        revisions=[{'revid':3,'parentid':2,'sha1':'public'},{'revid':2,'parentid':1,'sha1':'public'},{'revid':1,'sha1':'public'}]
        with patch('app.api',return_value={'query':{'pages':[{'pageid':7,'revisions':revisions}]}}) as api,patch('app.live_compare',return_value={'rows':[],'visual_rows':[]}) as compare:
            self.service.view(q);self.service.view(q);self.assertEqual(compare.call_count,1);self.assertEqual(api.call_count,3);self.assertEqual(compare.call_args.args[0]['stable'],2);self.assertEqual(compare.call_args.args[0]['rev'],3)
