# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline end-to-end HTTP transport smoke test; python tools/test_http_0319.py.
Uses temp demo database and loopback port, never writes Wikipedia.
"""
from pathlib import Path
import sys,tempfile,threading,json
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store,Service,handler,ThreadingHTTPServer
with tempfile.TemporaryDirectory() as tmp:
    service=Service(Store(str(Path(tmp)/'demo.sqlite3')),True)
    http=ThreadingHTTPServer(('127.0.0.1',0),handler(service))
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    base='http://127.0.0.1:'+str(http.server_port)
    opener=build_opener(ProxyHandler({}))
    def get(path,params=None):
        with opener.open(base+path+('?' + urlencode(params) if params else ''),timeout=10) as r:
            return json.load(r) if r.headers.get('Content-Type','').startswith('application/json') else r.read().decode()
    def post(path,payload):
        with opener.open(Request(base+path,data=json.dumps(payload).encode(),
            headers={'Content-Type':'application/json','X-WikiReview-Token':token}),timeout=10) as r:return json.load(r)
    try:
        token=get('/api/config')['token']
        for route in ['/', '/later','/my-reports','/new','/stats','/about','/privacy','/privacy.js','/technical','/technical.js','/collaboration.js','/app.js','/style.css']:
            assert get(route),route
        a='Redaktor A';b='Redaktor B';page=get('/api/pages',{'actor':a})['pages'][0];key={k:page[k] for k in ('pageid','rev','stable')}
        request=lambda action,actor,**more:post('/api/collaboration',{'action':action,'actor':actor,**more})
        assert request('presence',a,tab='tab-aaaaaaa',active=list(key.values()),visible=[page['pageid']])['shared']
        assert request('presence',b,tab='tab-bbbbbbb',active=None,visible=[page['pageid']])['checking'][str(page['pageid'])][0]['name']==a
        assert request('later',a,**key,enabled=True)['saved']
        assert get('/api/pages',{'my_later':'1','actor':a})['total']==1
        assert get('/api/pages',{'my_later':'1','actor':b})['total']==0
        rid=post('/api/action',{'action':'report','actor':a,**key,'reason':'technical'})['id']
        assert get('/api/my-reports',{'actor':a})['items'][0]['id']==rid
        assert get('/api/my-reports',{'actor':b})['total']==0
        assert request('expertise',b,topics=['transport'])['topics']==['transport']
        assert any(u['name']==b and u['topics']==['Transport'] for u in get('/api/help-users',{'actor':a,'report':rid})['users'])
        assert get('/api/structure',key)['status'] in ('complete','partial')
        post('/api/action',{'action':'help_invite','actor':a,'id':rid,'recipient':'local-b'})
        assert get('/api/my-reports',{'actor':a,'tab':'sent'})['total']==1
        assert get('/api/config')['public_help_notes']
        assert get('/api/backup-status')['configured'] in (True,False)
        post('/api/action',{'action':'resolve','actor':b,'id':rid})
        assert get('/api/my-reports',{'actor':a,'tab':'sent'})['total']==0
        assert get('/api/my-reports',{'actor':a,'status':'resolved'})['total']==1
        assert request('later',a,pageid=page['pageid'],enabled=False)['count']==0
        print('HTTP smoke: wszystkie scenariusze przeszły.')
    finally:http.shutdown();http.server_close();thread.join()
