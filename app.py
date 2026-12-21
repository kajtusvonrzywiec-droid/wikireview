# SPDX-License-Identifier: AGPL-3.0-or-later
"""WikiReview PL 0.3.25 – lokalny prototyp, Python 3.10+."""
import argparse
import errno
import http.client
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
import json
import os
import secrets
import sqlite3
import ssl
import time
from threading import Lock,local
from contextlib import contextmanager
from comparison_cache_wr import ByteCache,RevisionCache,TTL as VIEW_TTL
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen

from demo_texts import comparison, demo_steps, diff_rows
import help_wr
import collaboration_wr as collab
import structure_wr
import new_wr
import draft_wr
import triage_wr
from signals_wr import AWARDS, visible_category, QUALITY, HISTORY, DEMO_TAGS, tag_filter, tag_catalog, recent_history, demo_history, quality_matches
from live_views import compare as live_compare
from collections import OrderedDict
import similarity_wr as similarity_module

ROOT = Path(__file__).resolve().parent
API = 'https://pl.wikipedia.org/w/api.php'
CA_BUNDLE = None

def tls_context():
    # Explicit CA bundle selection; never disable hostname or certificate checks.
    return ssl.create_default_context(cafile=CA_BUNDLE)

def connection_error(exc):
    reason = getattr(exc, 'reason', exc)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return ('Błąd certyfikatu HTTPS: ' + str(reason) +
                '. Sprawdź datę systemową; zobacz instrukcję SSL w README.md. '
                'Możesz użyć py app.py --certifi po instalacji certifi.')
    return str(exc)

REVERT_REASONS = {'vandalism':'Wandalizm', 'spam':'Spam lub reklama', 'error':'Błąd merytoryczny', 'no_sources':'Brak źródeł', 'unreliable_sources':'Niewiarygodne źródła', 'gen_si':'Gen SI', 'inconsistency':'Niekonsekwencja', 'neutrality':'Naruszenie neutralności', 'experiment':'Eksperyment edycyjny', 'other':'Inny powód'}
REASONS = {'missing_sources':'Problemy z WER', 'expert_needed':'Potrzebny ekspert', 'gen_si':'Gen SI', 'inconsistency':'Niekonsekwencja', 'technical':'Błędy techniczne', 'language':'Korekta językowa', 'neutrality':'Wątpliwości dotyczące neutralności', 'second_opinion':'Potrzebna druga opinia', 'other':'Inny problem'}

def problem_reason(reason): return 'missing_sources' if reason=='verification' else reason

def filter_reasons(value):
    if not isinstance(value,str):raise ValueError('Nieprawidłowy rodzaj problemu.')
    reasons={problem_reason(r) for r in value.split(',')} if value else set()
    if not reasons.issubset(REASONS):raise ValueError('Nieprawidłowy rodzaj problemu.')
    return reasons

def revert_prefix(count,stable):
    if count==1:phrase='ostatnią zmianę'
    elif count%10 in (2,3,4) and count%100 not in (12,13,14):phrase=f'{count} ostatnie zmiany'
    else:phrase=f'{count} ostatnich zmian'
    return f'Wycofano {phrase}, przywrócono wersję {stable}. Powód: '

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')

def category(value):
    value = value.strip().replace('_',' ')
    if value.lower().startswith(('kategoria:', 'category:')): value = value.split(':',1)[1].strip()
    return 'Kategoria:' + value[:1].upper() + value[1:] if value else ''

API_RETRIES = 3
API_LOCK = Lock()
API_NEXT = 0.0
API_CONTEXT=local()
API_PRIORITY_LOCK=Lock()
API_FOREGROUND=0

class PrefetchDeferred(Exception):pass

@contextmanager
def api_slot():
    global API_FOREGROUND
    background=getattr(API_CONTEXT,'background',False)
    if background:
        # Never queue an optional request behind interactive API work.
        wait=API_NEXT-time.monotonic()
        if wait>1.2:raise PrefetchDeferred()
        if wait>0:time.sleep(wait)
        with API_PRIORITY_LOCK:
            if API_FOREGROUND or not API_LOCK.acquire(blocking=False):raise PrefetchDeferred()
        try:yield
        finally:API_LOCK.release()
    else:
        with API_PRIORITY_LOCK:API_FOREGROUND+=1
        try:
            with API_LOCK:yield
        finally:
            with API_PRIORITY_LOCK:API_FOREGROUND-=1



