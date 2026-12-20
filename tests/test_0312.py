# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile, unittest, time, threading
from unittest.mock import patch
from app import Service, Store
from similarity_wr import changes, match_changes, analyze, candidates, Cache, Limit, MAX_CHARS, MAX_REVERTS
from server import validate_presets

BASE='Wspólny wstęp.\nHistoria miejscowości została opisana w kilku książkach.\nZakończenie.'
ADDED='W 2020 roku zbudowano nową linię tramwajową na terenie miasta.'
P={'pageid':7,'stable':20,'rev':21,'since':'2026-12-10T12:00:00Z','title':'Test','categories':[],'quality':'','length':100}
Q={k:[str(P[k])] for k in ('pageid','stable','rev')}
R={'rev':15,'parent':14,'timestamp':'2026-12-01T10:00:00Z','revert':True}
H={'complete':True,'counts':{'90':1},'entries':[R]}

def fake_fetch(texts,hidden=(),pageid=7):
    calls=[]
    def fetch(args):
        calls.append(args)
        ids=list(map(int,args['revids'].split('|')))
        revs=[]
        for rid in ids:
            if rid not in texts:continue
            if rid in hidden:revs.append({'revid':rid,'texthidden':True});continue
            if args['rvprop']=='ids|sha1':revs.append({'revid':rid,'sha1':'abc'})
            else:revs.append({'revid':rid,'slots':{'main':{'content':texts[rid],'contentmodel':'wikitext'}}})
        return {'query':{'pages':[{'pageid':pageid,'revisions':revs}]}}
    return fetch,calls

