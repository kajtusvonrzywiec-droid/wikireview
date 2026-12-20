# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from datetime import date,datetime,timezone,timedelta
from app import Store,Service,DEMO
from statistics_wr import dashboard,aggregate,save_day,archive_rows,count_reviews,boundary,close_verified,record_queue,local_day
from server_store import CentralStore
class Stats38(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True)
 def tearDown(self):self.tmp.cleanup()
 def test_specific_confirmation(self):
  a=self.store.report(DEMO[0],'technical','A');b=self.store.report(DEMO[0],'expert_needed','A');self.store.change(a,'B','confirm');self.store.change(a,'C','confirm');self.store.report(DEMO[1],'expert_needed','A')
  self.assertEqual(self.s.get({'help_reason':['expert_needed'],'help_confirm':['2']})['pages'],[])
  self.store.change(b,'B','confirm_unable');self.assertEqual(len(self.s.get({'help_reason':['expert_needed'],'help_confirm':['1']})['pages']),1)
  self.assertEqual(dashboard(self.s,{})['problem_counts']['expert_needed'],2)
 def test_expert_tiles(self):
  self.store.report(DEMO[0],'expert_needed','A');d=dashboard(self.s,{});self.assertEqual(dict(d['expert_categories']),dict.fromkeys(DEMO[0]['categories'],1))
 def test_auto_close_reset(self):
  p=DEMO[0];r=self.store.report(p,'technical','A');self.s.get({});self.s.post({'actor':'A','action':'accept',**{k:p[k] for k in ('pageid','rev','stable')}});self.assertEqual(self.store.reports()[0]['status'],'resolved');self.assertEqual(aggregate(self.store,True)['problems']['technical']['all'],[1,1]);self.assertEqual(aggregate(self.store,True)['reviews']['wikireview']['today'],1);self.store.reset_decisions();self.assertEqual(self.store.reports()[0]['status'],'open')
 def test_revert_periods(self):
  p=DEMO[0];self.store.decide(p,'revert','spam');d=aggregate(self.store,True);self.assertEqual(d['reverts']['spam'],{'all':1,'30':1,'7':1,'today':1});self.assertIsNone(d['reviews']['wiki']['today'])
 def test_day_merge(self):
  day=local_day();save_day(self.store,day,{'wiki':8,'other':8});save_day(self.store,day,{'pending':3});self.assertEqual(archive_rows(self.store)[str(day)],{'wiki':8,'other':8,'pending':3});self.assertEqual(aggregate(self.store,False)['reviews']['wiki']['today'],8)
 def test_warsaw_dst(self):
  self.assertEqual(boundary(date(2026,3,30))-boundary(date(2026,3,29)),timedelta(hours=23));self.assertEqual(boundary(date(2026,10,26))-boundary(date(2026,10,25)),timedelta(hours=25))
 def test_log_continuation_dedup(self):
  day=date(2026,12,7);ts='2026-12-07T01:00:00Z';a={'action':'approve','logid':1,'timestamp':ts};b={'action':'approve-i','logid':2,'timestamp':ts};c={'action':'unapprove','logid':3,'timestamp':ts};auto={'action':'approve-a','logid':4,'timestamp':ts};calls=[]
  def fetch(q):
   calls.append(q);return {'query':{'logevents':[a,b,c,auto] if 'lecontinue' not in q else [a]},**({'continue':{'lecontinue':'next'}} if 'lecontinue' not in q else {})}
  self.assertEqual(count_reviews(day,fetch),2);self.assertEqual(len(calls),2)
 def test_verified_close(self):
  p=DEMO[0];self.store.report(p,'technical','A');self.store.report(DEMO[1],'technical','A')
  def fetch(q):
   if q['prop']=='flagged':return {'query':{'pages':[{'pageid':p['pageid'],'flagged':{'stable_revid':p['rev']}}]}}
   return {'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':p['rev']}]}]}}
  self.assertEqual(close_verified(self.store,fetch),1);self.assertEqual([r['status'] for r in self.store.reports()],['resolved','open'])
 def test_queue_snapshot(self):
  record_queue(self.store,DEMO);r=archive_rows(self.store)[str(local_day())];self.assertEqual(r['pending'],len(DEMO));self.assertIn('queue_at',r)
 def test_central_archive_sqlite(self):
  c=CentralStore(Path(self.tmp.name)/'central');save_day(c,local_day(),{'wiki':1});self.assertEqual(archive_rows(c)[str(local_day())]['wiki'],1)
