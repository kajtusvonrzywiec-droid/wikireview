# SPDX-License-Identifier: AGPL-3.0-or-later
import json,tempfile,unittest,threading,urllib.request
from pathlib import Path
from app import Store,Service,DEMO,REASONS,REVERT_REASONS,handler,ThreadingHTTPServer
from statistics_wr import dashboard
from server import FIELDS,validate_presets
import test_server

class Release314Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True);self.s.get({})
    def tearDown(self):self.tmp.cleanup()
    def test_category_order(self):
        self.assertEqual(list(REASONS),['missing_sources','expert_needed','gen_si','inconsistency','technical','language','neutrality','second_opinion','other'])
        self.assertEqual(list(REVERT_REASONS),['vandalism','spam','error','no_sources','unreliable_sources','gen_si','inconsistency','neutrality','experiment','other'])
    def test_new_reports_filters_and_dashboard(self):
        self.store.report(DEMO[0],'technical','Redaktor A')
        for p,k in zip(DEMO[1:3],('gen_si','inconsistency')):
            self.store.report(p,k,'Redaktor A');self.assertEqual([x['pageid'] for x in self.s.get({'reason':[k]})['pages']],[p['pageid']])
        d=dashboard(self.s,{})
        for k in ('gen_si','inconsistency','technical'):
            self.assertEqual(d['problem_counts'][k],1);self.assertEqual(d['problems'][k]['all'],[1,0])
        settings={k:('0' if k in ('depth','min_age','min_skips') else '') for k in FIELDS};settings['reason']='gen_si,inconsistency';items=[{'name':'Nowe','settings':settings}];self.assertEqual(validate_presets(items),items)
        self.assertEqual(len(self.s.get({'filtersets':[json.dumps([settings])]})['pages']),2)
    def test_new_reverts_and_summary(self):
        for p,k,expected in zip(DEMO[:3],('gen_si','inconsistency','no_sources'),('Gen SI.','niekonsekwencja.','brak źródeł.')):
            self.s.post({'action':'revert','actor':'Redaktor A','reason':k,**{x:p[x] for x in ('pageid','rev','stable')}})
            self.assertTrue(self.store.decisions()[(p['pageid'],p['rev'],p['stable'])]['summary'].endswith(expected))
        d=dashboard(self.s,{})
        for k in ('gen_si','inconsistency','no_sources'):self.assertEqual(d['reverts'][k]['all'],1)
    def test_about_local(self):
        with ThreadingHTTPServer(('127.0.0.1',0),handler(self.s)) as http:
            t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
            try:
                for path,expected in [('/about','O WikiReview'),('/about.js','wr.pref.dark'),('/privacy','Prywatność'),('/','id="about-link"'),('/stats','id="other-about"')]:
                    with urllib.request.urlopen(f'http://127.0.0.1:{http.server_port}'+path) as r:self.assertIn(expected,r.read().decode())
            finally:http.shutdown();t.join()
    def test_about_server_and_private_api(self):
        h=test_server.ServerTests();h.setUp()
        try:
            self.assertEqual(h.call('/about')['status'],200);self.assertEqual(h.call('/about.js')['status'],200);self.assertEqual(h.call('/api/pages')['status'],401)
            c,t=h.login('A');self.assertIn('O WikiReview',h.call('/about',cookie=c)['body'].decode())
            for k in ('gen_si','inconsistency'):
                p=DEMO[0];self.assertEqual(h.call('/api/action','POST',c,t,{'action':'report','reason':k,**{x:p[x] for x in ('pageid','rev','stable')}})['status'],200)
        finally:h.tearDown()