class SimilarityTest(unittest.TestCase):
    def test_exact_and_fuzzy(self):
        a=changes(BASE,BASE+'\n'+ADDED)
        self.assertTrue(match_changes(a,a)['exact'])
        b=changes(BASE,BASE+'\n'+ADDED.replace('2020','2021'))
        m=match_changes(a,b);self.assertFalse(m['exact']);self.assertGreaterEqual(m['score'],55)
        self.assertLess(m['score'],100)
    def test_unchanged_context_no_match(self):
        a=changes(BASE,BASE+'\n'+ADDED)
        b=changes(BASE,BASE+'\nSzerokie ulice przebudowano według planów architekta.')
        self.assertIsNone(match_changes(a,b))
        self.assertIsNone(match_changes(a,changes(BASE+'\n'+ADDED,BASE)))
    def test_link_single_token(self):
        a=changes(BASE,BASE+'\n[[Link do reklamy]]')
        self.assertTrue(match_changes(a,a)['exact'])
    def test_short_generic_ignored(self):
        a=changes(BASE,BASE+'\nTak')
        self.assertIsNone(match_changes(a,a))
    def test_revert_direction(self):
        fetch,calls=fake_fetch({20:BASE,21:BASE+'\n'+ADDED,14:BASE+'\n'+ADDED,15:BASE})
        v=analyze(P,H,fetch);self.assertEqual(v['status'],'exact');self.assertEqual(v['match']['direction'],'added');self.assertEqual(v['match']['revert'],15);self.assertEqual(len(calls),2)
        fetch,_=fake_fetch({20:BASE+'\n'+ADDED,21:BASE,14:BASE,15:BASE+'\n'+ADDED})
        self.assertEqual(analyze(P,H,fetch)['match']['direction'],'removed')
    def test_nonpublic_partial(self):
        fetch,_=fake_fetch({20:BASE,21:BASE+'\n'+ADDED,14:BASE+'\n'+ADDED,15:BASE},hidden=(14,))
        v=analyze(P,H,fetch);self.assertEqual(v['status'],'partial');self.assertIsNone(v['match']);self.assertFalse(v['complete'])
    def test_other_page_rejected(self):
        fetch,_=fake_fetch({20:BASE,21:BASE+'\n'+ADDED,14:BASE+'\n'+ADDED,15:BASE},pageid=99)
        self.assertEqual(analyze(P,H,fetch)['status'],'partial')
    def test_no_candidate_no_content_fetch(self):
        fetch,calls=fake_fetch({});v=analyze(P,{'complete':True,'counts':{'90':0},'entries':[]},fetch)
        self.assertEqual(v['status'],'none');self.assertFalse(calls)
    def test_history_cutoff_and_limit(self):
        r={**R,'timestamp':'2026-12-11T00:00:00Z'}
        self.assertEqual(candidates(P,{**H,'entries':[r]})[0],[])
        many=[{**R,'rev':i+2,'parent':i+1} for i in range(10)]
        entries,complete=candidates(P,{'complete':True,'counts':{'90':10},'entries':many});self.assertEqual(len(entries),MAX_REVERTS);self.assertFalse(complete)
    def test_large_text_limit(self):
        with self.assertRaises(Limit):changes('x'*(MAX_CHARS+1),'y')
    def test_cache_pair_version_and_expiration(self):
        c=Cache();c.put(P,{'status':'none'});self.assertIsNone(c.get({**P,'rev':22}));self.assertIsNotNone(c.get(P));c.retain(set());self.assertIsNone(c.get(P))
        c.put(P,{'status':'none'});
        with patch('similarity_wr.time.monotonic',return_value=time.monotonic()+601):self.assertIsNone(c.get(P))
    def test_service_cache_verifies_visibility(self):
        with tempfile.TemporaryDirectory() as d:
            service=Service(Store(d+'/db'));service.pages=[P]
            fetch,calls=fake_fetch({20:BASE,21:BASE+'\n'+ADDED,14:BASE+'\n'+ADDED,15:BASE})
            with patch.object(service,'signals_for',return_value=H),patch('app.api',side_effect=fetch):
                self.assertEqual(service.similarity(Q)['status'],'exact');self.assertEqual(service.similarity(Q)['status'],'exact');self.assertEqual(len(calls),3);self.assertEqual(calls[-1]['rvprop'],'ids|sha1')
            fetch,_=fake_fetch({20:BASE,21:BASE+'\n'+ADDED,14:BASE+'\n'+ADDED,15:BASE},hidden=(14,))
            with patch('app.api',side_effect=fetch):self.assertEqual(service.similarity(Q)['status'],'partial')
            self.assertIsNone(service.similarity_cache.get(P))
    def test_filter_no_network_and_unknown_distinct(self):
        with tempfile.TemporaryDirectory() as d:
            s=Service(Store(d+'/db'),True)
            with patch('app.api',side_effect=AssertionError('unexpected API call')):
                self.assertEqual(s.get({'similarity':['unknown']})['total'],7)
                self.assertEqual(s.get({'similarity':['none']})['total'],0)
                p=s.pages[0];q={k:[str(p[k])] for k in ('pageid','rev','stable')};self.assertEqual(s.similarity(q)['status'],'exact')
                self.assertEqual(s.get({'similarity':['exact']})['total'],1)
                self.assertEqual(s.get({'similarity':['unknown']})['total'],6)
                self.assertEqual(s.get({'similarity':['any']})['total'],1)
    def test_no_bulk_analysis_saved_filters(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            s=Service(Store(d+'/db'),True)
            with patch.object(s,'similarity',side_effect=AssertionError('unexpected analysis')):
                out=s.get({'countsets':[json.dumps([{'similarity':'unknown'},{'similarity':'any'}])]});self.assertEqual(out['queue_counts'],[7,0])
    def test_old_presets_and_new_field(self):
        settings=dict(search='',category='',exclude='',depth='0',reason='',min_age='0',size='',min_skips='0',status='')
        validate_presets([{'name':'Stary','settings':settings}]);validate_presets([{'name':'Nowy','settings':{**settings,'similarity':'any'}}])
        with self.assertRaises(ValueError):validate_presets([{'name':'Zły','settings':{**settings,'similarity':'unexpected'}}])
    def test_concurrent_analysis_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            s=Service(Store(d+'/db'),True);s.load(None);p=s.pages[0];q={k:[str(p[k])] for k in ('pageid','rev','stable')}
            import similarity_wr
            actual=similarity_wr.demo;results=[]
            def delayed(*args):time.sleep(.02);return actual(*args)
            with patch('similarity_wr.demo',side_effect=delayed) as fn:
                ts=[threading.Thread(target=lambda:results.append(s.similarity(q))) for _ in range(5)]
                for t in ts:t.start()
                for t in ts:t.join()
                self.assertEqual(fn.call_count,1);self.assertEqual(len(results),5)

if __name__=='__main__':unittest.main()
