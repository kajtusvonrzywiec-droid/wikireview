# SPDX-License-Identifier: AGPL-3.0-or-later
import json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
from app import Service,Store,DEMO,pending
from signals_wr import recent_history,tag_catalog,tag_filter
from server import validate_presets,FIELDS

class Release0310(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'test.sqlite3');self.s=Service(self.store,True);self.s.get({});self.p=DEMO[1]
    def tearDown(self):self.tmp.cleanup()
    def payload(self,p,action,**kw):return {**{k:p[k] for k in ('pageid','rev','stable')},'actor':'Redaktor A','action':action,**kw}
    def q(self,p):return {k:[str(p[k])] for k in ('pageid','rev','stable')}
    def current(self):return next(p for p in self.s.get({})['pages'] if p['pageid']==self.p['pageid'])
    def test_partial_persisted_remaining_and_report(self):
        p=self.current();rid=self.s.post(self.payload(p,'report',reason='technical'))['id'];c=self.s.revisions(self.q(p))['revisions'];v=self.s.view({**self.q(p),'step':['1']});r=self.s.post(self.payload(p,'accept_partial',target_rev=c[1]['new']));self.assertEqual(r['stable'],c[1]['new']);self.assertEqual(self.store.reports()[0]['status'],'open')
        self.s=Service(self.store,True);new=self.current();self.assertEqual(new['stable'],c[1]['new']);self.assertEqual(new['edit_count'],1);self.assertEqual(new['reports'][0]['id'],rid);self.assertFalse(new['previous_reports']);self.assertEqual(self.s.revisions(self.q(new))['revisions'],c[2:]);
        def text(view,side):return '\n'.join(''.join(x['text'] for x in row[side]) for row in view['rows'] if row[side+'_line'] is not None)
        self.assertEqual(text(self.s.view(self.q(new)),'old'),text(v,'new'));self.s.post(self.payload(new,'accept'));self.assertEqual(self.store.reports()[0]['status'],'resolved');self.assertNotIn(p['pageid'],[x['pageid'] for x in self.s.get({})['pages']]);self.s.post({'action':'reset_demo_decisions','actor':'Redaktor A'});self.assertEqual(self.current()['stable'],p['stable']);self.assertEqual(self.store.reports()[0]['status'],'open')
    def test_partial_reject_last_wrong_or_stale(self):
        p=self.current();chain=self.s.revisions(self.q(p))['revisions'];
        for rid in (p['rev'],p['stable'],999,True):
            with self.assertRaises(ValueError):self.s.post(self.payload(p,'accept_partial',target_rev=rid))
        self.s.post(self.payload(p,'accept_partial',target_rev=chain[0]['new']))
        with self.assertRaises(ValueError):self.s.post(self.payload(p,'accept_partial',target_rev=chain[1]['new']))
        self.s.demo=False
        with self.assertRaises(ValueError):self.s.post(self.payload(p,'accept_partial',target_rev=chain[1]['new']))
    def test_awards_demo_filter_and_counts(self):
        r=self.s.get({'quality':['awarded']});self.assertEqual({p['quality'] for p in r['pages']},{'da','anm'});self.assertEqual(r['stats']['awards'],{'da':1,'anm':1});self.assertEqual(len(self.s.get({'quality':['none']})['pages']),5)
    def test_awards_hidden_and_case_sensitive(self):
        def fetch(q):return {'query':{'pages':[{'pageid':1,'title':'T','lastrevid':3,'flagged':{'stable_revid':2,'pending_since':'2026-01-01T00:00:00Z'},'categories':[{'title':'Kategoria:Artykuły na Medal','hidden':True},{'title':'Kategoria:Zwykła'},{'title':'Kategoria:Ukryta','hidden':True}]},{'pageid':2,'title':'U','lastrevid':5,'flagged':{'stable_revid':4,'pending_since':'2026-01-01T00:00:00Z'},'categories':[{'title':'Kategoria:Artykuły na medal'}]}]}}
        a,b=pending(fetch=fetch);self.assertEqual(a['quality'],'anm');self.assertEqual(a['categories'],['Kategoria:Zwykła']);self.assertEqual(b['quality'],'')
    def test_tags_or_and_history(self):
        a=self.s.get({'tags':[json.dumps(['newcomer task'])]})['pages'];b=self.s.get({'tags':[json.dumps(['visualeditor'])]})['pages'];c=self.s.get({'tags':[json.dumps(['newcomer task','visualeditor'])]})['pages'];self.assertEqual({p['pageid'] for p in c},{p['pageid'] for p in a+b});self.assertEqual([p['pageid'] for p in self.s.get({'history':['vandalism']})['pages']],[100]);self.assertEqual(self.s.get({'history':['vandalism'],'quality':['anm']})['pages'],[])
    def test_unknown_signals_not_false_zero(self):
        self.s.demo=False;p={**DEMO[0],'quality':''};self.s.load=lambda *args:[p];self.s.signals_for=lambda *args,**kw:None
        r=self.s.get({'tags':['["visualeditor"]'],'countsets':[json.dumps([{'tags':'["visualeditor"]'}])]});self.assertTrue(r['signals_partial']);self.assertEqual(r['pages'],[]);self.assertEqual(r['queue_counts'],[None]);self.assertEqual(self.s.get({})['pages'][0]['pageid'],p['pageid'])
    def test_history_dedup_and_not_vandal_by_default(self):
        stamp=datetime(2026,12,8,tzinfo=timezone.utc);revisions=[{'revid':1,'timestamp':'2026-12-07T00:00:00Z','tags':['mw-undo'],'comment':'wandalizm'},{'revid':2,'timestamp':'2026-12-06T00:00:00Z','tags':['mw-rollback'],'comment':'inna przyczyna'},{'revid':3,'timestamp':'2026-12-06T00:00:00Z','tags':['mw-reverted'],'comment':'wandalizm'},{'revid':4,'timestamp':'2026-12-05T00:00:00Z','tags':['mw-manual-revert'],'comment':'wandalizm','commenthidden':True}];
        x=recent_history({'pageid':7},lambda q:{'query':{'pages':[{'pageid':7,'revisions':revisions+revisions}]}},stamp);self.assertEqual(x['counts']['7'],3);self.assertEqual(x['vandalism'],1);self.assertEqual(x['reverted30'],1)
    def test_catalog_and_preset_backward_compatibility(self):
        tags=tag_catalog(lambda q:{'query':{'tags':[{'name':'one','displayname':'<a>Znacznik</a>'},{'name':'hidden','displayname':False}]}});self.assertEqual(tags,{'one':'Znacznik'});self.assertEqual(tag_filter('["one","two"]'),{'one','two'})
        old={k:('0' if k in ('depth','min_age','min_skips') else '') for k in FIELDS[:-3]};self.assertTrue(validate_presets([{'name':'Stary','settings':old}]));self.assertTrue(validate_presets([{'name':'Nowy','settings':{**old,'tags':'["one"]','quality':'anm','history':'30'}}]));
        with self.assertRaises(ValueError):validate_presets([{'name':'Błąd','settings':{**old,'tags':'{}'}}])
