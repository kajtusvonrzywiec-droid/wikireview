# SPDX-License-Identifier: AGPL-3.0-or-later
import sys,tempfile,unittest,json,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store,Service,DEMO,REVERT_REASONS,revert_prefix
from server import validate_presets,FIELDS
class NewFeatures(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'test.db');self.s=Service(self.store,True)
 def tearDown(self):self.tmp.cleanup()
 def test_or_and_active_only(self):
  self.store.report(DEMO[0],'technical','A');self.store.report(DEMO[0],'expert_needed','A');self.store.report(DEMO[1],'expert_needed','A');r=self.store.report(DEMO[2],'technical','A');self.store.change(r,'A','resolve')
  q={'reason':['technical,expert_needed'],'countsets':[json.dumps([{'reason':'technical,expert_needed'},{'status':'none'},{}])]};result=self.s.get(q)
  self.assertEqual([p['pageid'] for p in result['pages']],[100,101]);self.assertEqual(result['queue_counts'],[2,5,7]);self.assertEqual(len(self.s.get({'status':['none']})['pages']),5)
 def test_multiselect_saved_and_legacy(self):
  self.store.report(DEMO[0],'missing_sources','A');self.store.report(DEMO[1],'language','A');self.store.report(DEMO[2],'technical','A')
  self.assertEqual([p['pageid'] for p in self.s.get({'filtersets':[json.dumps([{'reason':'verification,language'},{'reason':'technical'}]) ]})['pages']],[100,101,102])
  fields={k:('0' if k in ('depth','min_age','min_skips') else '') for k in FIELDS};fields['reason']='verification,language';items=[{'name':'Test','settings':fields}];self.assertEqual(validate_presets(items),items)
  fields['reason']='technical,invalid';self.assertRaises(ValueError,validate_presets,items)
 def test_summary_inflections(self):
  for n,phrase in [(1,'ostatnią zmianę'),(2,'2 ostatnie zmiany'),(5,'5 ostatnich zmian'),(12,'12 ostatnich zmian'),(22,'22 ostatnie zmiany'),(114,'114 ostatnich zmian')]:self.assertEqual(revert_prefix(n,103),f'Wycofano {phrase}, przywrócono wersję 103. Powód: ')
 def test_summary_saved_and_distinct_reasons(self):
  self.s.get({});p=DEMO[1];base=dict(actor='A',action='revert',**{k:p[k] for k in ('pageid','rev','stable')});prefix=revert_prefix(3,p['stable'])
  for summary in ('',prefix,'a'*501):self.assertRaises(ValueError,self.s.post,{**base,'reason':'other','summary':summary})
  summary=prefix+'brak źródeł. Doprecyzowanie.';self.s.post({**base,'reason':'no_sources','summary':summary});self.assertEqual(self.store.decisions()[(p['pageid'],p['rev'],p['stable'])]['summary'],summary)
  self.assertEqual(REVERT_REASONS['unreliable_sources'],'Niewiarygodne źródła');self.assertEqual(self.s.get({})['stats']['demo_revert_reasons']['no_sources'],1)
 def test_old_decision_migration(self):
  with self.store.db() as c:
   c.execute('DROP TABLE demo_decisions');c.execute("CREATE TABLE demo_decisions(pageid INTEGER,rev INTEGER,stable INTEGER,decision TEXT,reason TEXT,PRIMARY KEY(pageid,rev,stable))");c.execute("INSERT INTO demo_decisions VALUES(100,200,100,'revert','missing_sources')")
  store=Store(self.store.path);self.assertEqual(store.decisions()[(100,200,100)]['summary'],'');self.assertEqual(Service(store,True).get({})['stats']['demo_revert_reasons']['missing_sources'],1)
