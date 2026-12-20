# SPDX-License-Identifier: AGPL-3.0-or-later
"""New collaboration, identity, data preservation and bounded rule analysis."""
import tempfile,unittest,time,threading,io,json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode,urlsplit,parse_qs
from app import Store,Service,DEMO
from server import Web
from server_store import CentralStore
import collaboration_wr as c
import structure_wr as st

A='Redaktor A';B='Redaktor B'
def q(p):return {k:[str(p[k])] for k in ('pageid','rev','stable')}
def key(p):return {k:p[k] for k in ('pageid','rev','stable')}
class Collaboration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db'
        self.store=Store(self.path);self.s=Service(self.store,True)
        self.p=self.s.get({})['pages'][0]
    def tearDown(self):self.tmp.cleanup()
    def change(self,action,name=A,uid='local-a',**data):
        return self.s.collaboration({'action':action,**data},uid,name,uid!='local-reader')
    def save(self,p=None,enabled=True,**kw):
        return self.change('later',**key(p or self.p),enabled=enabled,**kw)
    def report(self,actor=A,p=None):
        return self.s.post({'action':'report','actor':actor,'reason':'technical',**key(p or self.p)})['id']
    def own(self,uid='local-a',name=A,**q):
        return self.s.personal({k:[str(v)] for k,v in q.items()},uid,name)
    def test_bookmarks_private_and_idempotent(self):
        self.assertEqual(self.save()['count'],1);self.assertEqual(self.save()['count'],1)
        self.assertEqual(self.s.get({'actor':[A],'my_later':['1']})['total'],1)
        self.assertEqual(self.s.get({'actor':[B],'my_later':['1']})['total'],0)
        self.assertEqual(self.store.skip_counts(),{})
        self.assertEqual(len(self.store.reports()),0)
        self.assertTrue(self.s.get({'actor':[A]})['pages'][0]['saved_later'])
        self.assertFalse(self.s.get({'actor':[B]})['pages'][0]['saved_later'])
        self.save(enabled=False);self.assertEqual(c.later(self.store,'local-a'),[])
    def test_bookmark_persists_after_review_and_restart(self):
        self.save()
        self.s.post({'actor':A,'action':'accept',**key(self.p)})
        s=Service(Store(self.path),True)
        result=s.get({'actor':[A],'my_later':['1']})
        self.assertEqual(result['total'],0);self.assertEqual(result['later_count'],1)
        self.assertEqual(result['later_missing'][0]['pageid'],self.p['pageid'])
        s.collaboration({'action':'later','pageid':self.p['pageid'],'enabled':False},'local-a',A,True)
        self.assertEqual(c.later(s.store,'local-a'),[])
    def test_bookmarks_mixed_new_pages(self):
        p=self.s.get({'queue':['new']})['pages'][0]
        self.save();self.save(p)
        result=self.s.get({'actor':[A],'my_later':['1']});self.assertEqual(result['total'],2)
        self.assertEqual({i['pageid'] for i in result['pages']},{self.p['pageid'],p['pageid']})
    def test_bookmarked_new_version_visible(self):
        self.save()
        with self.store.db() as db:db.execute('UPDATE wr_later SET rev=rev-1')
        p=self.s.get({'actor':[A],'my_later':['1']})['pages'][0]
        self.assertTrue(p['later_changed'])
    def test_invalid_and_reader_bookmarks(self):
        with self.assertRaises(ValueError):self.change('later',pageid=999,rev=1,stable=0,enabled=True)
        self.save(name='Wikipedysta (bez uprawnień)',uid='local-reader')
        self.assertEqual(len(c.later(self.store,'local-reader')),1)
        with self.assertRaises(ValueError):self.save(enabled='yes')
    def test_presence_nonblocking_and_expiry(self):
        v=list(key(self.p).values());uid='local-a';tab='tab-123456'
        with patch('collaboration_wr.time.monotonic',return_value=10):
            self.change('presence',tab=tab,active=v,visible=[v[0]])
            b=self.change('presence',name=B,uid='local-b',tab='tab-654321',active=v,visible=[v[0]])
            self.assertEqual(b['checking'][str(v[0])][0]['name'],A);self.assertTrue(b['shared'])
            a=self.change('presence',tab=tab,active=None,visible=[v[0]])
            self.assertEqual(a['checking'][str(v[0])][0]['name'],B)
        with patch('collaboration_wr.time.monotonic',return_value=101):
            self.assertEqual(self.change('presence',tab=tab,active=None,visible=[v[0]])['checking'],{})
        # Neither action locked the page or changed skip counters.
        self.assertEqual(self.store.skip_counts(),{});self.assertEqual(self.store.reports(),[])
    def test_presence_different_tabs_release(self):
        v=list(key(self.p).values());self.change('presence',tab='tab-123456',active=v,visible=[v[0]])
        self.change('presence',tab='tab-654321',active=None,visible=[])
        self.assertTrue(self.s.presence.items)
        self.change('presence',tab='tab-123456',active=None,visible=[])
        self.assertFalse(self.s.presence.items)
    def test_presence_readonly_cannot_signal(self):
        v=list(key(self.p).values())
        result=self.change('presence',name='Wikipedysta (bez uprawnień)',uid='local-reader',tab='tab-123456',active=v,visible=[v[0]])
        self.assertFalse(result['shared'])
        with self.assertRaises(ValueError):self.change('presence',tab='tab-123456',active=v,visible=[])
        with self.assertRaises(ValueError):self.change('presence',tab='tab-123456',active=v,visible=[v[0]]*41)
    def test_presence_stale_key_no_signal(self):
        v=list(key(self.p).values());v[1]+=999
        self.assertFalse(self.change('presence',tab='tab-123456',active=v,visible=[v[0]])['shared'])
    def test_reports_are_own_and_track_reactions(self):
        rid=self.report()
        self.s.post({'actor':B,'action':'confirm','id':rid})
        self.s.post({'actor':B,'action':'note','id':rid,'note':'sprawdzone'})
        a=self.own()['items'][0]
        self.assertEqual((a['id'],a['confirmations'],a['comments'],a['last_actor']),(rid,1,1,B))
        self.assertEqual(self.own('local-b',B)['total'],0)
        self.s.post({'actor':B,'action':'resolve','id':rid})
        self.assertEqual(self.own(status='open')['total'],0);self.assertEqual(self.own(status='resolved')['total'],1)
    def test_legacy_and_uid_rename(self):
        rid=self.report()
        self.assertEqual(self.own('local-a','Nowa nazwa')['items'][0]['id'],rid)
        old=self.store.report(self.p,'other',A)
        self.assertIn(old,[r['id'] for r in self.own()['items']])
        self.assertNotIn(old,[r['id'] for r in self.own('local-a','Nowa nazwa')['items']])
    def test_withdrawn_reports_visible_to_owner(self):
        rid=self.report();self.s.post({'actor':A,'action':'withdraw','id':rid})
        self.assertEqual(self.own(status='withdrawn')['items'][0]['id'],rid)
    def test_sent_requests_only_active(self):
        rid=self.report();self.s.post({'actor':A,'action':'help_invite','id':rid,'recipient':'local-b','note':'pomoc'})
        self.assertEqual(self.own(tab='sent')['items'][0]['recipient'],B)
        self.assertEqual(self.own('local-b',B,tab='sent')['total'],0)
        self.s.post({'actor':B,'action':'help_dismiss','id':rid})
        self.assertEqual(self.own(tab='sent')['total'],0)
    def test_triage_outcome_attributed_to_creator(self):
        p=self.s.get({'queue':['new']})['pages'][0]
        self.s.post({'actor':A,'action':'dnu','reason':'dnu','summary':'Test','request_type':'bio',**key(p)})
        self.s.post({'actor':'Administrator demo','action':'resolve_triage','procedure':'dnu','outcome':'left',**key(p)})
        row=self.own(tab='triage')['items'][0];self.assertEqual(row['outcome'],'left')
        self.assertEqual(self.own('local-b',B,tab='triage')['total'],0)
        self.s.post({'actor':A,'action':'reset_demo_decisions'})
        self.assertEqual(self.own(tab='triage')['total'],0)
    def test_expertise_voluntary_and_suggestion(self):
        self.change('expertise',name=B,uid='local-b',topics=['transport'])
        p=next(x for x in self.s.pages if 'Kategoria:Transport' in x['categories'] or any('kolej' in y.lower() or 'tramwaj' in y.lower() for y in x['categories']))
        rid=self.report(p=p);rows=self.s.help_candidates('local-a',{'report':[str(rid)]})
        self.assertEqual(rows[0]['name'],B);self.assertIn('Transport',rows[0]['matches'])
        self.change('expertise',name=B,uid='local-b',topics=[])
        self.assertEqual(c.expertise(self.store,'local-b'),[])
        with self.assertRaises(ValueError):self.change('expertise',topics=['not-valid'])
        with self.assertRaises(ValueError):self.change('expertise',name='Wikipedysta (bez uprawnień)',uid='local-reader',topics=['transport'])
    def test_opt_out_help_not_suggested(self):
        self.change('expertise',name=B,uid='local-b',topics=['transport'])
        self.s.post({'actor':B,'action':'help_preference','enabled':False})
        rid=self.report();self.assertNotIn(B,[u['name'] for u in self.s.help_candidates('local-a',{'report':[str(rid)]})])
    def test_focus_does_not_return_other_pages(self):
        self.assertEqual(self.s.get({'focus_id':[str(self.p['pageid'])]})['total'],1)
        self.assertEqual(self.s.get({'focus_id':['9999999']})['total'],0)
    def test_structure_demo_no_network(self):
        with patch('app.api',side_effect=AssertionError('unexpected network')):
            self.assertIn(self.s.structure(q(self.p))['status'],('complete','partial'))
            self.assertEqual(self.s.structure(q(self.p)),self.s.structure(q(self.p)))
