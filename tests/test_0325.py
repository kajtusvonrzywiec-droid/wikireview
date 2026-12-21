# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release regressions: category hierarchy, safe links, bounded prefetch cache."""
import time,unittest
from unittest.mock import patch
from comparison_cache_wr import ByteCache,RevisionCache,TTL
from collaboration_wr import CategoryAncestors,category_catalog
from rich_views import article_url,parse_rich
import test_0324
import app

class CacheTests(unittest.TestCase):
    def test_compressed_budget_and_lru(self):
        cache=ByteCache(900)
        for i in range(3):cache[(i,)]=(time.monotonic(),{'text':'tekst '*4000})
        self.assertLessEqual(cache.bytes,cache.budget)
        self.assertIsNotNone(cache.get((2,)))
        self.assertIsNone(cache.get((0,)))
        cache[('expired',)]=(time.monotonic()-TTL-1,{'t':'old'})
        self.assertIsNone(cache.get(('expired',)))
        cache.retain(lambda k:False);self.assertEqual(cache.bytes,0)
    def test_revision_text_reuse_and_visibility(self):
        rc=RevisionCache();p={'pageid':1,'stable':2,'rev':3};calls=[]
        def fetch(q):
            calls.append(q)
            ids=[int(x) for x in str(q['revids']).split('|')]
            return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':rid,'sha1':'public','slots':{'main':{'content':str(rid)}}} for rid in ids]}]}}
        def request(p):
            return rc.fetch(p,fetch,{'prop':'revisions','rvprop':'ids|content','rvslots':'main','revids':str(p['stable'])+'|'+str(p['rev'])})
        request(p);request({**p,'rev':4})
        self.assertEqual(len(calls),3);self.assertEqual(calls[-1]['revids'],'4');self.assertEqual(calls[1]['rvprop'],'ids|sha1')
        with self.assertRaises(ValueError):
            rc.fetch(p,lambda q:{'query':{'pages':[]}}, {'prop':'revisions','rvprop':'ids|content','rvslots':'main','revids':'2|3'})
        self.assertEqual(len(rc.cache),0)
    def test_revision_parse_reuse(self):
        rc=RevisionCache();p={'pageid':1,'stable':2,'rev':3};params={'action':'parse','oldid':2,'prop':'text|revid','disableeditsection':1}
        with patch.object(app,'api',return_value={'parse':{'pageid':1,'revid':2,'text':'<p>Text</p>'}}) as fetch:
            rc.fetch(p,fetch,params);rc.fetch({**p,'rev':4},fetch,params)
            self.assertEqual(fetch.call_count,1)
        rc.drop_pages({1});self.assertEqual(len(rc.cache),0)
    def test_background_yields_to_foreground(self):
        with patch.object(app,'API_FOREGROUND',1),patch.object(app,'API_NEXT',0):
            app.API_CONTEXT.background=True
            try:
                with self.assertRaises(app.PrefetchDeferred):
                    with app.api_slot():self.fail('background must not acquire lock')
            finally:app.API_CONTEXT.background=False

class CategoryTests(unittest.TestCase):
    def test_transitive_with_cycle_and_repeated_cache(self):
        graph={'Kategoria:A':['Kategoria:B'],'Kategoria:B':['Kategoria:C'],'Kategoria:C':['Kategoria:A','Kategoria:D'],'Kategoria:D':[]};calls=[]
        def fetch(q):
            calls.append(q);return {'query':{'pages':[{'title':t,'categories':[{'title':i} for i in graph[t]]} for t in q['titles'].split('|')]}}
        a=CategoryAncestors()
        found,complete=a.resolve(fetch,['Kategoria:A'],['Kategoria:D','Kategoria:Z'])
        self.assertTrue(complete);self.assertIn('Kategoria:D',found);self.assertEqual(len(calls),4)
        found,complete=a.resolve(fetch,['Kategoria:A'],['Kategoria:D']);self.assertTrue(complete);self.assertEqual(len(calls),4)
    def test_partial_not_negative(self):
        def fetch(q):return {'query':{'pages':[{'title':'Kategoria:A','categories':[{'title':'Kategoria:B'}]}]}}
        found,complete=CategoryAncestors().resolve(fetch,['Kategoria:A'],['Kategoria:Z'],max_requests=1)
        self.assertFalse(complete);self.assertIn('Kategoria:B',found)
    def test_search_namespace_and_continuation(self):
        def fetch(q):
            self.assertEqual(q['srnamespace'],14);self.assertEqual(q['sroffset'],50)
            return {'query':{'search':[{'title':'Kategoria:Historia Polski'},{'title':'Inna strona'}]},'continue':{'sroffset':100}}
        self.assertEqual(category_catalog(fetch,'Polski','','50',True),{'categories':['Kategoria:Historia Polski'],'next':100})

class LinkTests(unittest.TestCase):
    def test_internal_links_only(self):
        for src,expected in [('/wiki/Kraków','https://pl.wikipedia.org/wiki/Kraków'),('./Kraków#Historia','https://pl.wikipedia.org/wiki/Kraków#Historia'),('https://pl.wikipedia.org/wiki/Kraków','https://pl.wikipedia.org/wiki/Kraków')]:
            self.assertEqual(article_url(src),expected)
            self.assertEqual(parse_rich('<a href="'+src+'">Kraków</a>')[0]['children'][0]['attrs']['href'],expected)
        for src in ['javascript:evil()','//evil.example/wiki/A','https://pl.wikipedia.org.evil.example/wiki/A','https://pl.wikipedia.org@evil.example/wiki/A','/w/index.php?title=A&action=edit','/wiki/A?action=edit','/wiki/Specjalna:Wyloguj','/wiki/%53pecial:Logout','/wiki/%2e%2e/w/index.php','/wiki/../w/index.php']:
            self.assertEqual(article_url(src),'',src)
            self.assertNotIn('href',parse_rich('<a href="'+src+'">Link</a>')[0]['children'][0]['attrs'])

class PrefetchTests(unittest.TestCase):
    def test_authenticated_prefetch_and_shared_hit(self):
        t=test_0324.Pilot();t.setUp()
        try:
            from app import DEMO
            p=DEMO[0];data={k:p[k] for k in ('pageid','rev','stable')};data['mode']='code';cookie,token=t.login()
            self.assertEqual(t.call('/api/prefetch','POST',obj=data)['status'],401)
            self.assertEqual(t.call('/api/prefetch','POST',cookie,'invalid',data)['status'],403)
            def fetch(q):
                ids=[int(x) for x in str(q['revids']).split('|')]
                return {'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':rid,'sha1':'public','slots':{'main':{'content':str(rid)}}} for rid in ids]}]}}
            with patch('app.api',side_effect=fetch) as api:
                first=t.call('/api/prefetch','POST',cookie,token,data);self.assertEqual(first['body'],{'status':'ready'})
                again=t.call('/api/prefetch','POST',cookie,token,data);self.assertEqual(again['body'],{'status':'ready'});self.assertEqual(api.call_count,1)
                view=t.call('/api/comparison?'+'&'.join(f'{k}={v}' for k,v in data.items()),cookie=cookie)
                self.assertEqual(view['status'],200);self.assertIn('rows',view['body']);self.assertEqual(api.call_count,2);self.assertEqual(api.call_args.args[0]['rvprop'],'ids|sha1')
                self.assertEqual(t.call('/api/prefetch','POST',cookie,token,{**data,'rev':99999999})['status'],400)
        finally:t.tearDown()
