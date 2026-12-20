# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import Service,Store
import new_wr
from statistics_wr import dashboard
from server import SnapshotService,validate_presets,FIELDS
from server_store import CentralStore

class NewQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True)
    def tearDown(self):self.tmp.cleanup()
    def queue(self,k='new',**q):return self.s.get({'queue':[k],**q})
    def action(self,p,action,actor='Redaktor A',**kw):return self.s.post({'action':action,'actor':actor,**{k:p[k] for k in ('pageid','rev','stable')},**kw})
    def query(self,p,**kw):return {**{k:[str(p[k])] for k in ('pageid','rev','stable')},**kw}
    def test_scopes_and_count(self):
        self.assertEqual(len(self.queue('changes')['pages']),7);a=self.queue();r=self.queue('redirect');self.assertEqual(len(a['pages']),3);self.assertEqual(len(r['pages']),5)
        self.assertEqual(a['queue_counts_kind']['redirect'],5);self.assertEqual(len(self.queue('all')['pages']),15)
        self.assertTrue(all(p['stable']==0 for p in a['pages']+r['pages']))
    def test_content_and_redirects(self):
        p=self.queue()['pages'][0];self.assertIn('Historia',self.s.view(self.query(p,mode=['code']))['text']);self.assertIn('Historia',self.s.view(self.query(p,mode=['visual']))['visual'])
        statuses={self.s.view(self.query(r))['redirect']['status'] for r in self.queue('redirect')['pages']};self.assertEqual(statuses,{'exists','missing','double','loop'})
        with self.assertRaises(ValueError):self.s.similarity(self.query(p))
    def test_history_filter_no_fetch(self):
        p=self.queue()['pages'][0];self.assertEqual(self.queue(new_history=['deleted'])['pages'],[]);self.assertEqual(len(self.queue(new_history=['unknown'])['pages']),3)
        x=self.s.new_history(self.query(p));self.assertIn('deleted',x['flags']);self.assertIn('returned',x['flags'])
        with patch('new_wr.history',side_effect=AssertionError('unexpected fetch')):
            self.assertEqual([x['pageid'] for x in self.queue(new_history=['deleted'])['pages']],[p['pageid']]);self.s.new_history(self.query(p))
    def test_report_and_personal_help(self):
        p=self.queue()['pages'][0];rid=self.action(p,'report',reason='gen_si')['id'];self.s.post({'action':'help_invite','actor':'Redaktor A','id':rid,'recipient':'local-b'});q=self.s.get({'my_help':['1'],'actor':['Redaktor B']});self.assertEqual(q['pages'][0]['pageid'],p['pageid']);self.action(p,'accept');self.assertEqual(self.s.get({'my_help':['1'],'actor':['Redaktor B']})['my_help_count'],0)
    def test_draft_delete_and_reset(self):
        p=self.queue()['pages'][0];r=self.queue('redirect')['pages'][0];rid=self.action(p,'report',reason='technical')['id']
        for action,args in [('revert',{'reason':'spam'}),('delete',{'reason':'delete','summary':'Test'}),('draft',{'reason':'wer','summary':''})]:
            with self.assertRaises(ValueError):self.action(p,action,**args)
        with self.assertRaises(ValueError):self.action(r,'draft',reason='wer',summary='Test')
        self.action(p,'draft',reason='refs',summary='Test',target='Wikipedysta:Autor demo 1/Test',advice='* Źródła',message='* Źródła');self.assertEqual(len(self.queue()['pages']),2);self.assertEqual(self.store.reports()[0]['status'],'resolved')
        self.action(r,'delete','Administrator demo',reason='delete',summary='Test');self.assertEqual(len(self.queue('redirect')['pages']),4)
        self.s.store.reset_decisions();self.assertEqual(len(self.queue()['pages']),3);self.assertEqual(self.store.reports()[0]['status'],'open')
    def test_ek_dnu_not_deletion(self):
        p=self.queue()['pages'][0];self.action(p,'report',reason='technical');self.action(p,'ek',reason='ek',summary='Test');self.assertEqual(self.queue()['pages'][0]['demo_triage'],'ek');self.assertEqual(self.store.reports()[0]['status'],'open')
        with self.assertRaises(ValueError):self.action(p,'dnu',reason='dnu',summary='Test')
        self.action(p,'accept');self.assertEqual(len(self.queue()['pages']),2);self.assertEqual(dashboard(self.s,{'queue':['all']})['reviews']['new']['all'],1)
    def test_stats_not_count_triage_as_review(self):
        p=self.queue()['pages'][0];r=self.queue('redirect')['pages'][0];self.action(p,'draft',reason='refs',summary='Test',target='Wikipedysta:Autor demo 1/Test',advice='* Źródła',message='* Źródła');self.action(r,'accept');d=dashboard(self.s,{'queue':['all']});self.assertEqual(d['reviews']['wikireview']['all'],1);self.assertEqual(d['reviews']['redirect']['all'],1);self.assertEqual(d['reviews']['new']['all'],0)
    def test_readonly_and_reader(self):
        p=self.queue()['pages'][0];self.s.demo=False
        with self.assertRaises(ValueError):self.action(p,'draft',reason='wer',summary='Test')
        self.s.demo=True
        with self.assertRaises(ValueError):self.action(p,'accept','Wikipedysta (bez uprawnień)')
    def test_filter_validation(self):
        settings={k:('0' if k in ('depth','min_age','min_skips') else '') for k in FIELDS};settings['new_history']='draft';validate_presets([{'name':'Nowe','settings':settings}]);settings['new_history']='invalid'
        with self.assertRaises(ValueError):validate_presets([{'name':'Nowe','settings':settings}])
    def test_central_snapshot(self):
        cs=CentralStore(str(Path(self.tmp.name)/'central'));cs.publish([],{},state={'new_pages':new_wr.demo_pages()});s=SnapshotService(cs);self.assertEqual(s.get({'queue':['new']})['total'],3)
        cs.publish([],{},state={'mode':'full'});
        with self.assertRaises(ValueError):s.get({'queue':['new']})

