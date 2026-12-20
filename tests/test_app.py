# SPDX-License-Identifier: AGPL-3.0-or-later
import sys,tempfile,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store,Service,DEMO,pending,descendants,category,REASONS
class Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'test.db');self.s=Service(self.store,True)
 def tearDown(self):self.tmp.cleanup()
 def test_report_and_confirm(self):
  p=DEMO[0];rid=self.store.report(p,'missing_sources','A');self.assertEqual(rid,self.store.report(p,'missing_sources','A'))
  self.store.change(rid,'B','confirm');self.store.change(rid,'B','confirm');self.assertEqual(self.store.reports()[0]['confirmations'],['B'])
  self.assertRaises(ValueError,self.store.change,rid,'A','confirm');self.store.change(rid,'B','unconfirm');self.assertEqual(self.store.reports()[0]['confirmations'],[])
 def test_confirmation_kinds_and_switch(self):
  rid=self.store.report(DEMO[0],'technical','A')
  self.store.change(rid,'B','confirm');self.store.change(rid,'C','confirm_unable')
  r=self.store.reports()[0];self.assertEqual(r['confirmation_counts'],{'general':1,'unable':1});self.assertEqual(r['confirmation_kinds'],{'B':'general','C':'unable'})
  self.store.change(rid,'B','confirm_unable');self.store.change(rid,'B','confirm_unable')
  r=self.store.reports()[0];self.assertEqual(len(r['confirmations']),2);self.assertEqual(r['confirmation_counts'],{'general':0,'unable':2});self.assertEqual([e['action'] for e in r['events']],['report','confirm_general','confirm_unable','confirm_unable'])
  self.store.change(rid,'C','unconfirm');self.assertEqual(self.store.reports()[0]['confirmation_counts'],{'general':0,'unable':1})
  self.assertRaises(ValueError,self.store.change,rid,'A','confirm_unable')
 def test_migrate_legacy_confirmations(self):
  rid=self.store.report(DEMO[0],'technical','A')
  with self.store.db() as c:
   c.execute('DROP TABLE confirmations');c.execute('CREATE TABLE confirmations(report_id INTEGER REFERENCES reports(id), actor TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(report_id,actor))');c.execute('INSERT INTO confirmations VALUES(?,?,?)',(rid,'B','2026-12-05T00:00:00Z'));self.store.event(c,rid,'B','confirm')
  migrated=Store(self.store.path);r=migrated.reports()[0];self.assertEqual(r['confirmation_kinds'],{'B':'unable'});self.assertEqual(r['events'][-1]['action'],'confirm');migrated.change(rid,'B','confirm');self.assertEqual(Store(self.store.path).reports()[0]['confirmation_counts'],{'general':1,'unable':0})
 def test_confirmation_api_and_closed_report(self):
  self.s.get({});rid=self.store.report(DEMO[0],'technical','A');self.s.post({'actor':'B','action':'confirm_unable','id':rid});self.assertEqual(self.s.get({})['pages'][0]['reports'][0]['confirmation_counts']['unable'],1)
  self.store.change(rid,'A','resolve');self.assertRaises(ValueError,self.store.change,rid,'C','confirm_unable')
 def test_note_and_resolve(self):
  r=self.store.report(DEMO[0],'technical','A');self.store.change(r,'B','note','Test');self.store.change(r,'B','resolve');self.assertEqual(self.store.reports()[0]['status'],'resolved');self.assertEqual(len(self.store.reports()[0]['events']),3)
 def test_withdraw(self):
  r=self.store.report(DEMO[0],'technical','A');self.store.change(r,'A','withdraw');self.assertEqual(self.store.reports(),[]);self.assertEqual(r,self.store.report(DEMO[0],'technical','A'))
 def test_revision_isolation(self):
  p=DEMO[0];self.store.report({**p,'rev':999},'technical','A');r=self.s.get({})['pages'][0];self.assertEqual(r['reports'],[]);self.assertEqual(len(r['previous_reports']),1)
 def test_filters(self):
  self.assertEqual(len(self.s.get({'category':['Transport'],'depth':['2']})['pages']),2);self.assertEqual(len(self.s.get({'category':['Transport'],'depth':['2'],'exclude':['Tramwaje']})['pages']),1)
 def test_follow(self):
  self.store.follow('A','category','Transport');self.store.follow('A','reason','technical');self.store.report(DEMO[0],'technical','B');r=self.s.get({'actor':['A'],'followed':['1'],'depth':['2']});self.assertEqual(len(r['pages']),1)
 def test_saved_filters_union_and_no_duplicates(self):
  f=[{'category':'Transport','depth':'2'},{'category':'Tramwaje','depth':'0'}];r=self.s.get({'filtersets':[json.dumps(f)]});self.assertEqual(len(r['pages']),2);self.assertEqual(len({p['pageid'] for p in r['pages']}),2)
 def test_saved_filters_independent_criteria(self):
  self.store.report(DEMO[0],'technical','A');f=[{'category':'Transport','depth':'2','reason':'technical'},{'search':DEMO[2]['title']}];r=self.s.get({'filtersets':[json.dumps(f)],'search':['nonexistent']});self.assertEqual({p['pageid'] for p in r['pages']},{DEMO[0]['pageid'],DEMO[2]['pageid']})
 def test_saved_filters_validation(self):
  for f in ([],[{}]*11,[{'depth':'4'}],[{'reason':'unknown'}]):self.assertRaises(ValueError,self.s.get,{'filtersets':[json.dumps(f)]})
 def test_pending_continuation(self):
  p={'pageid':1,'title':'T','lastrevid':2,'flagged':{'stable_revid':1,'pending_since':'2026-01-01T00:00:00Z'}};responses=iter([{'query':{'pages':[dict(p,categories=[{'title':'Kategoria:A'}])]},'continue':{'clcontinue':'x','continue':'||'}},{'query':{'pages':[{'pageid':1,'categories':[{'title':'Kategoria:B'}]}]},'continue':{'gorcontinue':'next','continue':'||'}}]);r=pending(1,lambda q:next(responses));self.assertEqual(r[0]['categories'],['Kategoria:A','Kategoria:B'])
 def test_cycle(self):
  def fake(q):return {'query':{'categorymembers':[{'title':{'Kategoria:A':'Kategoria:B','Kategoria:B':'Kategoria:A'}[q['cmtitle']]}]}}
  self.assertEqual(descendants('A',3,fake),{'Kategoria:A','Kategoria:B'})
 def test_demo_comparisons(self):
  pages=self.s.get({})['pages'];self.assertEqual(len(pages),7)
  for p in pages:
   c=p['comparison'];self.assertNotEqual(c['old_text'],c['new_text']);self.assertTrue(any(r['changed'] for r in c['rows']))
   for side in ('old','new'):
    reconstructed='\n'.join(''.join(part['text'] for part in r[side]) for r in c['rows'] if r[side+'_line'] is not None)
    self.assertEqual(reconstructed,c[side+'_text'])
 def test_no_demo_content_in_live_mode(self):
  self.s.demo=False;self.s.load=lambda limit,refresh=False:[DEMO[0]]
  self.assertNotIn('comparison',self.s.get({})['pages'][0])
 def page_action(self,p,action,**kw):
  return self.s.post(dict(actor='A',action=action,**{k:p[k] for k in ('pageid','rev','stable')},**kw))
 def test_skip_counts_without_identity(self):
  self.s.get({});p=DEMO[0];self.page_action(p,'skip');self.page_action(p,'skip')
  self.assertEqual(self.s.get({})['pages'][0]['skip_count'],2)
  with self.store.db() as c:self.assertEqual(set(c.execute('SELECT * FROM skips').fetchone().keys()),{'pageid','rev','stable','count'})
 def test_demo_decisions_and_reset(self):
  self.s.get({});p=DEMO[0];self.store.report(p,'technical','A');self.page_action(p,'skip');self.page_action(p,'accept')
  r=self.s.get({});self.assertEqual(len(r['pages']),6);self.assertEqual(r['demo_decisions']['accept'],1)
  self.assertRaises(ValueError,self.page_action,p,'accept');self.assertRaises(ValueError,self.page_action,DEMO[1],'revert',reason='invalid')
  self.page_action(DEMO[1],'revert',reason='spam');self.assertEqual(self.s.get({})['demo_decisions'],{'accept':1,'revert':1})
  self.s.post({'action':'reset_demo_decisions','actor':'A'});r=self.s.get({});self.assertEqual(len(r['pages']),7);self.assertEqual(r['pages'][0]['skip_count'],1);self.assertEqual(len(r['pages'][0]['reports']),1)
 def test_live_decisions_blocked(self):
  self.s.get({});self.s.demo=False
  for action in ('accept','revert','reset_demo_decisions'):self.assertRaises(ValueError,self.page_action,DEMO[0],action)
 def test_extended_filters_and_counts(self):
  p=DEMO[0];rid=self.store.report(p,'technical','A');self.store.change(rid,'B','confirm_unable');self.store.change(rid,'C','confirm');self.store.skip(p)
  filters=[{'category':'Transport','depth':'2','min_skips':'1','status':'confirmed'},{'status':'unable'}]
  r=self.s.get({'filtersets':[json.dumps(filters)],'countsets':[json.dumps(filters+[{'status':'none'}])]})
  self.assertEqual(len(r['pages']),1);self.assertEqual(r['queue_counts'],[1,1,6]);self.assertEqual(r['stats']['difficult']['unable'],1)
  self.assertEqual(len(self.s.get({'min_age':['100000']})['pages']),0)
  self.assertEqual(len(self.s.get({'size':['1000plus']})['pages']),0)
 def test_removed_claim_actions(self):
  self.s.get({});p=DEMO[0]
  self.assertNotIn('claim',self.s.get({})['pages'][0]);self.assertFalse(hasattr(self.s,'claims'))
  for act in ('claim','release_claim'):self.assertRaises(ValueError,self.page_action,p,act)
 def test_obsolete_history_and_reopen(self):
  p=DEMO[0];rid=self.store.report(p,'technical','A');self.store.change(rid,'B','confirm')
  self.assertRaises(ValueError,self.store.change,rid,'B','obsolete')
  with self.store.db() as c:
   c.execute("UPDATE reports SET status='obsolete' WHERE id=?",(rid,));self.store.event(c,rid,'B','obsolete')
  self.assertEqual(self.s.get({})['stats']['open'],0);self.assertEqual(self.s.get({})['stats']['resolved'],0)
  self.assertEqual(self.store.reports()[0]['events'][-1]['action'],'obsolete')
  self.store.report(p,'technical','C');r=self.store.reports()[0];self.assertEqual(r['status'],'open');self.assertEqual(r['confirmations'],[]);self.assertEqual(r['events'][-1]['action'],'reopen')
 def test_resolved_remains_in_normal_queue(self):
  rid=self.store.report(DEMO[0],'technical','A');self.store.change(rid,'A','resolve');r=self.s.get({});self.assertEqual(len(r['pages']),7);self.assertEqual(r['stats']['resolved'],1);self.assertNotIn('ready',r['stats']['difficult']);self.assertRaises(ValueError,self.s.get,{'status':['ready']})
 def test_problem_names_and_legacy_history(self):
  self.assertEqual(list(REASONS.values()),['Problemy z WER','Potrzebny ekspert','Gen SI','Niekonsekwencja','Błędy techniczne','Korekta językowa','Wątpliwości dotyczące neutralności','Potrzebna druga opinia','Inny problem'])
  p=DEMO[0];rid=self.store.report(p,'missing_sources','A')
  with self.store.db() as c:c.execute('UPDATE reports SET reason=? WHERE id=?',('verification',rid))
  self.store.change(rid,'B','confirm');self.assertEqual(self.store.report(p,'missing_sources','C'),rid)
  for reason in ('verification','missing_sources'):
   r=self.s.get({'reason':[reason]});self.assertEqual(len(r['pages']),1);self.assertEqual(r['stats']['reasons']['missing_sources'],1);self.assertEqual(r['pages'][0]['reports'][0]['confirmations'],['B'])
 def test_undo_skip_is_single_use_and_profile_bound(self):
  self.s.get({});p=DEMO[0];a=self.page_action(p,'skip')['undo_token'];b=self.s.post(dict(actor='B',action='skip',**{k:p[k] for k in ('pageid','rev','stable')}))['undo_token']
  self.assertEqual(self.s.get({'actor':['B']})['pages'][0]['skip_count'],2)
  self.assertRaises(ValueError,self.page_action,p,'undo_skip',undo_token=b)
  self.page_action(p,'undo_skip',undo_token=a);self.assertEqual(self.s.get({})['pages'][0]['skip_count'],1)
  self.assertRaises(ValueError,self.page_action,p,'undo_skip',undo_token=a)
  self.assertFalse(Service(self.store,True).skip_tokens)

 def test_demo_metadata_and_views(self):
  for p in self.s.get({})['pages']:
   self.assertIsInstance(p['delta'],int);self.assertGreaterEqual(p['edit_count'],p['author_count']);self.assertIn('visual_rows',p['comparison']);self.assertIn('==',p['comparison']['new_text'])
 def test_live_details_aggregate_only(self):
  from unittest.mock import patch
  self.s.demo=False;self.s.pages=[DEMO[0]];p=DEMO[0]
  response={'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':p['rev'],'size':120,'user':'X'},{'revid':150,'size':110,'user':'Y'},{'revid':p['stable'],'size':100,'user':'Z'}]}]}}
  with patch('app.api',return_value=response):r=self.s.details({k:[str(p[k])] for k in ('pageid','rev','stable')})
  self.assertEqual(r,{'delta':20,'edit_count':2,'author_count':2,'authors':['X','Y'],'authors_hidden':False,'complete':True})
if __name__=='__main__':unittest.main()