class Structure(unittest.TestCase):
    def test_counts_changed_refs_links_categories_urls_numbers(self):
        old='Ala posiada pięć kotów i 10 psów.<ref>Stare</ref>\n[[Kategoria:A]] [[Link A]] https://old.test\n{{Dopracować}}'
        new='Ala posiada pięć kotów i 20 psów.<ref>Nowe</ref>\n[[Kategoria:B]] [[Link B]] https://new.test'
        r=st.analyze(old,new);self.assertEqual(r['status'],'complete')
        self.assertEqual(r['changes']['references'],{'added':1,'removed':1})
        self.assertEqual(r['changes']['links'],{'added':1,'removed':1})
        self.assertEqual(r['changes']['categories'],{'added':1,'removed':1})
        self.assertEqual(r['changes']['urls'],{'added':1,'removed':1})
        self.assertEqual(r['changes']['numbers'],{'added':1,'removed':1})
        self.assertEqual(r['changes']['issue_templates']['removed'],1)
    def test_ignored_markup_and_selfclosing(self):
        r=st.analyze('<!-- [[Kategoria:A]] -->','<nowiki>[[Kategoria:B]]</nowiki><ref name="x"/>')
        self.assertEqual(r['changes']['categories'],{'added':0,'removed':0});self.assertEqual(r['changes']['references']['added'],1)
    def test_limit_and_malformed(self):
        self.assertEqual(st.analyze('x'*st.MAX_CHARS,'x')['status'],'partial')
        self.assertEqual(st.analyze('','<ref>'*40000)['reason'],'markup')
    def test_pairs_versions_and_algorithm_version(self):
        p={'pageid':1,'rev':3,'stable':2};cache=st.Cache()
        x=cache.get(p,None,lambda:('a','b'))
        self.assertEqual(cache.get(p,None,lambda:self.fail('recomputed')),x)
        with patch('structure_wr.VERSION',2):cache.get(p,None,lambda:('a','c'))
        self.assertEqual(len(cache.results),2)
        cache.retain(set());self.assertEqual(len(cache.results),0)
    def test_content_cache_reuse_visibility_and_hidden(self):
        p={'pageid':1,'rev':3,'stable':2};cache=st.Cache();calls=[]
        def fetch(q):
            calls.append(q['rvprop'])
            if q['rvprop']=='ids|sha1':return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':2,'sha1':'x'},{'revid':3,'sha1':'y'}]}]}}
            return {'query':{'pages':[{'pageid':1,'revisions':[{'revid':2,'slots':{'main':{'content':'A'}}},{'revid':3,'slots':{'main':{'content':'B'}}}]}]}}
        cache.get(p,fetch);cache.get(p,fetch)
        cache.pair_fetch(p,fetch,{'rvprop':'ids|content','rvslots':'main','revids':'3|2'})
        self.assertEqual(calls,['ids|content','ids|sha1','ids|sha1'])
        with self.assertRaises(ValueError):cache.get(p,lambda q:{'query':{'pages':[]}})
        self.assertEqual(len(cache.results),0);self.assertEqual(len(cache.raw),0)
    def test_parallel_analysis_busy(self):
        p={'pageid':1,'rev':3,'stable':2};cache=st.Cache();cache.work.acquire()
        try:self.assertEqual(cache.get(p,None,lambda:self.fail('ran'))['status'],'busy')
        finally:cache.work.release()
