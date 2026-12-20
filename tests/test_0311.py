# SPDX-License-Identifier: AGPL-3.0-or-later
import json,tempfile,time,unittest,sqlite3,threading
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from app import Store,Service,DEMO
from server import SnapshotService
from server_store import CentralStore
from performance_wr import cached_sizes,pair_get,pair_put,invalidate_pages,paginate
from sync_queue import synchronize,incremental_pages
from archive_stats import current_day
from statistics_wr import boundary,archive_rows,local_day
from live_views import compare

def p(i):return {'pageid':i,'rev':i+100000,'stable':i+50000,'length':100,'since':'2026-01-01T00:00:00Z','title':f'Artykuł {i:04d}','categories':['Kategoria:A'],'quality':''}
def mw(p):return {'pageid':p['pageid'],'ns':0,'title':p['title'],'lastrevid':p['rev'],'length':p['length'],'flagged':{'stable_revid':p['stable'],'pending_since':p['since']},'categories':[{'title':c} for c in p['categories']]}
def size_fetch(q):return {'query':{'pages':[{'revisions':[{'revid':int(i),'size':80} for i in q['revids'].split('|')]}]}}
class Performance(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.store=CentralStore(Path(self.tmp.name)/'test.sqlite3')
    def tearDown(self):self.tmp.cleanup()
    def test_batch_reports_preserve_history(self):
        for i in range(1,51):
            rid=self.store.report(p(i),'technical','A');self.store.change(rid,'B','confirm');self.store.change(rid,'B','note','note')
        rows=self.store.reports();self.assertEqual(len(rows),50);self.assertEqual(len(rows[-1]['events']),3);self.assertEqual(rows[0]['confirmation_counts']['general'],1)
        short=self.store.reports(history=False);self.assertIsNone(short[0]['events']);self.assertEqual(self.store.report_events(short[0]['id']),rows[0]['events'])
    def test_lazy_report_withdrawn(self):
        rid=self.store.report(p(1),'technical','A');self.store.change(rid,'A','withdraw')
        with self.assertRaises(ValueError):self.store.report_events(rid)
    def test_page_and_global_sort(self):
        self.store.publish([p(i) for i in range(1,96)],{i+50000:80 for i in range(1,96)})
        s=SnapshotService(self.store);a=s.get({'page':['1'],'sort':['alpha']});b=s.get({'page':['2'],'sort':['alpha']});c=s.get({'page':['3'],'sort':['alpha']})
        self.assertEqual((len(a['pages']),len(b['pages']),len(c['pages']),c['total']),(40,40,15,95));self.assertEqual(b['offset'],40);self.assertEqual(a['stats'],b['stats']);self.assertEqual(b['pages'][0]['pageid'],41)
        q={'page':['1'],'sort':['alpha'],'skipped_keys':['1:100001:50001'],'anchor':['95:100095:50095']};r=s.get(q);self.assertEqual(r['offset'],80);self.assertEqual(r['pages'][-1]['pageid'],1)
    def test_random_stable_and_disjoint(self):
        self.store.publish([p(i) for i in range(1,96)],{});s=SnapshotService(self.store)
        q={'page':['1'],'sort':['random'],'seed':['fixed']};a=s.get(q);b=s.get({**q,'page':['2']});self.assertEqual(a['pages'],s.get(q)['pages']);self.assertFalse({x['pageid'] for x in a['pages']}&{x['pageid'] for x in b['pages']})
    def test_snapshot_stamp_only(self):
        self.store.publish([p(1)],{});s=SnapshotService(self.store);s.load()
        with patch.object(self.store,'snapshot',side_effect=AssertionError('payload unnecessary')):self.assertEqual(s.load()[0]['pageid'],1)
    def test_persistent_sizes_and_expiration(self):
        with patch('performance_wr.time.time',return_value=100):
            self.assertEqual(cached_sizes(self.store,[p(1)],size_fetch),{50001:80})
            reopened=CentralStore(self.store.path);self.assertEqual(cached_sizes(reopened,[p(1)],lambda q:self.fail('API reused')),{50001:80})
        with patch('performance_wr.time.time',return_value=86501):
            self.assertEqual(cached_sizes(self.store,[p(1)],lambda q:{'query':{'pages':[]}}),{})
    def test_pair_version_expiry_invalidate(self):
        pair_put(self.store,p(1),'tags',['mw-undo']);self.assertEqual(pair_get(CentralStore(self.store.path),p(1),'tags'),['mw-undo']);self.assertIsNone(pair_get(self.store,{**p(1),'rev':100002},'tags'))
        with patch('performance_wr.ALGORITHM_VERSION',2):self.assertIsNone(pair_get(self.store,p(1),'tags'))
        invalidate_pages(self.store,{1});self.assertIsNone(pair_get(self.store,p(1),'tags'))
    def test_shared_chain(self):
        s=Service(self.store);a=p(1);s.pages=[a];q={k:[str(a[k])] for k in ('pageid','rev','stable')};data={'query':{'pages':[{'pageid':1,'revisions':[{'revid':a['rev'],'parentid':a['stable'],'size':100,'user':'A','tags':['t']},{'revid':a['stable'],'size':80}]}]}}
        with patch('app.api',return_value=data) as api:
            self.assertEqual(s.details(q)['edit_count'],1);self.assertEqual(s.revisions(q)['revisions'][0]['delta'],20);self.assertEqual(s.signals(q|{'kind':['tags']})['tags'],['t']);self.assertEqual(api.call_count,2);self.assertIn('revids',api.call_args.args[0])
    def test_same_pair_concurrent_history(self):
        s=Service(self.store);a=p(1);s.pages=[a];q={k:[str(a[k])] for k in ('pageid','rev','stable')};calls=[];errors=[]
        def fetch(q):calls.append(q);time.sleep(.03);return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':a['rev'],'parentid':a['stable'],'size':100},{'revid':a['stable'],'size':80}]}]}}
        def run():
            try:s.details(q)
            except Exception as e:errors.append(e)
        with patch('app.api',side_effect=fetch):
            ts=[threading.Thread(target=run) for _ in range(5)];[t.start() for t in ts];[t.join() for t in ts]
        self.assertEqual(len(calls),1);self.assertFalse(errors)
    def test_hidden_cache_fails_closed(self):
        s=Service(self.store);a=p(1);s.pages=[a];q={k:[str(a[k])] for k in ('pageid','rev','stable')};q['mode']=['code']
        def fetch(params):return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':rid,'slots':{'main':{'content':str(rid)}}} for rid in (a['stable'],a['rev'])]}]}}
        with patch('app.api',side_effect=fetch):self.assertIn('rows',s.view(q))
        with patch('app.api',return_value={'query':{'pages':[{'pageid':1,'revisions':[{'revid':a['stable'],'sha1hidden':True}]}]}}):
            with self.assertRaises(ValueError):s.view(q)
        self.assertEqual(len(s.view_cache),0)
    def test_code_mode_no_parse(self):
        a=p(1);calls=[]
        def fetch(params):calls.append(params);return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':rid,'slots':{'main':{'content':str(rid)}}} for rid in (a['stable'],a['rev'])]}]}}
        self.assertEqual(set(compare(a,fetch,'code')),{'rows'});self.assertEqual(len(calls),1)
    def test_incremental_new_changed_reviewed(self):
        old=[p(1),p(2),p(3)];changed={**p(1),'rev':100010};new=p(4);reviewed=mw(p(2));reviewed['flagged']['stable_revid']=reviewed['lastrevid']
        def fetch(q):
            if q.get('list')=='recentchanges':return {'query':{'recentchanges':[{'pageid':1,'title':p(1)['title']},{'pageid':4,'title':new['title']}]}}
            if q.get('list')=='logevents':return {'query':{'logevents':[{'pageid':2,'title':p(2)['title'],'ns':0,'type':'review'}] if q['letype']=='review' else []}}
            return {'query':{'pages':[mw(changed),reviewed,mw(new)]}}
        result,_=incremental_pages(old,fetch,100,200);self.assertEqual({x['pageid'] for x in result},{1,3,4});self.assertEqual(next(x for x in result if x['pageid']==1)['rev'],100010)
    def test_incremental_cursor_atomic_failure(self):
        self.store.publish([p(1)],{50001:80},state={'cursor':time.time(),'full_at':time.time()});before=self.store.snapshot()
        def fail(q):raise OSError('offline')
        with self.assertRaises(OSError):synchronize(self.store,fail,incremental=True)
        self.assertEqual(before,self.store.snapshot())
    def test_review_incremental_dedup(self):
        day=local_day();start=boundary(day);cut=start+timedelta(hours=1);calls=[]
        def fetch(q):
            calls.append(q);return {'query':{'logevents':[{'action':'approve','logid':1,'timestamp':(cut-timedelta(seconds=30)).isoformat()},{'action':'approve','logid':2,'timestamp':(cut+timedelta(seconds=30)).isoformat()}]}}
        self.assertEqual(current_day(self.store,day,fetch,cut),1);self.assertEqual(current_day(self.store,day,fetch,cut+timedelta(minutes=1)),2);self.assertGreater(calls[1]['leend'],calls[0]['leend']);self.assertEqual(archive_rows(self.store)[str(day)]['wiki'],2)
if __name__=='__main__':unittest.main()
