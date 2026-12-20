# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release regressions: durable auth, personal ordering, categories and shared metadata."""
import io,json,tempfile,time,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs,urlencode
from app import DEMO
from server import Web,SnapshotService
from server_store import CentralStore
from sessions_wr import digest
import collaboration_wr as collab
import queue_signals_wr as sig
from sync_queue import synchronize
from backup_wr import TABLES

class Pilot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=CentralStore(Path(self.tmp.name)/'test.sqlite3')
        self.store.publish(DEMO,{p['stable']:p['length']-1 for p in DEMO})
        self.restart()
    def tearDown(self):self.tmp.cleanup()
    def restart(self):
        def oauth(path,form=None,token=None):
            if path=='access_token':return {'access_token':form['code']}
            return {'username':token,'sub':{'A':1,'B':2}[token]}
        self.web=Web(CentralStore(self.store.path),'https://test.toolforge.org','id','secret',['A','B'],oauth,lambda n:True)
    def call(self,path,method='GET',cookie='',token='',obj=None):
        u=urlsplit(path);body=json.dumps(obj).encode() if obj is not None else b'';h={}
        env={'PATH_INFO':u.path,'QUERY_STRING':u.query,'REQUEST_METHOD':method,'HTTP_COOKIE':cookie,'HTTP_ORIGIN':'https://test.toolforge.org','HTTP_X_WIKIREVIEW_TOKEN':token,'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(body)),'wsgi.input':io.BytesIO(body)}
        def start(s,headers):h.update(status=int(s.split()[0]),headers=dict(headers))
        raw=b''.join(self.web(env,start));h['body']=json.loads(raw) if raw and h['headers']['Content-Type'].startswith('application/json') else raw;return h
    def begin(self):
        r=self.call('/login');cookie=r['headers']['Set-Cookie'].split(';')[0];state=parse_qs(urlsplit(r['headers']['Location']).query)['state'][0]
        return cookie,state
    def finish(self,cookie,state,name):
        return self.call('/oauth/callback?'+urlencode({'state':state,'code':name}),cookie=cookie)
    def login(self,name='A'):
        c,s=self.begin();r=self.finish(c,s,name);self.assertEqual(r['status'],303)
        c=r['headers']['Set-Cookie'].split(';')[0];cfg=self.call('/api/config',cookie=c)['body'];self.assertIs(cfg['can_review'],True)
        return c,cfg['token']
    def test_oauth_restart_replay_cookie_hash_and_session_expiry(self):
        c,s=self.begin();raw=c.split('=',1)[1]
        with self.store.db() as conn:r=dict(conn.execute('SELECT * FROM wr_sessions').fetchone())
        self.assertEqual(r['sid'],digest(raw));self.assertEqual(r['state_hash'],digest(s));self.assertNotIn(raw,str(r));self.assertNotIn(s,str(r))
        self.restart();reply=self.finish(c,s,'A');self.assertEqual(reply['status'],303)
        self.assertEqual(self.finish(c,s,'A')['status'],400)
        auth=reply['headers']['Set-Cookie'].split(';')[0];self.restart()
        self.assertEqual(self.call('/api/config',cookie=auth)['status'],200)
        with self.store.db() as conn:conn.execute('UPDATE wr_sessions SET expires=?',(time.time()-1,))
        self.assertEqual(self.call('/api/config',cookie=auth)['status'],401)
    def test_skip_remains_private_and_last_after_restart(self):
        a,token=self.login();b,_=self.login('B');p=DEMO[0];payload={**{k:p[k] for k in ('pageid','rev','stable')},'action':'skip'}
        self.assertEqual(self.call('/api/action','POST',a,token,payload)['status'],200)
        self.restart();ra=self.call('/api/pages?page=1&sort=old',cookie=a)['body']['pages'];rb=self.call('/api/pages?page=1&sort=old',cookie=b)['body']['pages']
        self.assertEqual(ra[-1]['pageid'],p['pageid']);self.assertTrue(ra[-1]['personal_skipped']);self.assertEqual(rb[0]['pageid'],p['pageid']);self.assertFalse(rb[0]['personal_skipped'])
        self.assertEqual(self.call('/api/action','POST',a,token,payload)['status'],400)
        self.assertEqual(self.call('/api/action','POST',a,token,{**payload,'action':'undo_skip','undo_token':'session'})['status'],200)
        self.assertEqual(self.store.skip_counts(),{})
        self.assertEqual(self.call('/api/logout','POST',a,token)['status'],200)
        self.restart();self.assertEqual(self.call('/api/config',cookie=a)['status'],401)
    def test_no_session_bearer_in_backup(self):
        for table in ('wr_sessions','wr_session_skips','wr_queue_signals'):
            self.assertNotIn(table,TABLES)
    def test_specializations_unlimited_and_exact(self):
        a,token=self.login();b,tb=self.login('B')
        for i in range(24):
            x=self.call('/api/collaboration','POST',b,tb,{'action':'expertise_category','category':'Kategoria:Kategoria '+str(i),'enabled':True})
            self.assertEqual(x['status'],200,x)
        category=DEMO[0]['categories'][0]
        self.assertEqual(self.call('/api/collaboration','POST',b,tb,{'action':'expertise_category','category':category,'enabled':True})['status'],200)
        self.assertEqual(len(collab.expertise_categories(self.store,'2')),25)
        self.assertEqual(len(self.call('/api/expertise',cookie=a)['body']['categories']),0)
        rows=collab.suggested_users(self.store,'1',categories=[category])
        self.assertIn(category.removeprefix('Kategoria:'),rows[0]['matches'])
    def test_catalog_pagination_and_subcategories(self):
        calls=[]
        def fetch(q):
            calls.append(q)
            if q['list']=='allcategories':return {'query':{'allcategories':[{'category':'Historia'},{'*':'Historie'}]},'continue':{'accontinue':'Historie'}}
            return {'query':{'categorymembers':[{'title':'Kategoria:Historia Polski'}]}}
        with patch('app.api',side_effect=fetch):
            a,_=self.login()
            result=self.call('/api/expertise-categories?prefix=Hist&cursor=Hist',cookie=a)['body']
            self.assertEqual(result['categories'],['Kategoria:Historia','Kategoria:Historie']);self.assertEqual(result['next'],'Historie')
            self.assertEqual(self.call('/api/expertise-categories?'+urlencode({'parent':'Kategoria:Historia'}),cookie=a)['body']['categories'],['Kategoria:Historia Polski'])
        self.assertEqual(calls[0]['accontinue'],'Hist')
    def test_shared_tag_filter_no_wiki_requests_and_partial(self):
        p=DEMO[0];sig.save(self.store,p,'tags',['newcomer task'])
        a,_=self.login()
        with patch('app.api',side_effect=AssertionError('No web-time API calls')):
            r=self.call('/api/pages?'+urlencode({'tags':'["newcomer task"]'}),cookie=a)['body']
            self.assertEqual([x['pageid'] for x in r['pages']],[p['pageid']]);self.assertTrue(r['signals_partial'])
            progress=self.call('/api/sync-progress',cookie=a)['body']
            self.assertEqual(progress['signals']['tags'],1)
        for p2 in DEMO[1:]:sig.save(self.store,p2,'tags',[])
        self.restart()
        with patch('app.api',side_effect=AssertionError('No web-time API calls')):
            r=self.call('/api/pages?'+urlencode({'tags':'["newcomer task"]'}),cookie=a)['body']
            self.assertFalse(r['signals_partial']);self.assertEqual(r['total'],1)
        p2={**p,'rev':999999};self.store.publish([p2],{})
        self.restart()
        r=self.call('/api/pages?'+urlencode({'tags':'["newcomer task"]'}),cookie=a)['body']
        self.assertTrue(r['signals_partial']);self.assertEqual(r['total'],0)
    def test_scope_progress_privacy_and_resume(self):
        p=DEMO[0];self.store.publish([p],{p['stable']:10});calls=[]
        def fetch(q):
            calls.append(q)
            if 'rvstartid' in q:
                return {'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':p['rev'],'parentid':p['stable'],'tags':['newcomer task']},{'revid':p['stable'],'parentid':0,'tags':['stable-only']}]}]}}
            return {'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':p['rev'],'timestamp':datetime.now(timezone.utc).isoformat(),'tags':['mw-undo'],'comment':'wandaliźm secret text','user':'secret author'}]}]}}
        self.assertTrue(sig.work(self.store,fetch,seconds=60,max_requests=1,use_replica=False))
        self.assertEqual(sig.progress(self.store,[p])['tags'],1);self.assertEqual(sig.progress(self.store,[p])['history'],0)
        self.assertTrue(sig.work(self.store,fetch,seconds=60,max_requests=2,use_replica=False))
        self.assertEqual(len(calls),2);self.assertEqual(sig.progress(self.store,[p])['history'],1)
        rows=sig.records(self.store);self.assertNotIn('secret',str(rows));self.assertNotIn('stable-only',str(rows))
    def test_replica_exact_chain_and_lag(self):
        p=DEMO[0];p2=DEMO[1]
        class Cursor:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def execute(self,sql,ids):self.ids=ids
            def fetchall(self):
                rows={p['rev']:{'rev_id':p['rev'],'rev_parent_id':p['stable'],'rev_page':p['pageid'],'rev_deleted':0,'ctd_name':b'newcomer task'},p['stable']:{'rev_id':p['stable'],'rev_parent_id':0,'rev_page':p['pageid'],'rev_deleted':0,'ctd_name':b'old-tag'}}
                return [rows[x] for x in self.ids if x in rows]
        class Conn:
            def cursor(self):return Cursor()
        self.assertEqual(sig.replica_tags(Conn(),[p,p2]),{sig.key(p):['newcomer task']})
    def test_failed_sync_reports_status_without_replacing_queue(self):
        before=self.store.snapshot()
        with self.assertRaises(OSError):synchronize(self.store,lambda q:(_ for _ in ()).throw(OSError('offline')))
        self.assertEqual(before,self.store.snapshot());self.assertEqual(sig.get_status(self.store,'queue-progress')['state'],'error')

if __name__=='__main__':unittest.main()