class NewServer(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=CentralStore(self.tmp.name+'/db');self.db.publish(DEMO,{p['stable']:p['length'] for p in DEMO})
        self.web=Web(self.db,'https://test.toolforge.org','id','secret',['A','B','C'],lambda path,form=None,token=None: {'access_token':form['code']} if path=='access_token' else {'username':token,'sub':{'A':1,'B':2,'C':3}[token]},lambda name:name!='C')
        self.a=self.login('A');self.b=self.login('B');self.c=self.login('C');self.p=DEMO[0]
    def tearDown(self):self.tmp.cleanup()
    def call(self,path,session=('', ''),body=None,origin='https://test.toolforge.org'):
        u=urlsplit(path);cookie,token=session;raw=json.dumps(body).encode() if body is not None else b'';h={}
        env={'PATH_INFO':u.path,'QUERY_STRING':u.query,'REQUEST_METHOD':'POST' if body is not None else 'GET','HTTP_COOKIE':cookie,'HTTP_ORIGIN':origin,'HTTP_X_WIKIREVIEW_TOKEN':token,'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(raw)),'wsgi.input':io.BytesIO(raw)}
        def start(status,headers):h.update(status=int(status.split()[0]),headers=dict(headers))
        raw=b''.join(self.web(env,start));h['body']=json.loads(raw) if raw and h['headers']['Content-Type'].startswith('application/json') else raw;return h
    def login(self,name):
        a=self.call('/login');cookie=a['headers']['Set-Cookie'].split(';')[0];state=parse_qs(urlsplit(a['headers']['Location']).query)['state'][0]
        r=self.call('/oauth/callback?'+urlencode({'state':state,'code':name}),(cookie,''));cookie=r['headers']['Set-Cookie'].split(';')[0]
        return cookie,self.call('/api/config',(cookie,''))['body']['token']
    def test_private_and_csrf(self):
        self.call('/api/pages',self.a)
        payload={'action':'later','enabled':True,**key(self.p),'uid':'2','actor':'B'}
        self.assertEqual(self.call('/api/collaboration',self.a,payload)['status'],200)
        self.assertEqual(self.call('/api/pages?my_later=1&actor=A',self.b)['body']['total'],0)
        self.assertEqual(self.call('/api/pages?my_later=1',self.a)['body']['total'],1)
        self.assertEqual(self.call('/api/collaboration',self.a,payload,'https://bad.example')['status'],403)
        self.assertEqual(self.call('/api/my-reports')['status'],401)
    def test_server_own_reports_and_permissions(self):
        self.call('/api/pages',self.a)
        r=self.call('/api/action',self.a,{'action':'report','reason':'technical',**key(self.p),'actor':'B'})
        self.assertEqual(r['status'],200)
        self.assertEqual(self.call('/api/my-reports',self.a)['body']['total'],1)
        self.assertEqual(self.call('/api/my-reports?actor=A&uid=1',self.b)['body']['total'],0)
        self.assertEqual(self.call('/api/collaboration',self.c,{'action':'expertise','topics':['transport']})['status'],400)
        self.assertEqual(self.call('/api/action',self.a,{'action':'accept',**key(self.p)})['status'],403)
    def test_server_presence_readonly_no_write(self):
        self.call('/api/pages',self.a)
        payload={'action':'presence','tab':'tab-123456','active':list(key(self.p).values()),'visible':[self.p['pageid']],'actor':'B'}
        self.assertTrue(self.call('/api/collaboration',self.a,payload)['body']['shared'])
        r=self.call('/api/collaboration',self.c,{**payload,'tab':'tab-654321'})['body'];self.assertFalse(r['shared']);self.assertEqual(r['checking'][str(self.p['pageid'])][0]['name'],'A')
        # Logout drops own active indicator.
        self.call('/api/logout',self.a,{})
        self.assertEqual(self.call('/api/collaboration',self.b,{**payload,'active':None})['body']['checking'],{})
    def test_routes(self):
        for path in ('/later','/my-reports','/collaboration.js','/api/expertise'):
            self.assertEqual(self.call(path,self.a)['status'],200)

if __name__=='__main__':unittest.main()
