# SPDX-License-Identifier: AGPL-3.0-or-later
"""Deletion workflow and independent event ledger. All writes in 0.3.17 are demo-only."""
import json,re
from datetime import datetime,timezone
from urllib.parse import urlsplit
from pathlib import Path
import draft_wr
# Lista CC-BY-SA-4.0 jest oddzielnym plikiem danych; zob. THIRD_PARTY_NOTICES.md.
EK_REASONS = json.loads((Path(__file__).resolve().parent / "third_party" / "ajax_quick_delete_ek_reasons.json").read_text(encoding="utf-8"))["entries"]
TYPES={'article':'artykuły','bio':'biografie','technical':'kwestie techniczne'}
OUTCOMES={'pending':'Oczekujące','deleted':'Usunięto','left':'Pozostawiono (DNU)','untagged':'Zdjęto EK','draft':'Przeniesiono do brudnopisu','dnu':'Przekazano do DNU','other':'Inne rozstrzygnięcie','unknown':'Nieustalone'}
ACTIONS={'draft':'Przeniesione do brudnopisu','ek':'Zgłoszone do EK','dnu':'Zgłoszone do DNU','delete':'Usunięte bezpośrednio'}
PROJECTS=['Historia','Transport','Geografia','Biografie'] # demo only, not a live registry
ROOTS=['Wikipedia:Poczekalnia/'+v for v in TYPES.values()]+['Wikipedia:SDU']
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def init(c,maria=False):
    c.execute('CREATE TABLE IF NOT EXISTS triage_events (pageid BIGINT NOT NULL, rev BIGINT NOT NULL, action VARCHAR(16) NOT NULL, demo INTEGER NOT NULL, created VARCHAR(32), kind VARCHAR(16) NOT NULL, title TEXT NOT NULL, reasons TEXT NOT NULL, metadata TEXT NOT NULL, outcome VARCHAR(16), resolved_at VARCHAR(32), PRIMARY KEY(pageid,rev,action,demo))'+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4' if maria else ''))
    c.execute('CREATE INDEX IF NOT EXISTS triage_period ON triage_events(demo,created,action)')
    c.execute('CREATE INDEX IF NOT EXISTS triage_pending ON triage_events(demo,outcome,created)')
    # Idempotent migration: only records actually surviving in the old demo table.
    if not maria:
        for r in c.execute("SELECT * FROM demo_decisions WHERE decision IN ('draft','ek','dnu','delete') AND reason!='external'"):
            action=r['decision'];kind='redirect' if 303<=r['pageid']<=307 else 'new'
            reasons=[r['reason']] if action=='draft' else ['unknown'] if action=='ek' else []
            c.execute('INSERT OR IGNORE INTO triage_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',(r['pageid'],r['rev'],action,1,r['created'],kind,'',json.dumps(reasons),json.dumps({'legacy':True}), 'pending' if action in ('ek','dnu') else None,None))
def suggestion(p):
    return 'bio' if any(re.match(r'^(?:Kategoria:)?(?:Urodzeni|Zmarli) w ',x) for x in p.get('categories',[])) else 'article'
def discussion_title(title,typ,created=None):
    return 'Wikipedia:Poczekalnia/'+TYPES[typ]+'/'+(created or now())[:10].replace('-',':')+':'+title

def previous(title,fetch):
    out=set();cursor={};seen=set();complete=True
    for _ in range(5):
        d=fetch({'list':'backlinks','bltitle':title,'blnamespace':4,'bllimit':500,**cursor})
        for r in d['query']['backlinks']:
            t=r['title']
            if any(t.startswith(root+'/') for root in ROOTS) and (t.endswith(':'+title) or t.endswith('/'+title)):out.add(t)
        cursor=d.get('continue',{})
        if not cursor:break
        marker=tuple(sorted(cursor.items()))
        if marker in seen:complete=False;break
        seen.add(marker)
    else:complete=not bool(cursor)
    return {'previous':sorted(out,reverse=True),'complete':complete}
def form(p,fetch,demo):
    prev={'previous':['Wikipedia:Poczekalnia/artykuły/2026:10:01:'+p['title']] if p['pageid']==300 else [], 'complete':True} if demo else previous(p['title'],fetch)
    return {**prev,'type':suggestion(p),'projects':PROJECTS if demo else [],'demo':demo,'presets':EK_REASONS}
def validate(p,action,data):
    if action=='draft':
        reasons=data.get('reasons',[data.get('reason')]);allowed=set(draft_wr.REASONS)
        if not isinstance(reasons,list) or not reasons or any(not isinstance(x,str) or x not in allowed for x in reasons):raise ValueError('Nieprawidłowe zalecenia.')
        if data.get('reason') not in reasons:raise ValueError('Niespójne zalecenia.')
        return sorted(set(reasons)),{}
    if action=='ek':
        reason=data.get('ek_reason','unknown')
        if not isinstance(reason,str) or reason not in EK_REASONS+['other','unknown']:raise ValueError('Nieznany powód EK.')
        source=data.get('copyvio','')
        if not isinstance(source,str) or len(source)>1500:raise ValueError('Nieprawidłowy adres źródła.')
        if source and (urlsplit(source).scheme not in ('http','https') or not urlsplit(source).netloc):raise ValueError('Podaj adres HTTP lub HTTPS.')
        return [reason],{} # no persistent source URL or message body
    if action=='dnu':
        typ=data.get('request_type',suggestion(p));projects=data.get('projects',[])
        if typ not in TYPES or not isinstance(projects,list) or any(not isinstance(x,str) or x not in PROJECTS for x in projects):raise ValueError('Nieprawidłowy rodzaj zgłoszenia lub wikiprojekt.')
        return [],{'request_type':typ,'discussion':discussion_title(p['title'],typ),'projects':sorted(set(projects))}
    return [],{}
def record(c,p,action,reasons,metadata,created):
    if action in ACTIONS:
        if c.execute('SELECT 1 FROM triage_events WHERE pageid=? AND rev=? AND action=? AND demo=1',(p['pageid'],p['rev'],action)).fetchone():raise ValueError('Ta wersja była już zgłoszona w demo. Zresetuj demo, aby powtórzyć test.')
        c.execute('INSERT INTO triage_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',(p['pageid'],p['rev'],action,1,created,p.get('kind','new'),p['title'],json.dumps(reasons),json.dumps(metadata,ensure_ascii=False),'pending' if action in ('ek','dnu') else None,None))
    # A review is not evidence that a DNU was closed. A demo deletion/move is an explicit outcome.
    result={'delete':'deleted','draft':'draft','accept':'untagged'}.get(action)
    if result:
        c.execute("UPDATE triage_events SET outcome=?,resolved_at=? WHERE pageid=? AND rev=? AND demo=1 AND outcome='pending' AND action IN ("+ ("'ek'" if action=='accept' else "'ek','dnu'")+")",(result,created,p['pageid'],p['rev']))
def resolve_demo(store,p,action,outcome):
    allowed={'ek':{'untagged','other','unknown','deleted','draft','dnu'},'dnu':{'left','other','unknown','deleted','draft'}}
    if outcome not in allowed.get(action,set()):raise ValueError('Nieprawidłowe rozstrzygnięcie.')
    if outcome=='draft' and p.get('kind')=='redirect':raise ValueError('Przekierowania nie przenosimy do brudnopisu.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        stamp=now()
        if not c.execute("UPDATE triage_events SET outcome=?,resolved_at=? WHERE pageid=? AND rev=? AND demo=1 AND action=? AND outcome='pending'",(outcome,stamp,p['pageid'],p['rev'],action)).rowcount:raise ValueError('Brak oczekującego zgłoszenia.')
        c.execute('DELETE FROM demo_decisions WHERE pageid=? AND rev=? AND stable=0 AND decision=?',(p['pageid'],p['rev'],action))
        if outcome in ('draft','deleted'):
            decision='draft' if outcome=='draft' else 'delete'
            # External simulated resolution changes queue state but is not a WR action.
            # If it was previously reviewed in demo, retain the review count; no pending page remains anyway.
            c.execute('INSERT OR IGNORE INTO demo_decisions(pageid,rev,stable,decision,reason,summary,created) VALUES(?,?,0,?,?,?,?)',(p['pageid'],p['rev'],decision,'external','Symulowane rozstrzygnięcie poza WikiReview',stamp))
            store.close_reports([(p['pageid'],p['rev'],0)],'demo_triaged',c)

def aggregate(store,demo,ps,upper):
    periods=list(ps);zero=lambda keys:{k:{p:0 for p in periods} for k in keys}
    actions=zero(ACTIONS);draft=zero([*draft_wr.REASONS,'wer','editorial','text','future','other','unknown']);ek=zero([*EK_REASONS,'other','unknown']);outcomes={a:zero(OUTCOMES) for a in ('ek','dnu')}
    with store.db() as c:
        # Aggregate identical reason sets and outcomes in SQL; no per-event network/DB reads.
        for period,cut in ps.items():
            sql='SELECT action,reasons,outcome,COUNT(*) AS n FROM triage_events WHERE demo=? AND '+('(created IS NULL OR created<?)' if cut is None else 'created<? AND created>=?')+' GROUP BY action,reasons,outcome'
            args=[int(demo),upper.isoformat(timespec='seconds')]+([cut.isoformat(timespec='seconds')] if cut else [])
            for row in c.execute(sql,args):
                a=row['action'];n=row['n'];actions[a][period]+=n
                if a in ('draft','ek'):
                    dest=draft if a=='draft' else ek
                    for reason in set(json.loads(row['reasons']) or ['unknown']):dest.setdefault(reason,{k:0 for k in periods})[period]+=n
                if a in outcomes:outcomes[a][row['outcome'] or 'unknown'][period]+=n
    return {'actions':actions,'draft_reasons':draft,'ek_reasons':ek,'outcomes':outcomes,'action_labels':ACTIONS,'draft_labels':{**draft_wr.REASONS,'wer':'Problemy z WER (dawne)','editorial':'Problemy redakcyjne (dawne)','text':'Problemy z tekstem (dawne)','future':'Zdarzenie przyszłe (dawne)','other':'Inny powód (dawny)','unknown':'Nieustalony'},'outcome_labels':OUTCOMES}

def demo_pending(store):
    with store.db() as c:
        return [dict(r) for r in c.execute("SELECT pageid,rev,action,title,outcome FROM triage_events WHERE demo=1 AND outcome='pending' ORDER BY created DESC LIMIT 100")]

def dnu_marker(text, discussion):
    # Match the exact dated subpage, not an arbitrary previous discussion or prose.
    sub=discussion.split('/',2)[-1].replace('_',' ')
    text=re.sub(r'<!--.*?-->|<nowiki\b[^>]*>.*?</nowiki\s*>','',text,flags=re.I|re.S)
    results=set()
    for match in re.finditer(r'\{\{\s*(?:Szablon:)?DNU\s*\|([^{}]*)\}\}',text,re.I):
        parts=match.group(1).split('|');state=parts[0].strip().lower()
        params=dict((k.strip().lower(),v.strip().replace('_',' ')) for x in parts[1:] if '=' in x for k,v in [x.split('=',1)])
        if params.get('podstrona') not in (sub,discussion.replace('_',' ')):continue
        status={'zostawiono':'left','usunięto':'deleted','brak wyniku':'other','naprawiono':'other','artykuł':'pending','biografia':'pending','technikalia':'pending'}.get(state)
        if status:results.add(status)
    return next(iter(results)) if len(results)==1 else 'unknown'

def batches(items,n=50):
    items=list(items)
    for i in range(0,len(items),n):yield items[i:i+n]

def public_outcomes(rows,fetch):
    """Read-only conservative reconciliation. No texts persisted. Missing/ambiguous != deletion."""
    pages={};templates={};dnu_text={}
    for group in batches(sorted({r['pageid'] for r in rows})):
        # Query actual page IDs; do not resolve redirects or assume same-title identity.
        ids='|'.join(map(str,group));d=fetch({'pageids':ids,'prop':'info|templates|categories','tllimit':500,'tltemplates':'Szablon:Ek|Szablon:DNU','clcategories':'Kategoria:Ekspresowe kasowanie','cllimit':500})
        for p in d['query']['pages']:
            if p.get('pageid') in group:pages[p['pageid']]=p;templates[p['pageid']]={t['title'].casefold() for t in p.get('templates',[])}|{t['title'].casefold() for t in p.get('categories',[])}
        # Incomplete template lists must not be used to infer absence.
        if d.get('continue'):
            for i in group:templates[i]=None
    titles=set()
    for r in rows:
        if r['action']=='dnu':
            meta=json.loads(r['metadata']);discussion=meta.get('discussion');p=pages.get(r['pageid'],{})
            if discussion and discussion.startswith('Wikipedia:Poczekalnia/'):titles.add(discussion)
            if p.get('ns')==0 and p.get('title'):titles.add('Dyskusja:'+p['title'])
    for group in batches(sorted(titles)):
        d=fetch({'titles':'|'.join(group),'prop':'revisions','rvprop':'content','rvslots':'main'})
        for p in d['query']['pages']:
            rr=p.get('revisions',[]);slot=rr[0].get('slots',{}).get('main',{}) if rr else {}
            if rr and 'texthidden' not in rr[0] and 'texthidden' not in slot and isinstance(slot.get('content'),str):dnu_text[p['title']]=slot['content']
    results=[]
    for r in rows:
        p=pages.get(r['pageid'],{});ts=templates.get(r['pageid']);meta=json.loads(r['metadata']);status='unknown'
        if r['action']=='dnu':
            discussion=meta.get('discussion','');matches={dnu_marker(dnu_text[t],discussion) for t in (discussion,'Dyskusja:'+p.get('title','')) if discussion and t in dnu_text}-{'unknown','pending'}
            if len(matches)==1:status=matches.pop()
            elif len(matches)==0 and ts is not None and 'szablon:dnu' in ts and discussion in dnu_text:status='pending'
        elif p and p.get('ns')==0 and not p.get('missing') and ts is not None:
            if ('szablon:ek' in ts or 'kategoria:ekspresowe kasowanie' in ts):status='pending'
            elif 'szablon:dnu' in ts:status='dnu'
            else:status='untagged'
        elif p and p.get('ns')==2 and '/' in p.get('title',''):status='draft'
        # A delete log must identify the original page and be newer than the request.
        if status=='unknown' and r['action']=='ek' and r['title'] and r['created']:
            d=fetch({'list':'logevents','letype':'delete','letitle':r['title'],'leprop':'ids|type|timestamp','lelimit':50,'ledir':'newer','lestart':r['created'][:19]+'Z'})
            if any(e.get('action')=='delete' and e.get('pageid')==r['pageid'] and e.get('timestamp','')[:19]>=r['created'][:19] and 'actionhidden' not in e and 'titlehidden' not in e for e in d['query']['logevents']):status='deleted'
        results.append((r,status))
    return results

def sync_outcomes(store,fetch,limit=20):
    # A bounded, oldest-checked-first batch; unknown is retried rather than treated as success.
    with store.db() as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM triage_events WHERE demo=0 AND action IN ('ek','dnu') AND outcome IN ('pending','unknown') ORDER BY COALESCE(resolved_at,''),created LIMIT ?",(limit,))]
    if not rows:return 0
    updates=public_outcomes(rows,fetch);stamp=now()
    with store.db() as c:
        for r,status in updates:c.execute("UPDATE triage_events SET outcome=?,resolved_at=? WHERE pageid=? AND rev=? AND action=? AND demo=0 AND outcome IN ('pending','unknown')",(status,stamp,r['pageid'],r['rev'],r['action']))
    return len(updates)


def demo_count(store):
    with store.db() as c:return c.execute('SELECT COUNT(*) AS n FROM triage_events WHERE demo=1').fetchone()['n']
