# SPDX-License-Identifier: AGPL-3.0-or-later
import json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from app import Store,Service
from server_store import CentralStore
from statistics_wr import aggregate,local_day,daily_activity
import triage_wr as t

class Triage(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db';self.store=Store(self.path);self.s=Service(self.store,True);self.p=self.s.get({'queue':['new']})['pages'][0];self.r=self.s.get({'queue':['redirect']})['pages'][0]
    def tearDown(self):self.tmp.cleanup()
    def post(self,action,p=None,actor='Redaktor A',**kw):
        p=p or self.p
        return self.s.post({'action':action,'actor':actor,'pageid':p['pageid'],'rev':p['rev'],'stable':p['stable'],**kw})
    def stats(self):return aggregate(self.store,True)['triage']
    def test_multiple_draft_reasons(self):
        self.post('draft',reason='refs',reasons=['refs','style','refs','custom'],summary='Test',target='Wikipedysta:A/T',advice='* Źródła',message='* Źródła');a=self.stats()
        self.assertEqual(a['actions']['draft']['all'],1)
        self.assertEqual([a['draft_reasons'][r]['all'] for r in ('refs','style','custom')],[1,1,1]);self.assertEqual(sum(v['all'] for v in a['draft_reasons'].values()),3)
        self.store=Store(self.path);self.assertEqual(self.stats(),a)
    def test_ek_preserved_after_review(self):
        self.post('ek',reason='ek',summary='reklama',ek_reason='reklama');self.post('accept');a=self.stats();self.assertEqual(a['actions']['ek']['all'],1);self.assertEqual(a['outcomes']['ek']['untagged']['all'],1);self.assertEqual(a['ek_reasons']['reklama']['all'],1)
    def test_external_dnu_deletion_not_direct(self):
        self.post('dnu',reason='dnu',summary='Test',request_type='bio',projects=['Historia']);self.post('resolve_triage',actor='Administrator demo',procedure='dnu',outcome='deleted');a=self.stats()
        self.assertEqual(a['outcomes']['dnu']['deleted']['all'],1);self.assertEqual(a['actions']['delete']['all'],0);self.assertEqual(self.s.get({'queue':['new']})['total'],2)
        self.store=Store(self.path);self.assertEqual(self.stats()['actions']['delete']['all'],0)
    def test_dnu_review_not_resolution(self):
        self.post('dnu',reason='dnu',summary='Test');self.post('accept');self.assertEqual(self.stats()['outcomes']['dnu']['pending']['all'],1)
        self.post('resolve_triage',actor='Administrator demo',procedure='dnu',outcome='left');self.assertEqual(self.stats()['outcomes']['dnu']['left']['all'],1)
    def test_direct_deletion_and_outcome_separate(self):
        self.post('ek',reason='ek',summary='test',ek_reason='test');self.post('delete',actor='Administrator demo',reason='delete',summary='Test');a=self.stats();self.assertEqual(a['actions']['delete']['all'],1);self.assertEqual(a['actions']['ek']['all'],1);self.assertEqual(a['outcomes']['ek']['deleted']['all'],1)
    def test_permissions_and_duplicate(self):
        self.post('ek',reason='ek',summary='Test');
        with self.assertRaises(ValueError):self.post('resolve_triage',procedure='ek',outcome='untagged')
        self.post('resolve_triage',actor='Administrator demo',procedure='ek',outcome='untagged');
        with self.assertRaises(ValueError):self.post('ek',reason='ek',summary='Test')
        self.assertEqual(self.stats()['actions']['ek']['all'],1)
        self.post('reset_demo_decisions');self.assertEqual(self.stats()['actions']['ek']['all'],0)
    def test_validation(self):
        for kw in [{'ek_reason':'bad'},{'copyvio':'javascript:alert(1)'},{'copyvio':'not an url'}]:
            with self.assertRaises(ValueError):self.post('ek',reason='ek',summary='Test',**kw)
        with self.assertRaises(ValueError):self.post('dnu',reason='dnu',summary='Test',projects=['not-a-project'])
        with self.assertRaises(ValueError):self.post('draft',reason='refs',reasons=['style'],summary='Test',target='Wikipedysta:A/T',advice='* Test',message='* Test')
        self.assertEqual(sum(v['all'] for v in self.stats()['actions'].values()),0)
    def test_legacy_migration(self):
        with self.store.db() as c:c.execute("INSERT INTO demo_decisions(pageid,rev,stable,decision,reason,summary,created) VALUES(300,400,0,'draft','refs','old',NULL)")
        self.store=Store(self.path);a=self.stats();self.assertEqual(a['actions']['draft']['all'],1);self.assertEqual(a['draft_reasons']['refs']['all'],1);self.assertEqual(a['actions']['draft']['today'],0)
    def test_form_demo_no_network(self):
        from unittest.mock import patch
        with patch('app.api',side_effect=AssertionError('network')):
            x=self.s.deletion_form({k:[str(self.p[k])] for k in ('pageid','rev','stable')});self.assertEqual(len(x['presets']),20);self.assertTrue(x['demo']);self.assertTrue(x['previous'])
    def test_readonly_and_archive_separation(self):
        self.post('ek',reason='ek',summary='Test');self.assertEqual(aggregate(self.store,False)['triage']['actions']['ek']['all'],0)
        self.assertEqual(daily_activity(self.store,local_day())['triage']['actions']['ek']['today'],0)
        self.s.demo=False
        with self.assertRaises(ValueError):self.post('resolve_triage',actor='Administrator demo',procedure='ek',outcome='deleted')
    def test_previous_discussions_and_bio(self):
        self.assertEqual(t.suggestion({'categories':['Kategoria:Urodzeni w 1900']}),'bio');self.assertEqual(t.discussion_title('X','bio','2026-01-02T00:00:00+00:00'),'Wikipedia:Poczekalnia/biografie/2026:01:02:X')
        title='Wikipedia:Poczekalnia/artykuły/2026:01:02:X';x=t.previous('X',lambda q:{'query':{'backlinks':[{'title':title},{'title':title+'Y'},{'title':'Wikipedia:Inne:X'}]}});self.assertEqual(x['previous'],[title])
    def test_marker_exact_and_hidden(self):
        d='Wikipedia:Poczekalnia/artykuły/2026:01:02:X';self.assertEqual(t.dnu_marker('{{DNU|zostawiono|podstrona=2026:01:02:X}}',d),'left');self.assertEqual(t.dnu_marker('{{DNU|zostawiono|podstrona=2026:01:01:X}}',d),'unknown');self.assertEqual(t.dnu_marker('<!--{{DNU|usunięto|podstrona=2026:01:02:X}}-->',d),'unknown')
    def test_public_ek_and_missing_not_deleted(self):
        row={'pageid':12,'rev':1,'action':'ek','title':'X','created':'2026-01-01T00:00:00+00:00','metadata':'{}'}
        def fetch(q):
            if 'list' in q:return {'query':{'logevents':[{'pageid':99,'action':'delete','timestamp':'2026-01-02T00:00:00Z'}]}}
            return {'query':{'pages':[{'pageid':12,'ns':0,'title':'X','templates':[{'title':'Szablon:Ek'}]}]}}
        self.assertEqual(t.public_outcomes([row],fetch)[0][1],'pending')
        def missing(q):return fetch(q) if 'list' in q else {'query':{'pages':[{'pageid':12,'missing':True}]}}
        self.assertEqual(t.public_outcomes([row],missing)[0][1],'unknown')
        def deletion(q):return {'query':{'logevents':[{'pageid':12,'action':'delete','timestamp':'2026-01-02T00:00:00Z'}]}} if 'list' in q else missing(q)
        self.assertEqual(t.public_outcomes([row],deletion)[0][1],'deleted')
    def test_public_sync_only_real_pending(self):
        c=CentralStore(str(Path(self.tmp.name)/'central'));d='Wikipedia:Poczekalnia/artykuły/2026:01:02:X'
        with c.db() as db:db.execute('INSERT INTO triage_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',(12,1,'dnu',0,'2026-01-02T00:00:00+00:00','new','X','[]',json.dumps({'discussion':d}),'pending',None))
        def fetch(q):
            if 'pageids' in q:return {'query':{'pages':[{'pageid':12,'ns':0,'title':'X'}]}}
            return {'query':{'pages':[{'title':'Dyskusja:X','revisions':[{'slots':{'main':{'content':'{{DNU|zostawiono|podstrona=2026:01:02:X}}'}}}]}]}}
        self.assertEqual(t.sync_outcomes(c,fetch),1);self.assertEqual(t.sync_outcomes(c,lambda q: self.fail('unexpected fetch')),0)
        self.assertEqual(aggregate(c,False)['triage']['outcomes']['dnu']['left']['all'],1)
