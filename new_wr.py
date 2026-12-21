# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only first-review queue and public log hints; no Wikimedia writes."""
from datetime import datetime, timezone
import re
from live_views import rendered
from signals_wr import AWARDS, visible_category
KINDS=('new','redirect')
FILTERS=('', 'deleted','draft','returned','restored','unknown')
DRAFT_REASONS={'wer':'Problemy z WER','editorial':'Problemy redakcyjne','text':'Problemy z tekstem','future':'Zdarzenie przyszłe','other':'Inny powód'}
DELETE_REASONS={'ek':'Zgłoś do EK','dnu':'Zgłoś do DNU'}
DEMO=[]
for i,(title,kind,text,visual) in enumerate([
 ('Historia kolei w Beskidach','new',"'''Historia kolei w Beskidach''' – przykładowy artykuł.\n\n== Historia ==\nFikcyjna treść szkoleniowa.\n\n== Przypisy ==\n{{Przypisy}}",'Historia kolei w Beskidach – przykładowy artykuł.\n\nHistoria\nFikcyjna treść szkoleniowa.\n\nPrzypisy'),
 ('Muzeum regionalne w Brzezinach','new',"'''Muzeum regionalne w Brzezinach''' – przykład szkoleniowy.",'Muzeum regionalne w Brzezinach – przykład szkoleniowy.'),
 ('Europejskie szlaki rowerowe','new',"'''Europejskie szlaki rowerowe''' – przykład szkoleniowy.",'Europejskie szlaki rowerowe – przykład szkoleniowy.'),
 ('Kolej w Beskidach','redirect','#PATRZ [[Historia kolei w Beskidach]]',''),
 ('Katowice – tramwaje','redirect','#PATRZ [[Tramwaje w Katowicach]]',''),
 ('Szlak demo – brak celu','redirect','#PATRZ [[Nieistniejący cel demo]]',''),
 ('Podwójne przekierowanie demo','redirect','#PATRZ [[Kolej w Beskidach]]',''),
 ('Pętla demo','redirect','#PATRZ [[Pętla demo]]','')]):
 DEMO.append({'pageid':300+i,'rev':400+i,'stable':0,'title':title,'kind':kind,'since':f'2026-11-{1+i:02d}T12:00:00Z','length':len(text.encode()),'categories':['Kategoria:Transport'] if i in (0,3,4,6) else [],'quality':'','text':text,'visual':visual})

def demo_pages():return [{k:v for k,v in p.items() if k not in ('text','visual')} for p in DEMO]
def demo_meta(p):return {'delta':p['length'],'edit_count':1,'author_count':1,'authors':['Autor demo 1' if p['pageid']%2==0 else 'Autor demo 2'],'authors_hidden':False,'complete':True}

def pending(fetch,limit=None,kind=None):
    # Generator is confirmed by plwiki paraminfo. Latest public revision timestamp is a conservative age proxy; creation time requires individual history reads.
    args={'generator':'unreviewedpages','gurnamespace':0,'gurfilterlevel':0,'gurfilterredir':{'new':'nonredirects','redirect':'redirects'}.get(kind,'all'),'gurlimit':min(limit or 50,50),'prop':'info|flagged|categories|revisions','cllimit':500,'clprop':'hidden','rvprop':'ids|timestamp'}
    result={};cursor={};seen=set()
    while True:
        d=fetch({**args,**cursor})
        for p in d.get('query',{}).get('pages',[]):
            if not p.get('pageid') or p.get('ns')!=0 or 'missing' in p or (p.get('flagged') or {}).get('stable_revid'):continue
            v=result.setdefault(p['pageid'],{'pageid':p['pageid'],'stable':0,'categories':set(),'awards':set()})
            v['categories'].update(c['title'] for c in p.get('categories',[]) if visible_category(c))
            v['awards'].update(AWARDS[c['title']] for c in p.get('categories',[]) if c['title'] in AWARDS)
            if p.get('lastrevid'):v.update(title=p['title'],rev=p['lastrevid'],length=p.get('length',0),kind='redirect' if 'redirect' in p else 'new')
            for r in p.get('revisions',[]):
                if r.get('revid')==v.get('rev') and r.get('timestamp'):v['since']=r['timestamp']
        cursor=d.get('continue',{})
        if not cursor or (limit and len(result)>=limit and 'clcontinue' not in cursor):break
        marker=tuple(sorted(cursor.items()))
        if marker in seen:raise ValueError('Powtórzona kontynuacja nowych stron.')
        seen.add(marker)
    out=[]
    for p in result.values():
        if not p.get('rev') or not p.get('since') or (kind and p.get('kind')!=kind):continue
        awards=p.pop('awards');p['quality']='anm' if 'anm' in awards else 'da' if 'da' in awards else '';p['categories']=sorted(p['categories']);p['age_proxy']=True;out.append(p)
    return sorted(out,key=lambda p:p['since'])[:limit]

def verify_public(p,fetch):
    d=fetch({'prop':'revisions','revids':p['rev'],'rvprop':'ids|sha1'})
    if not any(r.get('revid')==p['rev'] and r.get('sha1') and 'sha1hidden' not in r and 'texthidden' not in r for page in d.get('query',{}).get('pages',[]) if page.get('pageid')==p['pageid'] for r in page.get('revisions',[])):raise ValueError('Treść wersji niedostępna publicznie.')

