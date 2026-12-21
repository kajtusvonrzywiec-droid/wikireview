# SPDX-License-Identifier: AGPL-3.0-or-later
"""WSGI pilot: read-only Wikimedia API + authenticated WikiReview actions."""
import os, json, time, secrets, hmac, html, threading, sys, base64, re
import help_wr
import draft_wr
import collaboration_wr as collab
from http.cookies import SimpleCookie
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from pathlib import Path
from app import Service, api, REASONS, REVERT_REASONS, ROOT, filter_reasons
from server_store import CentralStore
from sessions_wr import Sessions
from signals_wr import QUALITY,HISTORY,tag_filter
from similarity_wr import FILTERS as SIMILARITY_FILTERS
from new_wr import FILTERS as NEW_HISTORY_FILTERS

OAUTH='https://meta.wikimedia.org/w/rest.php/oauth2/'
OAUTH_PROFILE='https://pl.wikipedia.org/w/rest.php/oauth2/resource/profile'
OAUTH_SCOPE='basic'
FIELDS=('search','category','exclude','depth','reason','min_age','size','min_skips','status','tags','quality','history','similarity','new_history')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def oauth_json(path,form=None,token=None):
    headers={'User-Agent':'WikiReviewPL/0.4.1 ('+os.environ.get('WIKIREVIEW_CONTACT','local test')+')','Accept':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    data=urlencode(form).encode() if form is not None else None
    if data is not None:headers['Content-Type']='application/x-www-form-urlencoded'
    url=OAUTH_PROFILE if path=='resource/profile' else OAUTH+path
    with build_opener(NoRedirect()).open(Request(url,data=data,headers=headers),timeout=20) as res:return json.load(res)

def oauth_provider_code(obj):
    """Only public, machine-readable protocol/message keys; no free text."""
    if not isinstance(obj, dict):
        return 'unavailable'
    candidates = [obj.get(k) for k in ('errorKey', 'error', 'code')]
    error = obj.get('error')
    if isinstance(error, dict):
        candidates += [error.get(k) for k in ('errorKey', 'code', 'error')]
    errors = obj.get('errors')
    if isinstance(errors, list):
        for item in errors[:3]:
            if isinstance(item, dict):
                candidates += [item.get(k) for k in ('errorKey', 'code')]
    public_codes = {'access_denied','invalid_token','invalid_client','invalid_grant',
                    'invalid_scope','insufficient_scope','invalid_request',
                    'unsupported_grant_type','unauthorized_client','server_error',
                    'temporarily_unavailable','forbidden','permission-denied',
                    'readapidenied','notloggedin','badtoken','parameter-validation-failed'}
    for code in candidates:
        if isinstance(code,str) and len(code)<=80:
            if code in public_codes or re.fullmatch(r'(?:rest|mwoauth|mwoauthserver|oauth)-[a-z]+(?:-[a-z]+){0,8}',code):
                return code
    return 'unrecognized' if any(v is not None for v in candidates) else 'absent'


def oauth_request_hint(exc):
    """A Wikimedia response request ID for support, never an auth header."""
    try:
        if not exc.headers:
            return 'absent'
        value = exc.headers.get('X-Request-Id','').strip()
        if re.fullmatch(r'[0-9a-fA-F]{16,32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',value):
            return value
        return 'unrecognized' if value else 'absent'
    except Exception:
        return 'unavailable'


def oauth_http_reason(exc):
    """Classify a bounded error; never emit body, user details or credentials."""
    fields = ['trace=v6', 'request_id='+oauth_request_hint(exc)]
    try:
        body = exc.read(16384)
        if not body:
            return ['format=empty', 'reason=unknown', *fields]
        raw = body.decode('utf-8', errors='replace')
        fmt = 'text'
        obj = None
        try:
            obj = json.loads(raw)
            fmt = 'json'
        except (ValueError, TypeError):
            if '<html' in raw.lower() or '<!doctype html' in raw.lower():
                fmt = 'html'
        if isinstance(obj,dict):
            keys = ('errorKey','error','code','errors','httpCode','httpReason',
                    'messageTranslations','message','detail','title','status','hint','error_description')
            fields += ['provider_code='+oauth_provider_code(obj),
                       'json_fields='+(','.join(k for k in keys if k in obj) or 'other')]
            if obj.get('httpReason') == 'Forbidden':
                fields.append('http_reason=Forbidden')
        auth = (exc.headers.get('WWW-Authenticate', '') if exc.headers else '').lower()
        clues = raw.lower() + ' ' + auth
        patterns = (
            ('wrong-wiki', ('mwoauth-invalid-authorization-wrong-wiki',)),
            ('invalid-client', ('client represented by given access token is invalid', 'invalid_client')),
            ('invalid-user', ('user represented by given access token is invalid','mwoauth-invalid-authorization-invalid-user','user that does not exist here')),
            ('invalid-subject-scope', ('invalid subject scope',)),
            ('not-approved', ('not yet approved','not approved','pending approval','no approved grant','user did not approve')),
            ('insufficient-scope', ('insufficient_scope','insufficient scope','does not have the required scope')),
            ('read-denied', ('rest-read-denied','readapidenied')),
            ('permission-denied', ('rest-permission-denied','permission-denied')),
            ('revoked-token', ('access token has been revoked','token has been revoked')),
            ('invalid-token', ('invalid_token','invalid access token','access token could not be verified','jwt is expired','jwt issuer is not configured')),
            ('invalid-grant', ('invalid_grant',)),
            ('missing-authorization', ('authorization header is missing','missing authorization header','missing bearer token','missing \"authorization\" header')),
            ('user-agent', ('user-agent policy','user agent policy','user-agent is required','please provide a user-agent')),
            ('access-denied', ('access_denied','access denied','access to this resource is denied')),
            ('blocked', ('has been blocked','account is blocked','ip address is blocked')),
            ('rate-limited', ('rate limit','too many requests')),
            ('forbidden', ('forbidden',)),
        )
        reason = next((name for name, needles in patterns if any(needle in clues for needle in needles)), 'unknown')
        return ['format='+fmt, 'reason='+reason, *fields]
    except Exception:
        return ['format=unavailable', 'reason=unknown', *fields]


def oauth_scope_hint(token):
    """Report only a fixed scope label from an unverified JWT, for diagnostics.
    This must never be used for authorization or profile identity.
    """
    try:
        if not isinstance(token, str) or len(token)>32768:
            return 'unknown'
        parts=token.split('.')
        if len(parts)!=3:
            return 'unknown'
        segment=parts[1]
        if len(segment)>16384:
            return 'unknown'
        claims=json.loads(base64.urlsafe_b64decode(segment+'='*(-len(segment)%4)))
        scopes=claims.get('scopes', claims.get('scope'))
        if isinstance(scopes,str):
            scopes=scopes.split()
        if not isinstance(scopes,list) or not all(isinstance(v,str) for v in scopes):
            return 'unknown'
        if not scopes:
            return 'empty'
        if set(scopes) in ({'mwoauth-authonly'},{'authonly'}):
            return 'authonly'
        if set(scopes) in ({'basic'},{'useoauth'}):
            return 'basic'
        return 'other'
    except Exception:
        return 'unknown'


def oauth_diagnostic(stage, exc, token=None):
    """Emit a fixed stage, exception type, numeric codes and fixed reason labels.
    Never log exception messages, URLs, user names, tokens or response bodies.
    """
    fields = ['WikiReview OAuth diagnostic', 'stage='+stage, 'error='+type(exc).__name__]
    if isinstance(exc, HTTPError):
        fields.append('http='+str(int(exc.code)))
        if stage in ('token-exchange', 'profile-fetch'):
            fields.extend(oauth_http_reason(exc))
            if stage == 'profile-fetch':
                fields.append('token_scope='+oauth_scope_hint(token))
    elif isinstance(exc, URLError):
        fields.append('network='+type(exc.reason).__name__)
        errno = getattr(exc.reason, 'errno', None)
        if type(errno) is int:
            fields.append('errno='+str(errno))
    elif stage == 'account-registration' and exc.args and type(exc.args[0]) is int:
        fields.append('db_code='+str(exc.args[0]))
    print(' '.join(fields), file=sys.stderr, flush=True)

def check_editor(name):
    users=api({'list':'users','ususers':name,'usprop':'rights|blockinfo'}).get('query',{}).get('users',[])
    return len(users)==1 and users[0].get('name')==name and 'review' in users[0].get('rights',[]) and not any(k in users[0] for k in ('blockedby','blockid','blockedbyid','blockexpiry','missing','invalid'))

class SnapshotService(Service):
    central=True
    def load(self,limit=None,refresh=False):
        with self.load_lock:
            if self.cache_at and self.store.snapshot_stamp()==self.cache_at:return self.pages
            record=self.store.snapshot()
            if record is None:raise ValueError('Pierwsza synchronizacja kolejki jeszcze się nie zakończyła. Odśwież później.')
            stamp,payload=record
            if stamp!=self.cache_at:
                self.pages=payload['pages'];self.new_available='new_pages' in payload.get('sync',{});self.new_pages=payload.get('sync',{}).get('new_pages',[]);self.new_cache_at=stamp;self.sizes={int(k):v for k,v in payload['sizes'].items()};self.cache_at=stamp;self.limit=None
                self.retain_keys({(p['pageid'],p['rev'],p['stable']) for p in self.pages+self.new_pages},set(payload.get('sync',{}).get('invalidate',[])))
            return self.pages
    def shared_signals(self):
        # Shared in-process read-through snapshot: one bulk ToolsDB read per 15 seconds,
        # not thousands of lookups or one complete read per individual editor.
        from queue_signals_wr import records,current_rows
        with self.signal_lock:
            cache=getattr(self,'queue_signals_cache',None)
            if cache and cache[0]==self.cache_at and time.monotonic()-cache[1]<15:return cache[2]
            value=current_rows(self.pages,records(self.store))
            self.queue_signals_cache=(self.cache_at,time.monotonic(),value)
            return value
    def sizes_for(self,pages):
        # Never download all historical revisions in a web request.
        if any(p['stable'] not in self.sizes for p in pages):raise ValueError('Niekompletne dane rozmiarów; filtr dostępny po kolejnej synchronizacji.')

def validate_presets(items):
    if not isinstance(items,list) or len(items)>30:raise ValueError('Maksymalnie 30 kolejek.')
    names=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!= {'name','settings'}:raise ValueError('Niepoprawna kolejka.')
        name=item['name'];s=item['settings']
        if not isinstance(name,str) or not name.strip() or len(name)>80 or name in names:raise ValueError('Niepoprawna nazwa kolejki.')
        names.add(name)
        if not isinstance(s,dict) or not set(s).issubset(FIELDS) or not set(FIELDS[:9]).issubset(s) or any(not isinstance(v,str) or len(v)>255 for v in s.values()):raise ValueError('Niepoprawne kryterium.')
        if s['depth'] not in ('0','1','2','3') or s['size'] not in ('','100','500','1000plus') or s['status'] not in ('','none','reported','confirmed','unable'):raise ValueError('Niepoprawny filtr.')
        filter_reasons(s['reason']);tag_filter(s.get('tags',''))
        if s.get('quality','') not in QUALITY or s.get('history','') not in HISTORY or s.get('similarity','') not in SIMILARITY_FILTERS or s.get('new_history','') not in NEW_HISTORY_FILTERS:raise ValueError('Niepoprawny filtr.')
        if any(not s[k].isdigit() or int(s[k])>100000 for k in ('min_age','min_skips')):raise ValueError('Niepoprawna liczba.')
    return items

class Web:
    def __init__(self,store,origin,client_id,client_secret,allowlist,profile=oauth_json,editor=check_editor):
        u=urlsplit(origin)
        if u.scheme!='https' or not u.hostname or u.path or u.query or u.fragment or u.username:raise ValueError('WR_ORIGIN musi być dokładnym adresem HTTPS bez końcowego ukośnika.')
        if not client_id or not client_secret or not allowlist:raise ValueError('Wymagane OAuth i lista dopuszczonych kont pilotażu.')
        self.store=store; self.service=SnapshotService(store);self.origin=origin;self.client_id=client_id;self.client_secret=client_secret;self.allowlist=set(allowlist);self.profile=profile;self.editor=editor
        self.public_help_notes=os.environ.get('WR_PUBLIC_HELP_NOTES')=='1';self.backup_admins=set(os.environ.get('WR_TECH_ADMINS','').split('|'))&self.allowlist;self.sessions=Sessions(store);self.lock=threading.RLock();self.write_lock=threading.Lock()
    def cookie(self,sid):return 'wr_session='+sid+'; Path=/; Secure; HttpOnly; SameSite=Lax'+('' if sid else '; Max-Age=0')
    def __call__(self,e,start):
        path=e.get('PATH_INFO',''); method=e.get('REQUEST_METHOD','GET');q=parse_qs(e.get('QUERY_STRING',''));extra=[]
        oauth_stage='callback-start'
        token=None
        def reply(body,status='200 OK',typ='application/json; charset=utf-8'):
            if isinstance(body,dict):body=json.dumps(body,ensure_ascii=False).encode()
            if isinstance(body,str):body=body.encode()
            start(status,[('Content-Type',typ),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https://upload.wikimedia.org; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),*extra]);return [body]
        def redirect(url):extra.append(('Location',url));return reply(b'','303 See Other')
        def fail(msg,status='400 Bad Request'):return reply({'error':msg},status)
        def read():
            if e.get('CONTENT_TYPE','').split(';')[0]!='application/json':raise ValueError('Wymagany JSON.')
            n=int(e.get('CONTENT_LENGTH') or 0)
            if not 0<n<=100000:raise ValueError('Nieprawidłowy rozmiar.')
            obj=json.loads(e['wsgi.input'].read(n))
            if not isinstance(obj,dict):raise ValueError('Wymagany obiekt JSON.')
            return obj
        try:
            c=SimpleCookie();c.load(e.get('HTTP_COOKIE',''));sid=c['wr_session'].value if 'wr_session' in c else ''
            t=time.time()
            session=self.sessions.get(sid,t)
            if session and session['name'] not in self.allowlist:
                self.sessions.delete(sid);session=None
            if method=='GET' and path=='/healthz':return reply({'ok':True})
            if method=='GET' and path=='/login':
                state,new=self.sessions.start(sid,t)
                extra.append(('Set-Cookie',self.cookie(new)))
                return redirect(OAUTH+'authorize?'+urlencode({'response_type':'code','client_id':self.client_id,'redirect_uri':self.origin+'/oauth/callback','state':state,'scope':OAUTH_SCOPE}))
            if method=='GET' and path=='/oauth/callback':
                if not self.sessions.consume(sid,q.get('state',[''])[0],t):return fail('Nieprawidłowy lub wygasły stan OAuth. Zacznij logowanie ponownie.')
                code=q.get('code',[''])[0]
                if not code:return fail('Logowanie anulowano.')
                oauth_stage='token-exchange'
                token=self.profile('access_token',form={'grant_type':'authorization_code','code':code,'client_id':self.client_id,'client_secret':self.client_secret,'redirect_uri':self.origin+'/oauth/callback'})['access_token']
                oauth_stage='profile-fetch'
                identity=self.profile('resource/profile',token=token)
                oauth_stage='identity-validation'
                name=identity['username'];uid=int(identity['sub'])
                if uid<=0 or not isinstance(name,str) or not 0<len(name)<=80 or name not in self.allowlist:return fail('Konto nie jest dopuszczone do pilotażu.','403 Forbidden')
                oauth_stage='editor-check'
                is_editor=bool(self.editor(name))
                oauth_stage='account-registration'
                help_wr.register(self.store,uid,name,is_editor)
                oauth_stage='session-create'
                new=self.sessions.create(uid,name,is_editor,time.time())
                extra.append(('Set-Cookie',self.cookie(new)));return redirect('/')
            if not session or 'uid' not in session:
                if path in ('/','/my-help','/new','/later','/my-reports') and method=='GET':return reply('<!doctype html><html lang="pl"><meta charset="utf-8"><title>WikiReview PL</title><link rel="stylesheet" href="/style.css"><meta name="viewport" content="width=device-width, initial-scale=1"><main class="welcome"><strong>WikiReview PL · Pilotaż</strong><h1>Sprawdzaj zmiany razem z innymi redaktorami</h1><p>Znajdź edycje ze swojej dziedziny, zaznacz, co wymaga sprawdzenia, i poproś o drugą opinię.</p><p><a class="login-button" href="/login">Zaloguj przez Wikimedia</a></p><p>Pilotaż jest dostępny dla zaproszonych osób. Tylko redaktorzy mogą obsługiwać zgłoszenia. WikiReview nie edytuje Wikipedii.</p><hr><small>Wersja 0.4.1</small><p><a href="/privacy">Prywatność</a> · <a href="/about">O WikiReview</a> · <a href="https://wikitech.wikimedia.org/wiki/Wikitech:Cloud_Services_End_User_Terms_of_use">Warunki Wikimedia Cloud Services</a></p></main>',typ='text/html; charset=utf-8')
                if path not in ('/style.css','/privacy','/privacy.js','/about','/about.js'):return fail('Zaloguj się przez Wikimedia.','401 Unauthorized')
            if method=='GET' and path=='/about':
                html=(ROOT/'templates/about.html').read_text(encoding='utf-8')
                if not session or 'uid' not in session:
                    html=re.sub(r'<!-- WR_AUTH_NAV_START -->.*?<!-- WR_AUTH_NAV_END -->','',html,flags=re.S)
                    html=html.replace('<!-- WR_LOGIN_NAV -->','<a href="/login">Zaloguj przez Wikimedia</a>')
                return reply(html,typ='text/html; charset=utf-8')
            if method=='GET' and path=='/about.js':return reply((ROOT/'static/about.js').read_bytes(),typ='text/javascript; charset=utf-8')
            if method=='GET' and path=='/privacy':return reply((ROOT/'templates/privacy.html').read_bytes(),typ='text/html; charset=utf-8')
            if method=='GET' and path=='/privacy.js':return reply((ROOT/'static/privacy.js').read_bytes(),typ='text/javascript; charset=utf-8')
            if method=='GET' and path=='/style.css':return reply((ROOT/'static/style.css').read_bytes(),typ='text/css; charset=utf-8')
            if not session or 'uid' not in session:return fail('Zaloguj się.','401 Unauthorized')
            name=session['name'];uid=session['uid']
            if method=='POST':
                if e.get('HTTP_ORIGIN')!=self.origin or not hmac.compare_digest(e.get('HTTP_X_WIKIREVIEW_TOKEN',''),session['csrf']):return fail('Brak autoryzacji żądania.','403 Forbidden')
                if path=='/api/logout':
                    self.sessions.delete(sid)
                    self.service.presence.clear(str(uid))
                    extra.append(('Set-Cookie',self.cookie('')));return reply({'ok':True})
            if path!='/api/help-action' and (t-session['checked']>300 or (method=='POST' and path=='/api/action')):
                is_editor=bool(self.editor(name))
                if is_editor!=session['editor']:help_wr.update_editor(self.store,uid,is_editor)
                session['editor']=is_editor;session['checked']=t;self.sessions.update_rights(sid,is_editor,t)
                if not is_editor:self.service.presence.clear(str(uid))
            if method=='POST' and path=='/api/action' and not session['editor']:
                return fail('Operacja dostępna tylko dla redaktorów.','403 Forbidden')
            if method=='GET':
                if path in ('/stats','/help'):return reply((ROOT/'templates/dashboard.html').read_bytes(),typ='text/html; charset=utf-8')
                if path=='/dashboard.js':return reply((ROOT/'static/dashboard.js').read_bytes(),typ='text/javascript; charset=utf-8')
                if path in ('/','/my-help','/new','/later','/my-reports'):return reply((ROOT/'templates/index.html').read_bytes(),typ='text/html; charset=utf-8')
                if path=='/share.js':return reply((ROOT/'static/share.js').read_bytes(),typ='text/javascript; charset=utf-8')
                if path=='/collaboration.js':return reply((ROOT/'static/collaboration.js').read_bytes(),typ='text/javascript; charset=utf-8')
                if path=='/app.js':return reply((ROOT/'static/app.js').read_bytes(),typ='text/javascript; charset=utf-8')
                if path=='/api/config':return reply({'token':session['csrf'],'public_help_notes':self.public_help_notes,'demo':False,'server':True,'actor':name,'uid':uid,'can_review':session['editor'],'technical_admin':name in self.backup_admins,'reasons':REASONS,'revert_reasons':REVERT_REASONS,'draft_quick_labels':draft_wr.QUICK_LABELS})
                if path=='/api/presets':return reply(self.store.presets(uid))
                if path=='/api/privacy-export':
                    import privacy_wr
                    extra.append(('Content-Disposition','attachment; filename="wikireview-dane.json"'))
                    return reply(privacy_wr.export_account(self.store,uid,name))
                if path=='/api/backup-status':
                    if name not in self.backup_admins:return fail('Brak uprawnień.','403 Forbidden')
                    from backup_wr import status
                    return reply(status(os.environ.get('WR_BACKUP_DIR')))
                if path=='/technical':
                    if name not in self.backup_admins:return fail('Brak uprawnień.','403 Forbidden')
                    return reply((ROOT/'templates/technical.html').read_bytes(),typ='text/html; charset=utf-8')
                if path=='/technical.js':
                    if name not in self.backup_admins:return fail('Brak uprawnień.','403 Forbidden')
                    return reply((ROOT/'static/technical.js').read_bytes(),typ='text/javascript; charset=utf-8')
                q['actor']=[name];q['limit']=['all']
                if path=='/api/dashboard':
                    from statistics_wr import dashboard
                    return reply({**dashboard(self.service,q),'my_help_count':help_wr.mine(self.store,str(uid))})
                if path=='/api/sync-progress':
                    from queue_signals_wr import get_status
                    try:pages=self.service.load()
                    except ValueError:pages=[]
                    signals=self.service.shared_signals()
                    return reply({'queue':get_status(self.store,'queue-progress'),'snapshot_at':self.service.cache_at or None,
                                  'sizes_done':sum(p['stable'] in self.service.sizes for p in pages),'sizes_total':len(pages),
                                  'signals':{'total':len(pages),'tags':len(signals['tags']),'history':sum(v.get('complete') is True for v in signals['history'].values()),'job':get_status(self.store,'signals-progress')}})
                if path=='/api/pages':
                    skipped=self.sessions.skipped(sid);q['skipped_keys']=[','.join(':'.join(map(str,k)) for k in skipped)]
                    result=self.service.get(q,help_uid=uid)
                    for p in result['pages']:p['personal_skipped']=(p['pageid'],p['rev'],p['stable']) in skipped
                    return reply(result)
                if path=='/api/help-users':
                    if not session['editor']:return fail('Operacja dostępna tylko dla redaktorów.','403 Forbidden')
                    return reply({'users':self.service.help_candidates(uid,q,self.allowlist)})
                if path=='/api/my-reports':
                    try:self.service.load()
                    except ValueError:pass # private history remains available without a snapshot
                    return reply(self.service.personal(q,uid,name))
                if path=='/api/expertise-categories':
                    if not session['editor']:return fail('Operacja dostępna tylko dla redaktorów.','403 Forbidden')
                    return reply(self.service.expertise_catalog(q))
                if path=='/api/expertise':return reply({'topics':collab.expertise(self.store,str(uid)),'catalog':{k:v[0] for k,v in collab.TOPICS.items()},'categories':collab.expertise_categories(self.store,str(uid))})
                if path=='/api/structure':self.service.load();return reply(self.service.structure(q))
                if path=='/api/report-events':return reply({'events':self.store.report_events(int(q.get('id',['0'])[0]))})
                if path=='/api/tags':return reply(self.service.tags_catalog())
                if path=='/api/deletion-form':self.service.load();return reply(self.service.deletion_form(q))
                if path=='/api/new-history':self.service.load();return reply(self.service.new_history(q))
                if path=='/api/similarity':self.service.load();return reply(self.service.similarity(q))
                if path=='/api/signals':self.service.load();return reply(self.service.signals(q))
                if path=='/api/revisions':self.service.load();return reply(self.service.revisions(q))
                if path=='/api/comparison':self.service.load();return reply(self.service.view(q))
                if path=='/api/details':self.service.load();return reply(self.service.details(q))
            if method=='POST':
                data=read()
                if path=='/api/prefetch':
                    self.service.load();return reply(self.service.prefetch(data))
                # Presence is an in-memory signal, never occupies the database write lock.
                if path=='/api/collaboration':
                    if data.get('action') in ('expertise','expertise_category'):
                        is_editor=bool(self.editor(name));session['editor']=is_editor;session['checked']=t;self.sessions.update_rights(sid,is_editor,t);help_wr.update_editor(self.store,uid,is_editor)
                    return reply(self.service.collaboration(data,uid,name,session['editor']))
                with self.write_lock:
                    if path=='/api/help-action':
                        if data.get('action') in ('help_invite','help_cancel'):
                            is_editor=bool(self.editor(name))
                            if is_editor!=session['editor']:help_wr.update_editor(self.store,uid,is_editor)
                            session['editor']=is_editor;session['checked']=t;self.sessions.update_rights(sid,is_editor,t)
                        return reply(help_wr.change(self.store,str(uid),data,session['editor'],self.allowlist,public_notes=self.public_help_notes))
                    if path=='/api/presets':return reply(self.store.save_presets(uid,data.get('version'),validate_presets(data.get('items'))))
                    if path=='/api/action':
                        action=data.get('action');data['actor']=name
                        if action not in ('report','confirm','confirm_unable','unconfirm','withdraw','resolve','note','skip','undo_skip','follow'):return fail('Operacje edycyjne nie są dostępne.','403 Forbidden')
                        self.service.load()
                        key=tuple(data.get(k) for k in ('pageid','rev','stable'))
                        if action in ('skip','undo_skip','report') and (any(type(k) is not int for k in key) or key[0]<=0 or key[1]<=0 or key[2]<0):raise ValueError('Niepoprawny identyfikator wersji.')
                        if action=='skip':
                            self.service.page_for({k:[str(v)] for k,v in zip(('pageid','rev','stable'),key)})
                            return reply(self.sessions.skip(sid,key))
                        if action=='undo_skip':return reply(self.sessions.skip(sid,key,undo=True))
                        return reply(self.service.post(data,uid))
            return fail('Nie znaleziono.','404 Not Found')
        except (ValueError,TypeError,KeyError) as exc:
            # OAuth errors never expose provider response or secrets.
            if path=='/oauth/callback':oauth_diagnostic(oauth_stage,exc,token)
            return fail('Nie udało się zalogować. Spróbuj ponownie.' if path.startswith('/oauth/') else (str(exc) if isinstance(exc,ValueError) else 'Nieprawidłowe dane żądania.'))
        except Exception as exc:
            if path=='/oauth/callback':oauth_diagnostic(oauth_stage,exc,token)
            return fail('Usługa chwilowo niedostępna. Spróbuj później.','503 Service Unavailable')

def create_app():
    if not os.environ.get('WIKIREVIEW_CONTACT'):raise RuntimeError('Ustaw WIKIREVIEW_CONTACT.')
    return Web(CentralStore(),os.environ['WR_ORIGIN'],os.environ['WR_CLIENT_ID'],os.environ['WR_CLIENT_SECRET'],[n.strip() for n in os.environ['WR_PILOT_USERS'].split('|') if n.strip()])
