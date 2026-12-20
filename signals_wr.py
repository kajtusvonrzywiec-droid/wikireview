# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded, read-only revision signals. Unknown results must not become negatives."""
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
import re, json
AWARDS={'Kategoria:Dobre Artykuły':'da','Kategoria:Artykuły na Medal':'anm'}
def visible_category(item):
    # formatversion=2 uses booleans; legacy JSON omits false and uses "" for true.
    # Awards are tracked separately even when hidden, not as topical categories.
    return item.get('hidden',False) is False and item['title'] not in AWARDS

QUALITY=('', 'awarded','da','anm','none')
HISTORY=('', '7','30','90','vandalism')
DEMO_TAGS={'newcomer task':'Zadanie nowicjusza','newcomer task add link':'Zasugerowano edycję: dodanie linków','visualeditor':'Edytor wizualny','mobile edit':'Edycja mobilna','mw-undo':'Anulowanie edycji'}
REVERT_TAGS={'mw-undo','mw-rollback','mw-manual-revert'}
VANDAL=re.compile(r'\bwandali(?:zm\w*|z(?:a|e)\w*)\b',re.I)

def tag_filter(raw):
    if not raw:return set()
    if not isinstance(raw,str) or len(raw)>255:raise ValueError('Nieprawidłowe znaczniki.')
    try:items=json.loads(raw)
    except (ValueError,TypeError):raise ValueError('Nieprawidłowe znaczniki.')
    if not isinstance(items,list) or len(items)>10 or any(not isinstance(x,str) or not x or len(x)>100 or any(ord(c)<32 for c in x) for x in items):raise ValueError('Wybierz maksymalnie 10 znaczników.')
    return set(items)

class Plain(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.out=[]
    def handle_data(self,d):self.out.append(d)

def tag_catalog(fetch):
    out={};cursor={};seen=set()
    for _ in range(10):
        d=fetch({'list':'tags','tglimit':500,'tgprop':'displayname|active',**cursor})
        for item in d['query']['tags']:
            name=item.get('name');label=item.get('displayname')
            if not isinstance(name,str) or not name or len(name)>100 or label is False:continue
            parser=Plain();parser.feed(label if isinstance(label,str) else name)
            out[name]=''.join(parser.out).strip() or name
        cursor=d.get('continue',{})
        if not cursor:return out
        marker=tuple(sorted(cursor.items()))
        if marker in seen:break
        seen.add(marker)
    raise ValueError('Niepełny katalog znaczników.')

def recent_history(p,fetch,stamp=None):
    stamp=stamp or datetime.now(timezone.utc);cut=stamp-timedelta(days=90);cursor={};seen=set();found={};complete=False
    for _ in range(3):
        d=fetch({'prop':'revisions','pageids':p['pageid'],'rvstart':stamp.strftime('%Y-%m-%dT%H:%M:%SZ'),'rvend':cut.strftime('%Y-%m-%dT%H:%M:%SZ'),'rvdir':'older','rvlimit':500,'rvprop':'ids|timestamp|tags|comment',**cursor})
        if 'warnings' in d or 'error' in d:raise ValueError('Niepełna historia artykułu.')
        pages=[x for x in d['query']['pages'] if x.get('pageid')==p['pageid'] and 'missing' not in x]
        if not pages:raise ValueError('Nie można odczytać historii artykułu.')
        for r in pages[0].get('revisions',[]):
            tags=set(r.get('tags',[]));revert=bool(tags&REVERT_TAGS);reverted='mw-reverted' in tags
            if not (revert or reverted):continue
            t=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
            if not cut<=t<=stamp:continue
            comment=r.get('comment','') if 'commenthidden' not in r else ''
            found[r['revid']]={'rev':r['revid'],'parent':r.get('parentid'),'timestamp':r['timestamp'],'revert':revert,'reverted':reverted,'vandalism':revert and bool(VANDAL.search(comment))}
        cursor=d.get('continue',{})
        if not cursor:complete=True;break
        marker=tuple(sorted(cursor.items()))
        if marker in seen:break
        seen.add(marker)
    return summarize_history(list(found.values()),stamp,complete)

def summarize_history(entries,stamp,complete=True):
    def within(r,n):return datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))>=stamp-timedelta(days=n)
    return {'complete':complete,'counts':{str(n):sum(r['revert'] and within(r,n) for r in entries) for n in (7,30,90)},'reverted30':sum(r['reverted'] and within(r,30) for r in entries),'vandalism':sum(r['vandalism'] for r in entries),'vandalism30':sum(r['vandalism'] and within(r,30) for r in entries),'entries':sorted((r for r in entries if r['revert']),key=lambda r:r['timestamp'],reverse=True)[:12]}

def demo_history(p,stamp=None):
    stamp=stamp or datetime.now(timezone.utc);n={100:5,101:1,102:3}.get(p['pageid'],0)
    return summarize_history([{'rev':p['pageid']*100+i,'parent':None,'timestamp':(stamp-timedelta(days=2+i*6)).isoformat(),'revert':True,'reverted':False,'vandalism':p['pageid']==100 and i<3} for i in range(n)],stamp)

def quality_matches(actual,wanted):
    return not wanted or (actual is not None and (actual in ('da','anm') if wanted=='awarded' else actual==('' if wanted=='none' else wanted)))
