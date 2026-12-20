# SPDX-License-Identifier: AGPL-3.0-or-later
import io,json,tempfile,unittest,time
from urllib.parse import urlsplit,parse_qs,urlencode
from pathlib import Path
from app import DEMO
from server import Web, SnapshotService, FIELDS, validate_presets
from server_store import CentralStore, MariaConnection
from sync_queue import synchronize

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=CentralStore(Path(self.tmp.name)/'test.sqlite3');self.db.publish(DEMO,{p['stable']:p['length']-1 for p in DEMO})
        def oauth(path,form=None,token=None):
            if path=='access_token':return {'access_token':form['code']}
            return {'username':token,'sub':{'A':1,'B':2,'C':3}[token]}
        self.web=Web(self.db,'https://test.toolforge.org','id','secret',['A','B'],oauth,lambda n:True)
    def tearDown(self):self.tmp.cleanup()
    def call(self,path,method='GET',cookie='',token='',obj=None,origin='https://test.toolforge.org'):
        u=urlsplit(path);body=json.dumps(obj).encode() if obj is not None else b'';h={}
        env={'PATH_INFO':u.path,'QUERY_STRING':u.query,'REQUEST_METHOD':method,'HTTP_COOKIE':cookie,'HTTP_ORIGIN':origin,'HTTP_X_WIKIREVIEW_TOKEN':token,'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(body)),'wsgi.input':io.BytesIO(body)}
        def start(s,headers):h.update(status=int(s.split()[0]),headers=dict(headers))
        raw=b''.join(self.web(env,start));h['body']=json.loads(raw) if raw and h['headers']['Content-Type'].startswith('application/json') else raw;return h
    def login(self,name):
        r=self.call('/login');cookie=r['headers']['Set-Cookie'].split(';')[0];state=parse_qs(urlsplit(r['headers']['Location']).query)['state'][0]
        cb=self.call('/oauth/callback?'+urlencode({'state':state,'code':name}),cookie=cookie)
        self.assertEqual(cb['status'],303);self.assertNotEqual(cookie,cb['headers']['Set-Cookie'].split(';')[0]);self.assertIn('Secure',cb['headers']['Set-Cookie']);self.assertIn('HttpOnly',cb['headers']['Set-Cookie']);cookie=cb['headers']['Set-Cookie'].split(';')[0];return cookie,self.call('/api/config',cookie=cookie)['body']['token']
    def test_auth_required(self):
        self.assertEqual(self.call('/api/pages')['status'],401);self.assertIn(b'Zaloguj',self.call('/')['body'])
    def test_state_required(self):
        r=self.call('/login');cookie=r['headers']['Set-Cookie'].split(';')[0];self.assertEqual(self.call('/oauth/callback?state=bad&code=A',cookie=cookie)['status'],400)
    def test_pilot_restriction(self):
        r=self.call('/login');cookie=r['headers']['Set-Cookie'].split(';')[0];state=parse_qs(urlsplit(r['headers']['Location']).query)['state'][0];self.assertEqual(self.call('/oauth/callback?'+urlencode({'state':state,'code':'C'}),cookie=cookie)['status'],403)
    def test_csrf_and_origin(self):
        c,t=self.login('A');self.assertEqual(self.call('/api/action','POST',c,'wrong',{})['status'],403);self.assertEqual(self.call('/api/action','POST',c,t,{},'https://evil.example')['status'],403)
    def test_no_impersonation_and_no_wiki_edits(self):
        c,t=self.login('A');p=DEMO[0];payload={**{k:p[k] for k in ('pageid','rev','stable')},'action':'report','actor':'B','reason':'technical'}
        self.assertEqual(self.call('/api/action','POST',c,t,payload)['status'],200);self.assertEqual(self.db.reports()[0]['actor'],'A');payload['action']='accept';self.assertEqual(self.call('/api/action','POST',c,t,payload)['status'],403)
    def test_removed_actions(self):
        c,t=self.login('A');p=DEMO[0];key={k:p[k] for k in ('pageid','rev','stable')}
        self.assertEqual(self.call('/api/claims',cookie=c)['status'],404)
        self.assertNotIn('claim',self.call('/api/pages',cookie=c)['body']['pages'][0])
        for act in ('claim','release_claim','obsolete'):
            self.assertEqual(self.call('/api/action','POST',c,t,{**key,'action':act})['status'],403)
    def test_skip_shared_and_anonymous(self):
        a,ta=self.login('A');b,tb=self.login('B');p=DEMO[0];payload={**{k:p[k] for k in ('pageid','rev','stable')},'action':'skip'}
        r=self.call('/api/action','POST',a,ta,payload);self.assertEqual(r['status'],200);self.assertEqual(self.call('/api/action','POST',a,ta,payload)['status'],400)
        pages=self.call('/api/pages?actor=A&limit=1',cookie=b)['body'];self.assertEqual(len(pages['pages']),len(DEMO));self.assertEqual(pages['pages'][0]['skip_count'],1)
        undo={**payload,'action':'undo_skip','undo_token':r['body']['undo_token']};self.assertEqual(self.call('/api/action','POST',b,tb,undo)['status'],400);self.assertEqual(self.call('/api/action','POST',a,ta,undo)['status'],200)
    def test_private_queues_and_conflict(self):
        a,ta=self.login('A');b,tb=self.login('B');settings={k:('0' if k in ('depth','min_age','min_skips') else '') for k in FIELDS};items=[{'name':'Kolej','settings':settings}];payload={'version':0,'items':items}
        self.assertEqual(self.call('/api/presets','POST',a,ta,payload)['status'],200);self.assertEqual(self.call('/api/presets?uid=1',cookie=b)['body']['items'],[]);self.assertEqual(self.call('/api/presets','POST',a,ta,payload)['status'],400);self.assertEqual(self.call('/api/presets',cookie=a)['body']['items'],items)
    def test_logout(self):
        c,t=self.login('A');self.assertEqual(self.call('/api/logout','POST',c,t)['status'],200);self.assertEqual(self.call('/api/pages',cookie=c)['status'],401)
    def test_snapshot_never_fetched_in_web(self):
        c,t=self.login('A');r=self.call('/api/pages?refresh=1&limit=1',cookie=c);self.assertEqual(r['status'],200);self.assertTrue(r['body']['full_queue'])
    def test_failed_sync_keeps_snapshot(self):
        old=self.db.snapshot();
        def fail(q):raise OSError('reset')
        with self.assertRaises(OSError):synchronize(self.db,fail)
        self.assertEqual(self.db.snapshot(),old)
    def test_successful_empty_snapshot(self):
        synchronize(self.db,lambda q:{'query':{'pages':[]}});self.assertEqual(self.db.snapshot()[1]['pages'],[])
    def test_no_snapshot(self):
        with self.db.db() as c:c.execute('DELETE FROM queue_snapshot')
        with self.assertRaises(ValueError):SnapshotService(self.db).load()
    def test_rights_rechecked(self):
        c,t=self.login('A');
        with self.db.db() as conn:conn.execute('UPDATE wr_sessions SET checked=?',(time.time()-301,))
        self.web.editor=lambda n:False;self.assertFalse(self.call('/api/config',cookie=c)['body']['can_review']);self.assertEqual(self.call('/api/action','POST',c,t,{'action':'report'})['status'],403)
    def test_read_only_account(self):
        self.web.editor=lambda n:n=='A'
        c,t=self.login('B');self.assertFalse(self.call('/api/config',cookie=c)['body']['can_review'])
        self.assertEqual(self.call('/api/pages',cookie=c)['status'],200)
        self.assertEqual(self.call('/api/presets','POST',c,t,{'version':0,'items':[]})['status'],200)
        for action in ('report','confirm','confirm_unable','unconfirm','withdraw','resolve','note','skip','undo_skip','follow','accept','revert'):
            self.assertEqual(self.call('/api/action','POST',c,t,{'action':action,'actor':'A'})['status'],403)
        self.assertEqual(self.db.reports(),[])
    def test_rights_removed_before_write(self):
        c,t=self.login('A');self.web.editor=lambda n:False
        self.assertEqual(self.call('/api/action','POST',c,t,{'action':'report'})['status'],403)
    def test_preset_validation(self):
        with self.assertRaises(ValueError):validate_presets([{'name':'x','settings':{'depth':'999'}}])

if __name__=='__main__':unittest.main()