class NewApiTests(unittest.TestCase):
    def test_generator_and_continuation(self):
        calls=[]
        def fetch(q):
            calls.append(q);return {'query':{'pages':[{'pageid':1,'ns':0,'title':'T','lastrevid':2,'length':42,'categories':[{'title':'Kategoria:A','hidden':False},{'title':'Kategoria:B','hidden':True}], 'revisions':[{'revid':2,'timestamp':'2026-01-01T00:00:00Z'}]}]},**({'continue':{'clcontinue':'x','continue':'||'}} if len(calls)==1 else {})}
        p=new_wr.pending(fetch)[0];self.assertEqual(p['categories'],['Kategoria:A']);self.assertEqual(p['stable'],0);self.assertEqual(len(calls),2);self.assertEqual(calls[0]['generator'],'unreviewedpages')
    def test_redirect_target(self):
        self.assertEqual(new_wr.redirect_target('#PATRZ [[A#B]]'),'A#B');self.assertEqual(new_wr.redirect_check('#PATRZ [[A]]',lambda q:{},'A')['status'],'loop')
        self.assertEqual(new_wr.redirect_check('#REDIRECT [[A]]',lambda q:{'query':{'pages':[{'missing':True}]}})['status'],'missing')
        self.assertEqual(new_wr.redirect_check('#PATRZ [[A]]',lambda q:{'query':{'redirects':[{'from':'A','to':'B'}],'pages':[{'pageid':1}]}})['status'],'double')
    def test_hidden_version_not_served(self):
        p={'pageid':1,'rev':2,'kind':'new'}
        with self.assertRaises(ValueError):new_wr.public_text(p,lambda q:{'query':{'pages':[{'pageid':1,'revisions':[{'revid':2,'texthidden':True,'slots':{'main':{'content':'hidden'}}}]}]}})
    def test_logs(self):
        def fetch(q):
            t=q['letitle'];typ=q['letype'];r=[]
            if typ=='delete':r=[{'logid':1,'action':'delete','title':t,'timestamp':'2026-01-01','commenthidden':True,'comment':'secret'},{'logid':2,'action':'revision','title':t}]
            elif t=='T':r=[{'logid':3,'action':'move','title':'T','params':{'target_title':'Wikipedysta:A/T'},'timestamp':'2026-02-01'}]
            else:r=[{'logid':4,'action':'move','title':t,'params':{'target_title':'T'},'timestamp':'2026-02-02'}]
            return {'query':{'logevents':r}}
        x=new_wr.history({'title':'T'},fetch);self.assertEqual(x['flags'],['deleted','draft','returned']);self.assertFalse(x['complete']);self.assertEqual(next(e for e in x['events'] if e['id']==1)['comment'],'')