def retry_after(headers):
    value = headers.get('Retry-After') if headers else None
    if not value: return 0
    try: return max(0, int(value))
    except (ValueError, TypeError):
        try: return max(0, (parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError): return 0


def transient(exc):
    if isinstance(exc, HTTPError): return exc.code in (429, 500, 502, 503, 504)
    reason = getattr(exc, 'reason', exc)
    if isinstance(reason, ssl.SSLError): return False
    return (isinstance(reason, (TimeoutError, ConnectionResetError, ConnectionAbortedError,
                                BrokenPipeError, http.client.RemoteDisconnected, http.client.IncompleteRead))
            or getattr(reason, 'winerror', None) in (10053, 10054, 10060)
            or getattr(reason, 'errno', None) in (errno.ECONNRESET, errno.ECONNABORTED, errno.ETIMEDOUT, errno.EPIPE))


def api(params):
    global API_NEXT
    query = {'action':'query','format':'json','formatversion':2,'maxlag':5,**params}
    if query['action'] not in ('query','parse'):raise ValueError('Tryb tylko do odczytu.')
    agent = 'WikiReviewPL/0.3.25 (' + os.environ.get('WIKIREVIEW_CONTACT','https://pl.wikipedia.org/wiki/Wikipedia:Kawiarenka') + ')'
    req = Request(API+'?'+urlencode(query),headers={'User-Agent':agent})
    # Serialise read requests and honour a shared cooldown, including concurrent views.
    with api_slot():
        background=getattr(API_CONTEXT,'background',False)
        for attempt in range(1 if background else API_RETRIES+1):
            wait = API_NEXT-time.monotonic()
            if wait>60: raise RuntimeError(f'API wymaga przerwy; ponów za co najmniej {int(wait+0.999)} s.')
            if wait>0: time.sleep(wait)
            try:
                from performance_wr import METRICS
                METRICS.add('api_requests')
                with urlopen(req,timeout=8 if background else 30,context=tls_context()) as res:
                    delay = retry_after(getattr(res,'headers',None))
                    data = json.load(res)
            except (OSError, http.client.HTTPException) as exc:
                API_NEXT=time.monotonic()+1
                if not transient(exc): raise
                delay=retry_after(exc.headers) if isinstance(exc,HTTPError) else 0
                failure=exc
            else:
                API_NEXT=time.monotonic()+1
                if 'error' not in data: return data
                error=data['error'];failure=RuntimeError(error.get('info','Błąd API'))
                if error.get('code') not in ('maxlag','ratelimited','readonly'): raise failure
            delay=max(delay,5*2**attempt)
            API_NEXT=time.monotonic()+delay
            if background or attempt==API_RETRIES or delay>60:
                raise RuntimeError(f'API chwilowo niedostępne ({failure}). Ponów później; przerwa co najmniej {int(delay+0.999)} s.') from failure
            print(f'API: przerwane zapytanie lub chwilowe ograniczenie. Ponowienie {attempt+1}/{API_RETRIES} za {int(delay+0.999)} s.',flush=True)


def pending(limit=None, fetch=None, progress=None):
    live = fetch is None
    fetch=fetch or api
    # Generator continuation and property continuation can arrive independently.
    params={'generator':'oldreviewedpages','gornamespace':0,'gorlimit':min(50,limit) if limit else 50,'prop':'categories|flagged|info','clprop':'hidden','cllimit':500}
    pages={}; cursor={}; seen_cursors=set(); batches=0
    while True:
        data=fetch({**params,**cursor})
        for p in data.get('query',{}).get('pages',[]):
            if 'pageid' not in p: continue
            pid=p['pageid']; current=pages.setdefault(pid,{'pageid':pid,'categories':set(),'awards':set()})
            current['categories'].update(c['title'] for c in p.get('categories',[]) if visible_category(c))
            current['awards'].update(AWARDS[c['title']] for c in p.get('categories',[]) if c['title'] in AWARDS)
            for k in ('title','lastrevid','length','flagged'):
                if k in p: current[k]=p[k]
        batches+=1
        if progress and (batches==1 or batches%10==0 or not data.get('continue')):progress(len(pages))
        if live and (batches==1 or batches%10==0 or not data.get('continue')):
            print(f'Kolejka: pobrano {len(pages)} pozycji, odpowiedzi API: {batches}.',flush=True)
        cursor=data.get('continue',{})
        if not cursor or (limit and 'clcontinue' not in cursor and len(pages)>=limit): break
        marker=tuple(sorted(cursor.items()))
        if marker in seen_cursors:raise RuntimeError('API powtórzyło kontynuację; kolejka nie jest kompletna.')
        seen_cursors.add(marker)
    out=[]
    for p in pages.values():
        f=p.get('flagged') or {}; rev=p.get('lastrevid'); stable=f.get('stable_revid'); since=f.get('pending_since')
        if not (rev and stable and since and rev!=stable): continue
        out.append({'pageid':p['pageid'],'title':p['title'],'rev':rev,'stable':stable,'since':since,'length':p.get('length',0),'categories':sorted(p['categories']),'quality':'anm' if 'anm' in p['awards'] else 'da' if 'da' in p['awards'] else ''})
    return sorted(out,key=lambda p:p['since'])[:limit]

def descendants(root,depth,fetch=api,budget=300):
    root=category(root)
    if not root: return set()
    seen={root}; queue=deque([(root,0)]); calls=0
    while queue:
        name,level=queue.popleft()
        if level>=depth: continue
        cursor={}
        while True:
            if calls>=budget: raise ValueError('Kategoria jest zbyt rozległa dla lokalnej aplikacji. Zmniejsz głębokość lub wybierz węższą kategorię.')
            data=fetch({'list':'categorymembers','cmtitle':name,'cmtype':'subcat','cmlimit':500,**cursor}); calls+=1
            for child in data.get('query',{}).get('categorymembers',[]):
                title=child['title']
                if title not in seen: seen.add(title); queue.append((title,level+1))
            cursor=data.get('continue',{})
            if not cursor: break
    return seen

DEMO=[{'pageid':100+i,'rev':200+i,'stable':100+i,'title':title,'since':f'2026-11-{day:02d}T12:00:00Z','length':length,'categories':['Kategoria:'+c for c in cats]} for i,(title,day,length,cats) in enumerate([
 ('Tramwaje w Katowicach',1,22000,['Tramwaje','Katowice']),('Linia kolejowa nr 139',3,9500,['Linie kolejowe']),('Powstania śląskie',5,31000,['Historia Śląska']),('Elektrownia jądrowa Żarnowiec',8,45000,['Energetyka jądrowa']),('Jamał',10,3600,['Geografia']),('Lekarz weterynarii',12,14000,['Medycyna']),('Wędkarstwo morskie',15,5000,['Sport'])])]
DEMO_TREE={'Kategoria:Transport':['Kategoria:Transport kolejowy','Kategoria:Tramwaje'],'Kategoria:Transport kolejowy':['Kategoria:Linie kolejowe'],'Kategoria:Historia':['Kategoria:Historia Śląska'],'Kategoria:Energetyka':['Kategoria:Energetyka jądrowa']}
def original_demo_meta(p):
    c=comparison(p['pageid']);i=p['pageid']-100
    authors=[['Autor demo 1'],['Autor demo 1','Autor demo 2'],['Autor demo 2'],['Autor demo 1','Autor demo 3','Autor demo 4'],['Autor demo 3'],['Autor demo 4'],['Autor demo 2','Autor demo 4']][i]
    return {'delta':len(c['new_text'].encode())-len(c['old_text'].encode()),'edit_count':[1,3,2,5,1,2,4][i],'author_count':len(authors),'authors':authors,'authors_hidden':False,'complete':True}
def demo_range(p):
    original=next(x for x in DEMO if x['pageid']==p['pageid']);chain,views=demo_steps(original,original_demo_meta(original));start=next((i for i,r in enumerate(chain) if r['old']==p['stable']),None)
    if start is None:raise ValueError('Nieprawidłowa wersja demo.')
    return chain[start:],views[start:]

def demo_comparison(p):
    original=next(x for x in DEMO if x['pageid']==p['pageid'])
    if original['stable']==p['stable']:return comparison(p['pageid'])
    _,v=demo_range(p)
    def txt(view,side,key):return '\n'.join(''.join(x['text'] for x in row[side]) for row in view[key] if row[side+'_line'] is not None)
    a,b=txt(v[0],'old','rows'),txt(v[-1],'new','rows')
    from demo_texts import demo_rich
    old_visual,new_visual=txt(v[0],'old','visual_rows'),txt(v[-1],'new','visual_rows')
    return {'old_text':a,'new_text':b,'rows':diff_rows(a,b),'visual_rows':diff_rows(old_visual,new_visual),'visual_blocks':demo_rich(old_visual,new_visual)}

def demo_meta(p):
    original=next(x for x in DEMO if x['pageid']==p['pageid']);m=original_demo_meta(original)
    if p['stable']==original['stable']:return m
    chain,_=demo_range(p);authors=sorted({r['author'] for r in chain});return {**m,'delta':sum(r['delta'] for r in chain),'edit_count':len(chain),'authors':authors,'author_count':len(authors)}

def demo_pending(decisions):
    out=[]
    for original in DEMO:
        p={**original,'quality':{100:'da',102:'anm'}.get(original['pageid'],'')};chain,_=demo_range(p);bases=[]
        for r in chain[:-1]:
            key=(p['pageid'],r['new'],p['stable'])
            # A partial action can cover several consecutive edits.
            targets=[x for x in chain if (p['pageid'],x['new'],p['stable']) in decisions and x['new']!=p['rev'] and decisions[(p['pageid'],x['new'],p['stable'])]['decision']=='accept']
            if not targets:break
            target=targets[-1];bases.append(p['stable']);p['stable']=target['new'];remaining,_=demo_range(p);p['since']=remaining[0]['timestamp']
        p['demo_previous_bases']=bases;out.append(p)
    return out

def demo_tags(p):
    chain,_=demo_range(p);original=next(x for x in DEMO if x['pageid']==p['pageid']);full,_=demo_range(original);mapping=['newcomer task','visualeditor','mobile edit','newcomer task add link','mw-undo'];return sorted({mapping[(p['pageid']-100+i)%len(mapping)] for i,r in enumerate(full) if r in chain})

def demo_desc(root,depth):
    seen={category(root)}; frontier=seen.copy()
    for _ in range(depth):
        frontier={c for r in frontier for c in DEMO_TREE.get(r,[])}-seen; seen |= frontier
    return seen

SCHEMA='''CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, pageid INTEGER NOT NULL, rev INTEGER NOT NULL, stable INTEGER NOT NULL, reason TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', created TEXT NOT NULL, UNIQUE(pageid,rev,stable,reason));
CREATE TABLE IF NOT EXISTS confirmations(report_id INTEGER REFERENCES reports(id), actor TEXT NOT NULL, created TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'unable' CHECK(kind IN ('general','unable')), PRIMARY KEY(report_id,actor));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL REFERENCES reports(id), actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS follows(actor TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(actor,kind,value));
CREATE TABLE IF NOT EXISTS skips(pageid INTEGER NOT NULL, rev INTEGER NOT NULL, stable INTEGER NOT NULL, count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(pageid,rev,stable));
CREATE TABLE IF NOT EXISTS demo_decisions(pageid INTEGER NOT NULL, rev INTEGER NOT NULL, stable INTEGER NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '', created TEXT, PRIMARY KEY(pageid,rev,stable));'''
class Store:
    def __init__(self,path):
        self.path=path
        with self.db() as c:
            c.executescript(SCHEMA)
            c.execute('BEGIN IMMEDIATE')
            if 'kind' not in {r['name'] for r in c.execute('PRAGMA table_info(confirmations)')}:
                # The old UI explicitly said "nie potrafię rozwiązać".
                c.execute("ALTER TABLE confirmations ADD COLUMN kind TEXT NOT NULL DEFAULT 'unable' CHECK(kind IN ('general','unable'))")
            if 'summary' not in {r['name'] for r in c.execute('PRAGMA table_info(demo_decisions)')}:
                c.execute("ALTER TABLE demo_decisions ADD COLUMN summary TEXT NOT NULL DEFAULT ''")
            if 'draft_target' not in {r['name'] for r in c.execute('PRAGMA table_info(demo_decisions)')}:
                c.execute("ALTER TABLE demo_decisions ADD COLUMN draft_target TEXT")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS demo_draft_target ON demo_decisions(draft_target) WHERE draft_target IS NOT NULL")
            if 'created' not in {r['name'] for r in c.execute('PRAGMA table_info(demo_decisions)')}:
                c.execute('ALTER TABLE demo_decisions ADD COLUMN created TEXT')
            c.execute('CREATE TABLE IF NOT EXISTS daily_stats(day VARCHAR(10) PRIMARY KEY, payload TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS stats_meta(id INTEGER PRIMARY KEY, started VARCHAR(32) NOT NULL)')
            c.execute('INSERT OR IGNORE INTO stats_meta(id,started) VALUES(1,?)',(now(),))
            from performance_wr import init_cache, INDEXES
            init_cache(c)
            for sql in INDEXES:c.execute(sql)
            help_wr.init(c)
            triage_wr.init(c)
            collab.init(c)
            import privacy_wr
            privacy_wr.init(c)
            import sessions_wr
            sessions_wr.init(c)
            import queue_signals_wr
            queue_signals_wr.init(c)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
        try:
            with c: yield c
        finally: c.close()
    def event(self,c,rid,actor,action,detail=''):
        c.execute('INSERT INTO events(report_id,actor,action,detail,created) VALUES(?,?,?,?,?)',(rid,actor,action,detail,now()))
    def report(self,p,reason,actor,uid=None):
        reason=problem_reason(reason)
        if reason not in REASONS: raise ValueError('Nieznany problem.')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            old=c.execute("SELECT * FROM reports WHERE pageid=? AND rev=? AND stable=? AND (reason=? OR (?='missing_sources' AND reason='verification')) ORDER BY (status='open') DESC, (reason=?) DESC, id LIMIT 1",(p['pageid'],p['rev'],p['stable'],reason,reason,reason)).fetchone()
            if old:
                if old['status'] in ('resolved','obsolete') or (old['status']=='withdrawn' and old['actor'] in (actor,'[dane usunięte]')):
                    if old['actor']=='[dane usunięte]' or c.execute('SELECT report_id FROM wr_privacy_redacted WHERE report_id=?',(old['id'],)).fetchone():
                        c.execute('DELETE FROM wr_privacy_redacted WHERE report_id=?',(old['id'],))
                        c.execute('UPDATE reports SET actor=? WHERE id=?',(actor,old['id']))
                        if uid:c.execute('INSERT OR IGNORE INTO wr_report_owner(report_id,uid) VALUES(?,?)',(old['id'],str(uid)))
                    c.execute("UPDATE reports SET status='open' WHERE id=?",(old['id'],)); c.execute('DELETE FROM confirmations WHERE report_id=?',(old['id'],)); self.event(c,old['id'],actor,'reopen');help_wr.clear(c,old['id'])
                return old['id']
            rid=c.execute('INSERT INTO reports(pageid,rev,stable,reason,actor,created) VALUES(?,?,?,?,?,?)',(p['pageid'],p['rev'],p['stable'],reason,actor,now())).lastrowid
            if uid:c.execute('INSERT INTO wr_report_owner(report_id,uid) VALUES(?,?)',(rid,str(uid)))
            self.event(c,rid,actor,'report'); return rid
    def change(self,rid,actor,action,note=''):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM reports WHERE id=?',(rid,)).fetchone()
            if not r: raise ValueError('Nie znaleziono zgłoszenia.')
            if action in ('confirm','confirm_unable') and r['status']=='open' and actor!=r['actor']:
                kind='general' if action=='confirm' else 'unable'
                changed=c.execute('INSERT INTO confirmations(report_id,actor,created,kind) VALUES(?,?,?,?) ON CONFLICT(report_id,actor) DO UPDATE SET kind=excluded.kind,created=excluded.created WHERE confirmations.kind!=excluded.kind',(rid,actor,now(),kind)).rowcount
                if changed:self.event(c,rid,actor,'confirm_general' if kind=='general' else 'confirm_unable')
            elif action=='unconfirm' and r['status']=='open':
                if c.execute('DELETE FROM confirmations WHERE report_id=? AND actor=?',(rid,actor)).rowcount:self.event(c,rid,actor,'unconfirm')
            elif action=='withdraw' and r['status']=='open' and actor==r['actor']:
                c.execute("UPDATE reports SET status='withdrawn' WHERE id=?",(rid,));self.event(c,rid,actor,'withdraw');help_wr.clear(c,rid)
            elif action=='resolve' and r['status']=='open':
                c.execute("UPDATE reports SET status='resolved' WHERE id=?",(rid,));self.event(c,rid,actor,'resolve');help_wr.clear(c,rid)
            elif action=='note' and r['status']=='open' and note.strip():
                self.event(c,rid,actor,'note',note.strip()[:1000])
            else: raise ValueError('Ta czynność nie jest dostępna.')
    def reports(self, history=True, active_only=False, pageids=None):
        with self.db() as c:
            condition="r.status='open'" if active_only else "r.status!='withdrawn'"
            args=tuple(pageids or ())
            if pageids is not None:
                if not args:return []
                condition+=" AND r.pageid IN ("+",".join("?" for _ in args)+")"
            rows=[dict(r) for r in c.execute("SELECT r.* FROM reports r WHERE "+condition+" ORDER BY r.id",args)]
            reactions_by={}; events_by={}
            if rows:
                for x in c.execute('SELECT c.report_id,c.actor,c.kind FROM confirmations c JOIN reports r ON r.id=c.report_id WHERE '+condition+' ORDER BY c.report_id,c.created,c.actor',args):
                    reactions_by.setdefault(x['report_id'],[]).append(x)
                if history:
                    for x in c.execute('SELECT e.report_id,e.actor,e.action,e.detail,e.created FROM events e JOIN reports r ON r.id=e.report_id WHERE '+condition+' ORDER BY e.report_id,e.id',args):
                        event=dict(x);rid=event.pop('report_id');events_by.setdefault(rid,[]).append(event)
            for r in rows:
                if r['reason']=='verification':r['legacy_reason']=r['reason'];r['reason']=problem_reason(r['reason'])
                reactions=reactions_by.get(r['id'],[])
                r['confirmations']=[x['actor'] for x in reactions]
                r['confirmation_kinds']={x['actor']:x['kind'] for x in reactions}
                r['confirmation_counts']={kind:sum(x['kind']==kind for x in reactions) for kind in ('general','unable')}
                r['events']=events_by.get(r['id'],[]) if history else None
            return rows
    def reports_for_pages(self,pageids):
        return self.reports(pageids=pageids)
    def report_events(self,rid):
        if type(rid) is not int or rid<=0:raise ValueError('Nieprawidłowe zgłoszenie.')
        with self.db() as c:
            r=c.execute("SELECT id FROM reports WHERE id=? AND status!='withdrawn'",(rid,)).fetchone()
            if not r:raise ValueError('Zgłoszenie niedostępne.')
            return [dict(e) for e in c.execute('SELECT actor,action,detail,created FROM events WHERE report_id=? ORDER BY id',(rid,))]
    def skip(self,p):
        with self.db() as c:
            c.execute('INSERT INTO skips(pageid,rev,stable,count) VALUES(?,?,?,1) ON CONFLICT(pageid,rev,stable) DO UPDATE SET count=count+1', (p['pageid'],p['rev'],p['stable']))
    def undo_skip(self,key):
        with self.db() as c:
            c.execute('UPDATE skips SET count=count-1 WHERE pageid=? AND rev=? AND stable=? AND count>0',key)
            c.execute('DELETE FROM skips WHERE pageid=? AND rev=? AND stable=? AND count=0',key)
    def skip_counts(self):
        with self.db() as c:
            return {(r['pageid'],r['rev'],r['stable']):r['count'] for r in c.execute('SELECT * FROM skips')}
    def close_reports(self,keys,action='reviewed',connection=None):
        if connection is None:
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE');return self.close_reports(keys,action,c)
        c=connection;closed=0
        for key in keys:
            rows=c.execute("SELECT id FROM reports WHERE pageid=? AND rev=? AND stable=? AND status='open'",key).fetchall()
            for row in rows:
                if c.execute("UPDATE reports SET status='resolved' WHERE id=? AND status='open'",(row['id'],)).rowcount:
                    self.event(c,row['id'],'WikiReview (system)',action);help_wr.clear(c,row['id']);closed+=1
        return closed
    def decide(self,p,decision,reason='',summary=None,partial=False,close_keys=None,draft_target=None,triage_data=None,uid=None):
        if decision not in ('accept','revert','draft','ek','dnu','delete') or (decision=='revert' and reason not in REVERT_REASONS):raise ValueError('Nieprawidłowa decyzja.')
        if decision in ('draft','ek','dnu','delete'):
            if p['stable']!=0 or p.get('kind') not in new_wr.KINDS or (decision=='draft' and (p['kind']=='redirect' or reason not in (new_wr.DRAFT_REASONS.keys() | draft_wr.REASONS.keys()))) or (decision!='draft' and reason!=decision):raise ValueError('Nieprawidłowa decyzja nowej strony.')
            if not isinstance(summary,str) or not summary.strip() or len(summary)>(4000 if decision=='dnu' else 500):raise ValueError('Podaj uzasadnienie w dozwolonej długości.')
            summary=summary.strip()
        elif decision=='revert':
            prefix=revert_prefix(demo_meta(p)['edit_count'],p['stable'])
            if summary is None:summary=prefix+(('Gen SI' if reason=='gen_si' else REVERT_REASONS[reason].lower())+'.' if reason!='other' else '')
            if not isinstance(summary,str) or not summary.strip() or len(summary)>500 or summary.strip()==prefix.strip():raise ValueError('Podaj opis wycofania (maksymalnie 500 znaków).')
            summary=summary.strip()
        else:summary=''
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            key=(p['pageid'],p['rev'],p['stable'])
            if decision not in ('ek','dnu'):
                c.execute("DELETE FROM demo_decisions WHERE pageid=? AND rev=? AND stable=? AND decision IN ('ek','dnu')",key)
            if draft_target is not None and c.execute('SELECT 1 FROM demo_decisions WHERE draft_target=?',(draft_target,)).fetchone():raise ValueError('Ten brudnopis już istnieje w demo.')
            created=now()
            if c.execute('INSERT OR IGNORE INTO demo_decisions(pageid,rev,stable,decision,reason,summary,created,draft_target) VALUES(?,?,?,?,?,?,?,?)',(*key,decision,reason,summary,created,draft_target)).rowcount:
                if decision in triage_wr.ACTIONS or not p['stable']:
                    reasons,metadata=triage_data or ([reason] if decision=='draft' else ['unknown'] if decision=='ek' else [],{})
                    triage_wr.record(c,p,decision,reasons,metadata,created)
                    if uid and decision in ('ek','dnu'):c.execute('INSERT INTO wr_triage_owner(pageid,rev,action,demo,uid) VALUES(?,?,?,?,?)',(p['pageid'],p['rev'],decision,1,str(uid)))
                if not partial and decision not in ('ek','dnu'):self.close_reports(close_keys or [key],'demo_reviewed' if decision=='accept' else 'demo_reverted' if decision=='revert' else 'demo_triaged',c)
    def decisions(self):
        with self.db() as c:
            return {(r['pageid'],r['rev'],r['stable']):dict(r) for r in c.execute('SELECT * FROM demo_decisions')}
    def reset_decisions(self):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            rows=c.execute("SELECT r.id FROM reports r WHERE r.status='resolved' AND (SELECT action FROM events WHERE report_id=r.id ORDER BY id DESC LIMIT 1) IN ('demo_reviewed','demo_reverted','demo_triaged')").fetchall()
            for r in rows:
                c.execute("UPDATE reports SET status='open' WHERE id=?",(r['id'],));self.event(c,r['id'],'WikiReview (system)','demo_reset')
            c.execute('DELETE FROM demo_decisions')
            c.execute('DELETE FROM wr_triage_owner WHERE demo=1')
            c.execute('DELETE FROM triage_events WHERE demo=1')
    def follow(self,actor,kind,value):
        if kind not in ('category','reason'): raise ValueError('Nieznany typ obserwacji.')
        value=category(value) if kind=='category' else problem_reason(value)
        if not value or len(value)>255 or (kind=='reason' and value not in REASONS): raise ValueError('Niepoprawna obserwacja.')
        with self.db() as c:
            if not c.execute('DELETE FROM follows WHERE actor=? AND kind=? AND value=?',(actor,kind,value)).rowcount:c.execute('INSERT INTO follows VALUES(?,?,?)',(actor,kind,value))
    def follows(self,actor):
        with self.db() as c:return [dict(r) for r in c.execute('SELECT kind,value FROM follows WHERE actor=? ORDER BY kind,value',(actor,))]

class Service:
    def __init__(self,store,demo=False):
        self.store=store; self.demo=demo; self.pages=[]; self.cache_at=0; self.limit=0; self.token=secrets.token_urlsafe(32); self.cat_cache={}; self.sizes={}; self.skip_tokens={}; self.skip_lock=Lock(); self.load_lock=Lock(); self.view_cache=ByteCache(48*1024*1024);self.revision_cache=RevisionCache();self.prefetch_lock=Lock(); self.chain_cache=OrderedDict(); self.view_lock=Lock(); self.meta_cache={}; self.author_cache=OrderedDict(); self.author_lock=Lock(); self.signal_lock=Lock(); self.signal_cache=OrderedDict(); self.catalog_cache=None; self.demo_action_lock=Lock(); self.history_cache=OrderedDict(); self.history_lock=Lock(); self.cache_times={}; self.cache_metrics={}; self.key_locks=[Lock() for _ in range(32)]; self.signal_key_locks=[Lock() for _ in range(32)]; self.similarity_cache=similarity_module.Cache()
        self.new_pages=[];self.new_available=not getattr(self,'central',False);self.new_cache_at=0;self.new_limit=0;self.new_lock=Lock();self.new_history_cache=OrderedDict();self.new_history_lock=Lock()
        self.presence=collab.Presence();self.structure_cache=structure_wr.Cache();self.category_ancestors=collab.CategoryAncestors()
        if not getattr(self,'central',False):help_wr.init_local(store)
    def load(self,limit,refresh=False):
        with self.load_lock:
            if self.demo: self.pages=demo_pending(self.store.decisions())[:limit]
            elif refresh or self.limit!=limit or not self.cache_at or time.time()-self.cache_at>600:
                fresh=pending(limit)
                self.pages=fresh;self.cache_at=time.time();self.limit=limit
                keys={(p['pageid'],p['rev'],p['stable']) for p in fresh+self.new_pages}
                self.retain_keys(keys)
                if refresh:self.cat_cache.clear()
            return self.pages
    def load_new(self,limit=None,refresh=False):
        with self.new_lock:
            if self.demo:self.new_pages=new_wr.demo_pages()[:limit]
            elif getattr(self,'central',False):self.load(limit,refresh)
            elif refresh or self.new_limit!=limit or not self.new_cache_at or time.time()-self.new_cache_at>600:
                self.new_pages=(new_wr.pending(api,limit,'new')+new_wr.pending(api,limit,'redirect')) if limit else new_wr.pending(api);self.new_cache_at=time.time();self.new_limit=limit;self.retain_keys({(p['pageid'],p['rev'],p['stable']) for p in self.pages+self.new_pages})
            return self.new_pages
    def deletion_form(self,q):
        _,p=self.page_for(q)
        if p.get('kind') not in new_wr.KINDS:raise ValueError('Dotyczy nowych stron.')
        return triage_wr.form(p,api,self.demo)
    def new_history(self,q):
        key,p=self.page_for(q)
        if p.get('kind') not in new_wr.KINDS:raise ValueError('Dotyczy nowych stron.')
        # Only public event details in RAM; refresh on explicit detail opening; cached filter never triggers API.
        with self.new_history_lock:
            cached=self.new_history_cache.get((*key,p['title']))
            force=q.get('refresh',['0'])[0]=='1'
            if cached and time.monotonic()-cached[0]<600 and not force:return cached[1]
            value=new_wr.history(p,api,self.demo)
            # Keep only public event kind/date/id in cache; comments fetched for explicit details.
            self.new_history_cache[(*key,p['title'])]=(time.monotonic(),{**value,'events':[{**e,'comment':''} for e in value['events']]})
            while len(self.new_history_cache)>512:self.new_history_cache.popitem(last=False)
        return value
    def page_for(self,q):
        key=tuple(int(q.get(k,['0'])[0]) for k in ('pageid','rev','stable'))
        p=next((p for p in self.pages+self.new_pages if (p['pageid'],p['rev'],p['stable'])==key),None)
        if not p:raise ValueError('Odśwież kolejkę.')
        return key,p
    def retain_keys(self,keys,invalidated=()):
        keys={k for k in keys if k[0] not in invalidated}
        self.similarity_cache.retain(keys)
        self.structure_cache.retain(keys)
        self.presence.retain(keys)
        with self.history_lock:
            self.history_cache=OrderedDict((k,v) for k,v in self.history_cache.items() if k in keys)
        with self.view_lock:
            self.view_cache.retain(lambda k:k[:3] in keys)
        self.revision_cache.drop_pages(set(invalidated))
        with self.signal_lock:
            self.signal_cache=OrderedDict((k,v) for k,v in self.signal_cache.items() if k[1:] in keys)
        self.meta_cache={k:v for k,v in self.meta_cache.items() if k in keys}
    def history_for(self,p,verify_metadata=False):
        from live_views import fetch_chain,refresh_chain_metadata
        from performance_wr import METRICS
        key=(p['pageid'],p['rev'],p['stable']);arrival=time.monotonic()
        with self.key_locks[hash(key)%len(self.key_locks)]:
            with self.history_lock:
                item=self.history_cache.get(key)
                if item and time.monotonic()-item[0]<600:
                    METRICS.add('history_hit');self.history_cache.move_to_end(key)
                    found=item[1]
                else:found=None
            if found is not None:
                if verify_metadata and item[2]<arrival:
                    try:found=refresh_chain_metadata(p,found,api)
                    except Exception:
                        with self.history_lock:self.history_cache.pop(key,None)
                        raise
                    with self.history_lock:self.history_cache[key]=(item[0],found,time.monotonic())
                return found
            METRICS.add('history_miss');found=fetch_chain(p,api)
            with self.history_lock:
                checked=time.monotonic();self.history_cache[key]=(checked,found,checked)
                while len(self.history_cache)>8:self.history_cache.popitem(last=False)
            return found
    def revisions(self,q):
        key,p=self.page_for(q)
        if not p['stable']:raise ValueError('Historia nowej strony dostępna w Wikipedii.')
        if self.demo:return {'revisions':demo_range(p)[0]}
        from live_views import chain_from_rows
        return {'revisions':chain_from_rows(p,self.history_for(p,verify_metadata=True))}
    def view(self,q):
        key,p=self.page_for(q)
        if p.get('kind') in new_wr.KINDS:
            mode=q.get('mode',['both'])[0]
            if mode not in ('both','visual','code'):raise ValueError('Nieznany format.')
            if self.demo:return new_wr.view(p,api,True,mode)
            from performance_wr import METRICS
            cache_key=(*key,'first-'+mode,1)
            with self.key_locks[hash(cache_key)%len(self.key_locks)]:
                with self.view_lock:item=self.view_cache.get(cache_key)
                if item and time.monotonic()-item[0]<(60 if p['kind']=='redirect' else VIEW_TTL):
                    try:new_wr.verify_public(p,api)
                    except Exception:
                        with self.view_lock:self.view_cache.retain(lambda k:k[0]!=p['pageid'])
                        self.revision_cache.drop_pages({p['pageid']});raise
                    METRICS.add('view_hit');return item[1]
                METRICS.add('view_miss');value=new_wr.view(p,lambda params:self.revision_cache.fetch(p,api,params),False,mode)
                with self.view_lock:
                    self.view_cache[cache_key]=(time.monotonic(),value)
                return value
        step=q.get('step',[None])[0]
        if step is not None:
            index=int(step)
            chain=self.revisions(q)['revisions']
            if not 0<=index<len(chain):raise ValueError('Nieprawidłowa edycja.')
            if self.demo:return demo_range(p)[1][index]
            pair=chain[index];p={**p,'stable':pair['old'],'rev':pair['new']};key=(p['pageid'],p['rev'],p['stable'])
        elif self.demo:return demo_comparison(p)
        from performance_wr import METRICS
        from live_views import COMPARE_VERSION,verify_public
        mode=q.get('mode',['both'])[0]
        if mode not in ('both','code','visual'):raise ValueError('Nieznany format porównania.')
        key=(*key,mode,COMPARE_VERSION)
        with self.key_locks[hash(key)%len(self.key_locks)]:
            with self.view_lock:
                item=self.view_cache.get(key)
                if item and time.monotonic()-item[0]<VIEW_TTL:
                    self.view_cache.move_to_end(key)
                else:item=None
            if item is not None:
                # Revalidate visibility before serving cached article text.
                try:verify_public(p,api)
                except Exception:
                    with self.view_lock:self.view_cache.retain(lambda k:k[0]!=p['pageid'])
                    self.revision_cache.drop_pages({p['pageid']});self.structure_cache.drop(key[:3]);raise
                METRICS.add('view_hit');return item[1]
            METRICS.add('view_miss');fetch=lambda params:self.revision_cache.fetch(p,api,params)
            value=live_compare(p,fetch) if mode=='both' else live_compare(p,fetch,mode)
            with self.view_lock:
                # Do not keep unusually large comparison results in memory cache.
                self.view_cache[key]=(time.monotonic(),value)
            return value
    def prefetch(self,data):
        """One opportunistic comparison per worker; no queued background backlog."""
        if self.demo:return {'status':'skipped'}
        if set(data)!={'pageid','rev','stable','mode'} or any(type(data[k]) is not int or data[k]<0 for k in ('pageid','rev','stable')) or data['mode'] not in ('visual','code'):raise ValueError('Nieprawidłowy podgląd.')
        q={k:[str(v)] for k,v in data.items()};key,p=self.page_for(q)
        from live_views import COMPARE_VERSION
        mode=data['mode'];new=p.get('kind') in new_wr.KINDS
        k=(*key,'first-'+mode,1) if new else (*key,mode,COMPARE_VERSION)
        with self.view_lock:
            if self.view_cache.fresh(k,60 if p.get('kind')=='redirect' else VIEW_TTL):return {'status':'ready'}
        if not self.prefetch_lock.acquire(blocking=False):return {'status':'busy'}
        try:
            API_CONTEXT.background=True
            self.view(q)
            return {'status':'ready'}
        except PrefetchDeferred:return {'status':'busy'}
        except (ValueError,RuntimeError,OSError):return {'status':'skipped'}
        finally:
            API_CONTEXT.background=False;self.prefetch_lock.release()
    def similarity(self,q):
        _,p=self.page_for(q);cache=self.similarity_cache
        if not p['stable']:raise ValueError('Brak wersji przejrzanej.')
        from performance_wr import METRICS
        k=cache.key(p)
        # Same key waits for one result; different analyses must not accumulate.
        with cache.locks[hash(k)%len(cache.locks)]:
            value=cache.get(p)
            if value is not None:
                try:
                    if not self.demo and not similarity_module.public(p['pageid'],value['ids'],api):
                        cache.drop(p);return {'status':'partial','complete':False,'checked':0,'match':None}
                except Exception:
                    cache.drop(p);raise
                METRICS.add('similarity_hit')
            else:
                if not cache.work.acquire(blocking=False):return {'status':'busy','complete':False,'checked':0,'match':None}
                try:
                    METRICS.add('similarity_miss');started=time.perf_counter()
                    if self.demo:value=similarity_module.demo(p,demo_comparison(p))
                    else:
                        history=self.signals_for(p,'history')
                        current=None
                        # Reuse an existing full wikicode diff, without recomputing it.
                        from live_views import COMPARE_VERSION,verify_public
                        with self.view_lock:
                            item=self.view_cache.get((*k[:3],'code',COMPARE_VERSION)) or self.view_cache.get((*k[:3],'both',COMPARE_VERSION))
                        if item and time.monotonic()-item[0]<600 and 'rows' in item[1] and similarity_module.candidates(p,history)[0]:
                            verify_public(p,api)
                            def text(side):return '\n'.join(''.join(x['text'] for x in r[side]) for r in item[1]['rows'] if r[side+'_line'] is not None)
                            try:current=similarity_module.changes(text('old'),text('new'))
                            except similarity_module.Limit:
                                value={'status':'partial','complete':False,'checked':0,'match':None,'ids':[]};cache.put(p,value);return {k:v for k,v in value.items() if k!='ids'}
                        value=similarity_module.analyze(p,history,lambda params:self.revision_cache.fetch(p,api,params),current)
                    cache.put(p,value)
                finally:
                    METRICS.add('similarity_ms',round((time.perf_counter()-started)*1000,3));cache.work.release()
            # Never include internal verification ids in the public response.
            return {k:v for k,v in value.items() if k!='ids'}
    def structure(self,q):
        _,p=self.page_for(q)
        if not p['stable']:raise ValueError('Analiza porównawcza wymaga dwóch wersji.')
        def demo_text():
            view=demo_comparison(p);return view['old_text'],view['new_text']
        return self.structure_cache.get(p,lambda params:self.revision_cache.fetch(p,api,params),demo_text if self.demo else None)
    def personal(self,q,uid,name):
        tab=q.get('tab',['reports'])[0];status=q.get('status',['all'])[0];page=int(q.get('page',['1'])[0])
        result=collab.own_reports(self.store,str(uid),name,tab,status,page,self.demo)
        known={p['pageid']:p for p in (DEMO+new_wr.demo_pages() if self.demo else self.pages+self.new_pages)}
        for row in result['items']:
            p=known.get(row['pageid']);row['title']=p['title'] if p else None
            row['kind']=p.get('kind','changes') if p else row.get('kind','changes' if row['stable'] else 'all')
            if 'reason' in row:row['reason']=problem_reason(row['reason'])
        return result
    def help_candidates(self,uid,q,allowed=None):
        # Categories are from the existing snapshot, not inferred from user activity.
        rid=q.get('report',[''])[0];cats=[]
        if not rid:return help_wr.users(self.store,str(uid),q.get('q',[''])[0],allowed)
        if rid:
            rid=int(rid)
            with self.store.db() as c:row=c.execute("SELECT pageid FROM reports WHERE id=? AND status='open'",(rid,)).fetchone()
            if row:
                p=next((x for x in self.pages+self.new_pages if x['pageid']==row['pageid']),None)
                if p:cats=p.get('categories',[])
        return collab.suggested_users(self.store,str(uid),q.get('q',[''])[0],allowed,cats,None if self.demo else lambda cats,wanted:self.category_ancestors.resolve(api,cats,wanted))
    def collaboration(self,data,uid,name,editor):
        uid=str(uid) if uid else ''
        if not uid:raise ValueError('Nieznane konto.')
        action=data.get('action')
        if action=='presence':
            active=data.get('active');visible=data.get('visible')
            if active is not None:
                if not isinstance(active,list) or len(active)!=3 or any(type(x) is not int for x in active) or active[0]<=0 or active[1]<=0 or active[2]<0:raise ValueError('Niepoprawny zakres.')
                if not isinstance(visible,list) or active[0] not in visible:raise ValueError('Sprawdzana strona musi być widoczna.')
                try:self.page_for({k:[str(v)] for k,v in zip(('pageid','rev','stable'),active)})
                except ValueError:active=None
            return self.presence.update(uid,name,data.get('tab'),tuple(active) if active else None,visible,editor)
        if action=='later':
            p=None
            if data.get('enabled') is True:
                _,p=self.page_for({k:[str(data.get(k,0))] for k in ('pageid','rev','stable')})
            return collab.edit_later(self.store,uid,data,p)
        if action in ('expertise','expertise_category'):
            if not editor:raise ValueError('Specjalizacje są dostępne dla redaktorów.')
            if action=='expertise_category':return collab.edit_expertise_category(self.store,uid,data.get('category'),data.get('enabled'))
            return collab.set_expertise(self.store,uid,data.get('topics'))
        raise ValueError('Nieznana czynność.')
    def expertise_catalog(self,q):
        prefix=q.get('prefix',[''])[0];parent=q.get('parent',[''])[0];cursor=q.get('cursor',[''])[0];search=q.get('search',['0'])[0]=='1'
        if self.demo:
            cats=DEMO_TREE.get(parent,[]) if parent else sorted(set(DEMO_TREE)|{c for p in DEMO for c in p['categories']}|{c for cs in DEMO_TREE.values() for c in cs})
            return {'categories':[c for c in cats if (prefix.casefold() in c.removeprefix('Kategoria:').casefold() if search else c.removeprefix('Kategoria:').casefold().startswith(prefix.casefold()))],'next':''}
        return collab.category_catalog(api,prefix,parent,cursor,search)
    def tags_catalog(self):
        if self.demo:return {'tags':DEMO_TAGS}
        with self.signal_lock:
            if not self.catalog_cache or time.monotonic()-self.catalog_cache[0]>3600:self.catalog_cache=(time.monotonic(),tag_catalog(api))
            return {'tags':self.catalog_cache[1]}
    def signals_for(self,p,kind,fetch_allowed=True):
        if self.demo:return demo_tags(p) if kind=='tags' else demo_history(p)
        key=(kind,p['pageid'],p['rev'],p['stable'])
        def hit():
            with self.signal_lock:
                item=self.signal_cache.get(key)
                if item and time.monotonic()-item[0]<600:
                    self.signal_cache.move_to_end(key);return item[1]
                return None
        value=hit()
        if value is not None or not fetch_allowed:return value
        with self.signal_key_locks[hash(key)%len(self.signal_key_locks)]:
            value=hit()
            if value is not None:return value
            if kind=='tags':
                from live_views import chain_from_rows
                from performance_wr import pair_get,pair_put,METRICS
                try:value=pair_get(self.store,p,'tags')
                except Exception:METRICS.add('cache_error');value=None
                if value is None:
                    value=sorted({t for r in chain_from_rows(p,self.history_for(p)) for t in r['tags']})
                    try:pair_put(self.store,p,'tags',value)
                    except Exception:METRICS.add('cache_error')
            else:value=recent_history(p,api)
            with self.signal_lock:
                self.signal_cache[key]=(time.monotonic(),value)
                while len(self.signal_cache)>1500:self.signal_cache.popitem(last=False)
            return value
    def signals(self,q):
        _,p=self.page_for(q);kind=q.get('kind',['history'])[0]
        if not p['stable']:raise ValueError('Brak wersji przejrzanej.')
        if kind not in ('history','tags'):raise ValueError('Nieznany rodzaj danych.')
        return {kind:self.signals_for(p,kind)}
    def cats(self,name,depth,cached_only=False):
        key=(category(name),depth)
        if depth==0:return {key[0]} if key[0] else set()
        cached=self.cat_cache.get(key)
        if cached and time.time()-cached[0]<600:return cached[1]
        if cached_only and not self.demo:return None
        result=demo_desc(name,depth) if self.demo else descendants(name,depth)
        self.cat_cache[key]=(time.time(),result);return result
    def sizes_for(self,pages):
        from performance_wr import cached_sizes
        self.sizes=cached_sizes(self.store,pages,api)
        return
    def details(self,q):
        key,p=self.page_for(q)
        if p.get('kind') in new_wr.KINDS:
            if self.demo:return new_wr.demo_meta(p)
            d=api({'prop':'revisions','pageids':p['pageid'],'rvstartid':p['rev'],'rvlimit':50,'rvprop':'ids|user|timestamp|size'})
            rs=[r for page in d.get('query',{}).get('pages',[]) if page.get('pageid')==p['pageid'] for r in page.get('revisions',[])]
            if not rs or rs[0].get('revid')!=p['rev']:raise ValueError('Nie można odczytać historii.')
            authors=sorted({r['user'] for r in rs if 'user' in r and 'userhidden' not in r});complete=not d.get('continue') and rs[-1].get('parentid')==0;hidden=any('user' not in r or 'userhidden' in r for r in rs)
            return {'delta':p['length'],'created':rs[-1].get('timestamp') if complete else None,'authors':authors,'authors_hidden':hidden,'complete':complete,'edit_count':len(rs) if complete else None,'author_count':len(authors) if complete and not hidden else None}
        if self.demo:return demo_meta(p)
        found=self.history_for(p,verify_metadata=True);ids=set();authors=set();hidden=False;sizes={};complete=False
        for r in found:
            rid=r['revid'];sizes[rid]=r.get('size')
            if rid==p['stable']:complete=True;continue
            ids.add(rid)
            if 'user' in r and 'userhidden' not in r:authors.add(r['user'])
            else:hidden=True
        complete=complete and p['rev'] in ids
        a=sizes.get(p['rev']);b=sizes.get(p['stable'])
        result={'delta':a-b if a is not None and b is not None else None,'edit_count':len(ids) if complete else None,'author_count':len(authors) if complete and not hidden else None,'authors':sorted(authors),'authors_hidden':hidden,'complete':complete}
        return result
    def author_matches(self,author,pages):
        """On-demand public contributions, verified against the exact pending range.
        Bounded work; never persist author searches or contribution lists.
        """
        if not author or len(author)>255 or '|' in author or any(ord(c)<32 for c in author):
            raise ValueError('Nieprawidłowa nazwa autora.')
        if self.demo:return {p['pageid'] for p in pages if author in (new_wr.demo_meta(p) if p.get('kind') in new_wr.KINDS else demo_meta(p))['authors']},True
        if not pages:return set(),True
        cache_key=(self.cache_at,self.new_cache_at,tuple(sorted(p['pageid'] for p in pages)),author)
        with self.author_lock:
            cached=self.author_cache.get(cache_key)
            if cached and time.monotonic()-cached[0]<120:
                candidates=set(cached[1]);complete=cached[2]
            else:candidates=None
        if candidates is not None:
            current=set()
            for p in pages:
                if p['pageid'] not in candidates:continue
                try:
                    m=self.details({k:[str(p[k])] for k in ('pageid','rev','stable')})
                    if not m['complete']:complete=False
                    if author in m['authors']:current.add(p['pageid'])
                except Exception:complete=False
            return current,complete
        lookup={p['pageid']:p for p in pages}; candidates=set(); cursor={}; seen=set(); complete=True
        # Query only public article edits since the oldest pending change.
        for _ in range(12):
            d=api({'list':'usercontribs','ucuser':author,'ucnamespace':0,'ucprop':'ids|timestamp','uclimit':500,**({} if any(p.get('kind') in new_wr.KINDS for p in pages) else {'ucend':min(p['since'] for p in pages)}),**cursor})
            for r in d.get('query',{}).get('usercontribs',[]):
                p=lookup.get(r.get('pageid'));rid=r.get('revid',0)
                if p and p['stable']<rid<=p['rev']:candidates.add(p['pageid'])
            cursor=d.get('continue',{})
            if not cursor:break
            marker=tuple(sorted(cursor.items()))
            if marker in seen:raise RuntimeError('API powtórzyło kontynuację wkładu autora.')
            seen.add(marker)
        else:complete=not bool(cursor)
        matches=set()
        for i,pid in enumerate(sorted(candidates)):
            p=lookup[pid];q={k:[str(p[k])] for k in ('pageid','rev','stable')}
            # Bound expensive history reads for prolific editors. Cached metadata is cheap.
            if i>=12:complete=False;break
            m=self.details(q)
            if not m['complete']:complete=False
            if author in m['authors']:matches.add(pid)
        with self.author_lock:
            self.author_cache[cache_key]=(time.monotonic(),matches,complete)
            self.author_cache.move_to_end(cache_key)
            while len(self.author_cache)>16:self.author_cache.popitem(last=False)
        return matches,complete
    def get(self,q,help_uid=None):
        from performance_wr import METRICS
        start=time.perf_counter()
        try:return self._get(q,help_uid)
        finally:METRICS.add('queue_requests');METRICS.add('queue_ms',round((time.perf_counter()-start)*1000,3))
    def _get(self,q,help_uid=None):
        val=lambda k,d='':q.get(k,[d])[0]
        raw_limit=val('limit','all');limit=None if raw_limit=='all' else int(raw_limit);depth=int(val('depth','0'))
        if (limit is not None and not 1<=limit<=500) or not 0<=depth<=3:raise ValueError('Nieprawidłowy limit lub głębokość.')
        actor=val('actor','Redaktor A').strip()[:80] or 'Redaktor A'
        uid=str(help_uid) if help_uid is not None else ('' if getattr(self,'central',False) else help_wr.local_uid(actor))
        personal_help=val('my_help')=='1'
        personal_later=val('my_later')=='1'
        later_items=collab.later(self.store,uid)
        later_by={r['pageid']:r for r in later_items}
        focus_id=int(val('focus_id','0') or 0)
        if focus_id<0:raise ValueError('Nieprawidłowa strona.')
        help_items=help_wr.mine(self.store,uid,True) if personal_help else []
        help_pageids={r['pageid'] for r in help_items}
        scope=val('queue','changes')
        if scope not in ('changes','new','redirect','all'):raise ValueError('Nieznana kolejka.')
        if personal_help and (self.demo or val('include_new')=='1'):scope='all'
        if personal_later:scope='all' if any(not x['stable'] for x in later_items) else 'changes'
        refresh=val('refresh')=='1'
        pages=self.load(limit,refresh) if scope in ('changes','all') else []
        extras=[]
        if scope in ('new','redirect','all'):
            extras=self.load_new(limit,refresh);
            if scope in new_wr.KINDS and not self.new_available:raise ValueError('Nowe strony nie zostały jeszcze zsynchronizowane (opcja --include-new).')
            pages=pages+[p for p in extras if scope=='all' or p['kind']==scope]
        decisions=self.store.decisions() if self.demo else {}; skips=self.store.skip_counts(); pages=[p for p in pages if decisions.get((p['pageid'],p['rev'],p['stable']),{}).get('decision') not in ('accept','revert','draft','delete')]; all_reports=self.store.reports(history=not bool(val('page') or val('summary_only'))); bykey={}; bypage={}
        for r in all_reports:bykey.setdefault((r['pageid'],r['rev'],r['stable']),[]).append(r);bypage.setdefault(r['pageid'],[]).append(r)
        pending_ids={p['pageid'] for p in pages} if help_items or personal_later else set()
        missing_later=[r for r in later_items if r['pageid'] not in pending_ids] if personal_later else []
        missing_help=[r for r in help_items if r['pageid'] not in pending_ids]
        author=val('author').strip();author_ids,author_complete=self.author_matches(author,pages) if author else (set(),True);author_exclude=int(val('author_exclude','0')) if author else 0
        help_min=int(val('help_confirm','0') or 0)
        if not 0<=help_min<=100000:raise ValueError('Nieprawidłowa liczba potwierdzeń.')
        help_reason=val('help_reason')
        if help_reason and help_reason not in REASONS:raise ValueError('Nieprawidłowy problem.')
        if help_min and not help_reason:raise ValueError('Wybierz problem.')
        raw=val('filtersets') if not author else ''; fields=('category','exclude','depth','reason','search','min_age','size','min_skips','status','tags','quality','history','similarity','new_history')
        defaults={'depth':'0','min_age':'0','min_skips':'0'}
        filters=[{}] if author else json.loads(raw) if raw else [{k:val(k,defaults.get(k,'')) for k in fields}]
        if not isinstance(filters,list) or not 1<=len(filters)<=10:raise ValueError('Wybierz od 1 do 10 filtrów.')
        countsets=json.loads(val('countsets','[]'))
        if not isinstance(countsets,list) or len(countsets)>30:raise ValueError('Maksymalnie 30 liczników kolejek.')
        def compile_filter(f,cached_cats=False):
            if not isinstance(f,dict):raise ValueError('Nieprawidłowy filtr.')
            v={k:f.get(k,defaults.get(k,'')) for k in fields}
            if any(not isinstance(x,str) or len(x)>255 for x in v.values()):raise ValueError('Nieprawidłowe kryterium filtra.')
            d=int(v['depth']); reason=filter_reasons(v['reason']); age=int(v['min_age'] or 0); skip=int(v['min_skips'] or 0)
            if not 0<=d<=3 or not 0<=age<=100000 or not 0<=skip<=100000 or v['size'] not in ('','100','500','1000plus') or v['status'] not in ('','none','reported','confirmed','unable') :raise ValueError('Nieprawidłowy filtr.')
            inc=self.cats(v['category'],d,cached_only=cached_cats) if v['category'].strip() else None
            exc=self.cats(v['exclude'],d,cached_only=cached_cats) if v['exclude'].strip() else set()
            if cached_cats and ((v['category'].strip() and inc is None) or exc is None):return None
            if v['quality'] not in QUALITY or v['history'] not in HISTORY or v['similarity'] not in similarity_module.FILTERS or v['new_history'] not in new_wr.FILTERS:raise ValueError('Nieprawidłowy filtr wyróżnień lub historii.')
            return inc,exc,reason,v['search'].casefold(),age,skip,v['size'],v['status'],tag_filter(v['tags']),v['quality'],v['history'],v['similarity'],v['new_history']
        compiled=[compile_filter(f) for f in filters]; counters=[]
        for f in countsets:
            try:counters.append(compile_filter(f,cached_cats=True))
            except (ValueError,RuntimeError):counters.append(None)
        if not self.demo and any(f and f[6] for f in compiled+counters):self.sizes_for([p for p in pages if p['stable']])
        follows=self.store.follows(actor);fc={f['value'] for f in follows if f['kind']=='category'};fr={problem_reason(f['value']) for f in follows if f['kind']=='reason'}
        use_follows=not author and not raw and val('followed')=='1';followcats=set().union(*(self.cats(c,depth) for c in fc)) if fc and use_follows else set()
        stamp=datetime.now(timezone.utc); result=[]; counts=[0 if f is not None else None for f in counters]; stats={'pending':len(pages),'skips':0,'open':0,'confirmations':0,'resolved':0,'difficult':{'skipped':0,'unable':0,'confirmed':0,'old':0,'expert':0},'reasons':{r:0 for r in REASONS}}
        if self.demo:
            stats['demo_revert_reasons']={r:sum(d['decision']=='revert' and d['reason']==r for d in decisions.values()) for r in REVERT_REASONS}
            legacy=sum(d['decision']=='revert' and d['reason']=='missing_sources' for d in decisions.values())
            if legacy:stats['demo_revert_reasons']['missing_sources']=legacy
        cats_suggestions=set();signal_budget=12;partial_signals=False;unknown_counts=set();awards={'da':0,'anm':0};award_unknown=False
        if self.demo:cats_suggestions.update(DEMO_TREE);cats_suggestions.update(c for cs in DEMO_TREE.values() for c in cs)
        similarity_results=self.similarity_cache.snapshot()
        central_signals=None
        if getattr(self,'central',False) and any(f and (f[8] or f[10]) for f in compiled+counters):
            central_signals=self.shared_signals()
        with self.new_history_lock:new_history_results=dict(self.new_history_cache)
        for p in pages:
            key=(p['pageid'],p['rev'],p['stable']);cats=set(p['categories']);cats_suggestions.update(cats);reports=list(bykey.get(key,[]));
            if self.demo:
                reports += [r for base in p.get('demo_previous_bases',[]) for r in bykey.get((p['pageid'],p['rev'],base),[]) if r['status']=='open']
            opened=[r for r in reports if r['status']=='open'];open_reasons={r['reason'] for r in opened};sc=skips.get(key,0)
            days=max(0,(stamp-datetime.fromisoformat(p['since'].replace('Z','+00:00'))).days)
            meta=(new_wr.demo_meta(p) if self.demo else {'delta':p['length'],'edit_count':None,'author_count':None}) if p.get('kind') in new_wr.KINDS else demo_meta(p) if self.demo else {'delta':p['length']-self.sizes[p['stable']] if p['stable'] in self.sizes else None,'edit_count':None,'author_count':None}
            confirmations=sum(len(r['confirmations']) for r in opened);unable=sum(r['confirmation_counts']['unable'] for r in opened)
            def matches(f,fetch_allowed=False):
                nonlocal signal_budget,partial_signals
                inc,exc,reason,search,age,skip,size,status,tags,quality,history,similarity,new_history=f;delta=meta['delta']
                size_ok=not size or (delta is not None and (abs(delta)<=int(size) if size!='1000plus' else abs(delta)>1000))
                state_ok=not status or {'none':not opened,'reported':bool(opened),'confirmed':confirmations>=2,'unable':unable>0}[status]
                base_ok=(inc is None or bool(cats&inc)) and not cats&exc and (not reason or bool(reason&open_reasons)) and search in p['title'].casefold() and days>=age and sc>=skip and size_ok and state_ok
                if not base_ok:return False
                if new_history:
                    cached=new_history_results.get((*key,p['title']));v=cached[1] if cached and time.monotonic()-cached[0]<600 else None
                    if p.get('kind') not in new_wr.KINDS or (new_history=='unknown' and v is not None) or (new_history!='unknown' and (v is None or new_history not in v['flags'])):return False
                if p.get('kind') in new_wr.KINDS and (tags or history or similarity):return None
                if not similarity_module.matches(similarity_results.get(key),similarity):return False
                if quality and p.get('quality') is None:return None
                if not quality_matches(p.get('quality'),quality):return False
                for kind,criterion in (('tags',tags),('history',history)):
                    if not criterion:continue
                    value=central_signals[kind].get(key) if central_signals is not None else self.signals_for(p,kind,False)
                    if central_signals is None and value is None and fetch_allowed and signal_budget>0:
                        signal_budget-=1
                        try:value=self.signals_for(p,kind)
                        except Exception:value=None
                    if value is None:return None
                    if kind=='tags':
                        if not set(value)&tags:return False
                    else:
                        n=value['vandalism'] if history=='vandalism' else value['counts'][history]
                        if not n:return False if value['complete'] else None
                return True
            # Active filters may fetch missing signals; saved-filter counters use cache only.
            outcomes=[matches(f,True) for f in compiled]
            if any(x is None for x in outcomes) and not any(x is True for x in outcomes):partial_signals=True
            for i,f in enumerate(counters):
                if f is not None:
                    m=matches(f)
                    if m is None:unknown_counts.add(i)
                    elif m:counts[i]+=1
            quality=p.get('quality')
            if quality in awards:awards[quality]+=1
            elif quality is None:award_unknown=True
            stats['skips']+=sc;stats['open']+=len(opened);stats['confirmations']+=confirmations;stats['resolved']+=sum(r['status']=='resolved' for r in reports)
            for r in opened:stats['reasons'][r['reason']]+=1
            for k,yes in {'skipped':sc>=5 and not opened,'unable':unable>0,'confirmed':confirmations>=2,'old':days>=180,'expert':'expert_needed' in open_reasons}.items():stats['difficult'][k]+=int(yes)
            if personal_help and p['pageid'] not in help_pageids:continue
            if personal_later and p['pageid'] not in later_by:continue
            if focus_id and p['pageid']!=focus_id:continue
            if author and (p['pageid'] not in author_ids or p['pageid']==author_exclude):continue
            if not any(x is True for x in outcomes):continue
            if help_reason and not any(r['reason']==help_reason and len(r['confirmations'])>=help_min for r in opened):continue
            if use_follows and (not (fc or fr) or (fc and not cats&followcats) or (fr and not open_reasons&fr)):continue
            result.append({**p,**meta,'saved_later':p['pageid'] in later_by,'later_changed':p['pageid'] in later_by and (p['rev'],p['stable'])!=(later_by[p['pageid']]['rev'],later_by[p['pageid']]['stable']),'demo_triage':decisions.get(key,{}).get('decision') if decisions.get(key,{}).get('decision') in ('ek','dnu') else None,'days':days,'skip_count':sc,'reports':reports,'previous_reports':[r for r in bypage.get(p['pageid'],[]) if r not in reports]})
        total=len(result);offset=0;page_size=None
        if val('page'):
            from performance_wr import paginate
            result,offset,page_size=paginate(result,q)
        if not val('summary_only'):
            help_wr.attach(self.store,[r for p in result for r in p['reports']+p['previous_reports'] if r['status']=='open'],uid)
        if self.demo and not val('summary_only'):
            for p in result:
                if p.get('kind') not in new_wr.KINDS:p['comparison']=demo_comparison(p)
        for i in unknown_counts:counts[i]=None
        stats['awards']=None if award_unknown else awards
        return {'later_count':len(later_items),'later_missing':missing_later,'my_help_count':len(help_pageids) if personal_help else help_wr.mine(self.store,uid),'help_missing':missing_help,'help_enabled':help_wr.profile(self.store,uid) if personal_help else None,'total':total,'offset':offset,'page_size':page_size,'signals_partial':partial_signals,'pages':result,'author_complete':author_complete,'loaded':len(pages),'demo':self.demo,'full_queue':limit is None,'snapshot_at':(self.new_cache_at if scope in new_wr.KINDS else self.cache_at) or None,'reasons':REASONS,'follows':follows,'queue_counts':counts,'stats':stats,'category_suggestions':sorted(cats_suggestions),'queue_counts_kind':{k:sum(p.get('kind','changes')==k and decisions.get((p['pageid'],p['rev'],p['stable']),{}).get('decision') not in ('accept','revert','draft','delete') for p in (extras if k!='changes' else pages)) if k=='changes' or self.new_available else None for k in ('changes','new','redirect')},'demo_triaged':triage_wr.demo_count(self.store) if self.demo else 0,'demo_decisions':{'accept':sum(r['decision']=='accept' for r in decisions.values()),'revert':sum(r['decision']=='revert' for r in decisions.values())}}
    def post(self,data,uid=None):
        actor=str(data.get('actor','')).strip()
        if not actor or len(actor)>80:raise ValueError('Podaj nazwę lokalnego profilu (maks. 80 znaków).')
        action=data.get('action')
        uid=str(uid) if uid is not None else ('' if getattr(self,'central',False) else help_wr.local_uid(actor))
        if isinstance(action,str) and action.startswith('help_'):
            if getattr(self,'central',False):raise ValueError('Wymagana tożsamość OAuth.')
            return help_wr.change(self.store,help_wr.local_uid(actor),data,actor in ('Redaktor A','Redaktor B','Redaktor C','Administrator demo'),public_notes=self.demo)
        if not getattr(self,'central',False) and actor=='Wikipedysta (bez uprawnień)':raise ValueError('Operacja dostępna tylko dla redaktorów.')
        if action=='reset_demo_decisions':
            if not self.demo:raise ValueError('Tylko w trybie demo.')
            self.store.reset_decisions();return {'ok':True}
        if action=='undo_skip':
            token=data.get('undo_token');key=tuple(data.get(k) for k in ('pageid','rev','stable'))
            with self.skip_lock:
                entry=self.skip_tokens.get(token)
                if not entry or entry[:2]!=(actor,key) or entry[2]<time.monotonic():raise ValueError('Nie można cofnąć tego pominięcia.')
                self.store.undo_skip(key);del self.skip_tokens[token]
            return {'ok':True}
        if action=='accept_partial':
            if not self.demo:raise ValueError('Częściowe przejrzenie jest dostępne tylko w demo.')
            with self.demo_action_lock:
                p=next((p for p in demo_pending(self.store.decisions()) if all(p[k]==data.get(k) for k in ('pageid','rev','stable'))),None)
                if not p or (p['pageid'],p['rev'],p['stable']) in self.store.decisions():raise ValueError('Odśwież kolejkę przed wykonaniem działania.')
                chain,_=demo_range(p);target=data.get('target_rev')
                if type(target) is not int or target not in {r['new'] for r in chain[:-1]}:raise ValueError('Wybierz wcześniejszą edycję.')
                self.store.decide({**p,'rev':target},'accept',partial=True)
                self.load(self.limit or None)
                return {'ok':True,'stable':target}
        if action=='resolve_triage':
            if not self.demo or actor!='Administrator demo':raise ValueError('Tylko administrator demo.')
            p=next((p for p in new_wr.demo_pages() if all(p[k]==data.get(k) for k in ('pageid','rev','stable'))),None)
            if not p:raise ValueError('Odśwież kolejkę.')
            triage_wr.resolve_demo(self.store,p,data.get('procedure'),data.get('outcome'));return {'ok':True}
        if action in ('skip','accept','revert','draft','ek','dnu','delete'):
            if action!='skip' and not self.demo:raise ValueError('Prototyp nie edytuje Wikipedii.')
            p=next((p for p in self.pages+self.new_pages if all(p[k]==data.get(k) for k in ('pageid','rev','stable'))),None)
            if not p:raise ValueError('Odśwież kolejkę przed wykonaniem działania.')
            if self.demo:
                old=self.store.decisions().get((p['pageid'],p['rev'],p['stable']),{}).get('decision')
                if old and (old not in ('ek','dnu') or action in ('ek','dnu')):raise ValueError('Zmiana została już obsłużona lub zgłoszona w demo.')
            if action=='revert' and not p['stable']:raise ValueError('Brak wersji przejrzanej.')
            if action=='delete' and actor!='Administrator demo':raise ValueError('Tylko administrator demo.')
            if action in ('draft','ek','dnu','delete') and p.get('kind') not in new_wr.KINDS:raise ValueError('Tylko nowe strony.')
            result={'ok':True}
            if action=='skip':
                with self.skip_lock:
                    self.store.skip(p);stamp=time.monotonic();self.skip_tokens={t:e for t,e in self.skip_tokens.items() if e[2]>stamp};token=secrets.token_urlsafe(24);self.skip_tokens[token]=(actor,(p['pageid'],p['rev'],p['stable']),stamp+3600);result['undo_token']=token
            else:
                target=None
                if action=='draft':
                    if old=='dnu':raise ValueError('Strona jest w DNU. Decyzję podejmij w dyskusji nad usunięciem.')
                    target=draft_wr.validate(data)
                self.store.decide(p,action,data.get('reason',''),data.get('summary'),close_keys=[(p['pageid'],p['rev'],base) for base in [p['stable'],*p.get('demo_previous_bases',[])]],draft_target=target,triage_data=triage_wr.validate(p,action,data) if action in triage_wr.ACTIONS else None,uid=uid)
            return result
        if action=='report':
            p=next((p for p in self.pages+self.new_pages if all(p[k]==data.get(k) for k in ('pageid','rev','stable'))),None)
            if not p:raise ValueError('Odśwież kolejkę przed zgłoszeniem.')
            if self.demo and self.store.decisions().get((p['pageid'],p['rev'],p['stable']),{}).get('decision') in ('accept','revert','draft','delete'):raise ValueError('Strona została już obsłużona.')
            return {'id':self.store.report(p,data.get('reason'),actor,uid)}
        if action=='follow': self.store.follow(actor,data.get('kind'),str(data.get('value','')))
        else: self.store.change(int(data.get('id',0)),actor,action,str(data.get('note','')))
        return {'ok':True}

def handler(service):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass # no request/profile/filter logging
        def send(self,data,status=200,typ='application/json; charset=utf-8'):
            from performance_wr import METRICS
            body=json.dumps(data,ensure_ascii=False).encode() if isinstance(data,dict) else data
            METRICS.add('http_responses');METRICS.add('http_bytes',len(body))
            if status>=400:METRICS.add('http_errors')
            self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https://upload.wikimedia.org; base-uri 'none'; frame-ancestors 'none'");self.end_headers();self.wfile.write(body)
        def valid_host(self):return self.headers.get('Host','').split(':')[0] in ('localhost','127.0.0.1')
        def do_GET(self):
            if not self.valid_host():return self.send({'error':'Tylko localhost.'},403)
            url=urlsplit(self.path)
            try:
                if url.path=='/api/backup-status':
                    import os
                    from backup_wr import status
                    return self.send(status(os.environ.get('WR_BACKUP_DIR')))
                if url.path=='/api/technical-metrics':
                    from performance_wr import METRICS
                    return self.send(METRICS.snapshot())
                if url.path=='/api/help-users':
                    q=parse_qs(url.query);uid=help_wr.local_uid(q.get('actor',[''])[0])
                    if not uid or uid=='local-reader':raise ValueError('Operacja dostępna tylko dla redaktorów.')
                    return self.send({'users':service.help_candidates(uid,q)})
                if url.path=='/api/expertise-categories':return self.send(service.expertise_catalog(parse_qs(url.query)))
                if url.path in ('/api/my-reports','/api/expertise'):
                    q=parse_qs(url.query);name=q.get('actor',['Redaktor A'])[0];uid=help_wr.local_uid(name)
                    if not uid:raise ValueError('Nieznany profil.')
                    if url.path=='/api/my-reports':return self.send(service.personal(q,uid,name))
                    return self.send({'topics':collab.expertise(service.store,uid),'catalog':{k:v[0] for k,v in collab.TOPICS.items()},'categories':collab.expertise_categories(service.store,uid)})
                if url.path=='/api/structure':return self.send(service.structure(parse_qs(url.query)))
                if url.path=='/api/report-events':return self.send({'events':service.store.report_events(int(parse_qs(url.query).get('id',['0'])[0]))})
                if url.path=='/api/tags':return self.send(service.tags_catalog())
                if url.path=='/api/deletion-form':return self.send(service.deletion_form(parse_qs(url.query)))
                if url.path=='/api/new-history':return self.send(service.new_history(parse_qs(url.query)))
                if url.path=='/api/similarity':return self.send(service.similarity(parse_qs(url.query)))
                if url.path=='/api/signals':return self.send(service.signals(parse_qs(url.query)))
                if url.path=='/api/revisions':return self.send(service.revisions(parse_qs(url.query)))
                if url.path=='/api/comparison':return self.send(service.view(parse_qs(url.query)))
                if url.path=='/api/details':return self.send(service.details(parse_qs(url.query)))
                if url.path=='/api/dashboard':
                    from statistics_wr import dashboard
                    q=parse_qs(url.query);return self.send({**dashboard(service,q),'my_help_count':help_wr.mine(service.store,help_wr.local_uid(q.get('actor',['Redaktor A'])[0]))})
                if url.path=='/api/pages':return self.send(service.get(parse_qs(url.query)))
                if url.path=='/api/config':return self.send({'token':service.token,'demo':service.demo,'public_help_notes':service.demo,'reasons':REASONS,'revert_reasons':REVERT_REASONS,'draft_quick_labels':draft_wr.QUICK_LABELS})
                files={'/technical':('templates/technical.html','text/html'),'/technical.js':('static/technical.js','text/javascript'),'/privacy.js':('static/privacy.js','text/javascript'),'/later':('templates/index.html','text/html'),'/my-reports':('templates/index.html','text/html'),'/collaboration.js':('static/collaboration.js','text/javascript'),'/new':('templates/index.html','text/html'),'/about':('templates/about.html','text/html'),'/about.js':('static/about.js','text/javascript'),'/privacy':('templates/privacy.html','text/html'),'/my-help':('templates/index.html','text/html'),'/stats':('templates/dashboard.html','text/html'),'/help':('templates/dashboard.html','text/html'),'/dashboard.js':('static/dashboard.js','text/javascript'),'/':('templates/index.html','text/html'),'/app.js':('static/app.js','text/javascript'),'/style.css':('static/style.css','text/css'),'/share.js':('static/share.js','text/javascript')}
                if url.path in files:
                    name,typ=files[url.path];return self.send((ROOT/name).read_bytes(),typ=typ+'; charset=utf-8')
                self.send({'error':'Nie znaleziono.'},404)
            except ValueError as e:self.send({'error':str(e)},400)
            except Exception as e:self.send({'error':'Nie udało się pobrać danych: '+connection_error(e)},502)
        def do_POST(self):
            if not self.valid_host() or self.headers.get('X-WikiReview-Token')!=service.token:return self.send({'error':'Brak autoryzacji lokalnej.'},403)
            if self.path not in ('/api/action','/api/collaboration'):return self.send({'error':'Nie znaleziono.'},404)
            try:
                length=int(self.headers.get('Content-Length',0))
                if not 0<length<=16000:raise ValueError('Nieprawidłowy rozmiar danych.')
                data=json.loads(self.rfile.read(length))
                if self.path=='/api/collaboration':
                    name=data.get('actor','');uid=help_wr.local_uid(name)
                    return self.send(service.collaboration(data,uid,name,bool(uid and uid!='local-reader')))
                return self.send(service.post(data))
            except (ValueError,TypeError,KeyError) as e:self.send({'error':str(e)},400)
            except Exception:self.send({'error':'Błąd zapisu.'},500)
    return Handler

def main():
    global CA_BUNDLE
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--demo',action='store_true');parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--certifi',action='store_true',help='Użyj publicznych certyfikatów CA z pakietu certifi zamiast magazynu domyślnego')
    parser.add_argument('--check-connection',action='store_true',help='Sprawdź połączenie HTTPS i API bez pobierania kolejki')
    args=parser.parse_args()
    CA_BUNDLE=None
    if args.certifi:
        try:
            import certifi
        except ImportError:
            parser.error('Brak certifi. Zainstaluj: py -m pip install --upgrade certifi')
        CA_BUNDLE=certifi.where()
    if args.check_connection:
        try:
            result=api({'meta':'siteinfo','siprop':'general'})
            print('Połączenie HTTPS i API działa: '+result['query']['general']['sitename'],flush=True)
            return
        except Exception as exc:
            parser.exit(1,'Test połączenia nieudany: '+connection_error(exc)+'\n')
    path=ROOT/('demo.sqlite3' if args.demo else 'wikireview.sqlite3');service=Service(Store(path),args.demo)
    print(f'WikiReview: http://127.0.0.1:{args.port} | '+('DEMO – fikcyjne dane' if args.demo else 'dane Wikipedii'),flush=True)
    with ThreadingHTTPServer(('127.0.0.1',args.port),handler(service)) as server:
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