def public_text(p,fetch):
    d=fetch({'prop':'revisions','revids':p['rev'],'rvprop':'ids|content','rvslots':'main'})
    for page in d.get('query',{}).get('pages',[]):
        if page.get('pageid')!=p['pageid']:continue
        for r in page.get('revisions',[]):
            s=r.get('slots',{}).get('main',{})
            if r.get('revid')==p['rev'] and 'texthidden' not in r and 'texthidden' not in s and isinstance(s.get('content'),str):return s['content']
    raise ValueError('Treść wersji niedostępna publicznie.')

def redirect_target(text):
    m=re.match(r'^\s*#(?:redirect|patrz|przekieruj)\s*\[\[([^\[\]|]+)(?:\|[^\]]*)?\]\]',text,re.I)
    return m.group(1).strip() if m else None

def redirect_check(text,fetch,source=None):
    target=redirect_target(text)
    if not target:return {'target':None,'status':'unknown'}
    title=target.split('#',1)[0].strip()
    if not title:return {'target':target,'status':'unknown'}
    if source and title.replace('_',' ') == source.replace('_',' '):return {'target':target,'status':'loop'}
    # No article content; resolve only the destination chain. A missing terminal can also be double.
    q=fetch({'titles':title,'redirects':1,'prop':'info'}).get('query',{})
    chain=q.get('redirects',[]);pages=q.get('pages',[])
    if not pages:status='unknown' # MW may return no pages for circular chains
    elif any('missing' in p or 'invalid' in p for p in pages):status='missing'
    elif chain:status='double'
    else:status='exists'
    if chain:
        nodes=[x.get('from') for x in chain]+[chain[-1].get('to')]
        if len(set(nodes))<len(nodes) or (source and source in nodes):status='loop'
    return {'target':target,'status':status,'section_unchecked':'#' in target}

def view(p,fetch,demo,mode):
    if demo:
        x=next(x for x in DEMO if x['pageid']==p['pageid']);text=x['text'];visual=x['visual']
        if p['kind']=='redirect':return {'text':text,'redirect':{'target':redirect_target(text),'status':{303:'exists',304:'exists',305:'missing',306:'double',307:'loop'}[p['pageid']]}}
        return {'text':text} if mode=='code' else {'visual':visual} if mode=='visual' else {'text':text,'visual':visual}
    if p['kind']=='redirect' or mode in ('code','both'):
        text=public_text(p,fetch)
        if p['kind']=='redirect':return {'text':text,'redirect':redirect_check(text,fetch,p['title'])}
    out={'text':text} if mode in ('code','both') else {}
    if mode in ('visual','both'):
        if mode=='visual':
            verify_public(p,fetch)
        x=fetch({'action':'parse','oldid':p['rev'],'prop':'text|revid','disableeditsection':1}).get('parse',{})
        if x.get('pageid')!=p['pageid'] or x.get('revid')!=p['rev'] or not isinstance(x.get('text'),str):raise ValueError('Nie można odczytać wersji.')
        out['visual']=rendered(x['text'])[1]
        from rich_views import parse_rich
        out['visual_tree']=parse_rich(x['text'])
    return out

def draft_title(title):return isinstance(title,str) and (title.startswith('Wikipedysta:') or title.startswith('Wikipedystka:') or title.startswith('Użytkownik:')) and '/' in title

def history(p,fetch,demo=False):
    if demo:
        events=([{'kind':'deleted','date':'2026-11-25','comment':'Przykładowy powód usunięcia','id':None},{'kind':'draft','date':'2026-12-03','comment':'Przykładowe przeniesienie','id':None},{'kind':'returned','date':'2026-12-12','comment':'Przykładowy powrót','id':None}] if p['pageid']==300 else [])
        return {'events':events,'complete':True,'flags':sorted({e['kind'] for e in events})}
    # Query the title and public move records of the current page; reverse move records are followed via known source titles only.
    events=[];complete=True;seen=set();titles=[p['title']];visited=set()
    while titles and len(visited)<4:
        title=titles.pop(0)
        if title in visited:continue
        visited.add(title)
        for typ in (('delete','move') if title==p['title'] else ('move',)):
            cursor={}
            for _ in range(2):
                d=fetch({'list':'logevents','letype':typ,'letitle':title,'leprop':'ids|title|type|timestamp|comment|details','lelimit':50,**cursor})
                for r in d.get('query',{}).get('logevents',[]):
                    if 'actionhidden' in r or 'suppressed' in r or not r.get('logid') or r['logid'] in seen:continue
                    kind=None;dest=r.get('params',{}).get('target_title','');src=r.get('title','')
                    if typ=='delete':kind={'delete':'deleted','restore':'restored'}.get(r.get('action'))
                    elif r.get('action') in ('move','move_redir') and draft_title(dest) and src==p['title']:kind='draft';titles.append(dest)
                    elif r.get('action') in ('move','move_redir') and draft_title(src) and dest==p['title']:kind='returned'
                    if kind:seen.add(r['logid']);events.append({'kind':kind,'date':r.get('timestamp',''),'comment':r.get('comment','') if 'commenthidden' not in r else '', 'id':r['logid']})
                cursor=d.get('continue',{})
                if not cursor:break
            if cursor:complete=False
    # Incoming moves may be indexed by original title; report this limitation rather than certify absence.
    return {'events':sorted(events,key=lambda e:e['date'],reverse=True),'flags':sorted({e['kind'] for e in events}),'complete':False,'limited':not complete or bool(titles)}
