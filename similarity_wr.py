# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only, bounded comparison of directional edit fragments with tagged reverts.
No author scoring, no persistent source text or signatures. Pilot limits are not API quotas.
"""
from collections import OrderedDict
from datetime import datetime
from difflib import SequenceMatcher
import re, time
from threading import Lock
from performance_wr import METRICS

VERSION=1
FILTERS=('', 'exact','high','any','none','unknown','partial')
TTL=600  # same freshness window as existing history signal
MAX_RESULTS=256
MAX_REVERTS=4
MAX_CHARS=250_000
MAX_WORK=2_000_000
MAX_TOKENS=12_000
TOKEN=re.compile(r'\[\[[^\]\n]{1,300}\]\]|https?://[^\s<>\[\]"\']+|\w+|[^\w\s]',re.UNICODE)

class Limit(Exception):pass

def tokens(text):return TOKEN.findall(text)
def meaningful(seq):
    return sum(bool(re.search(r'\w',t)) for t in seq)>=4 or any(t.startswith(('[[','http://','https://')) for t in seq)

def changes(old,new):
    """Return direction-specific changed token runs; never compare unchanged context."""
    if max(len(old),len(new))>MAX_CHARS:raise Limit()
    a,b=old.splitlines(),new.splitlines();budget=MAX_WORK;token_budget=MAX_TOKENS;out={'added':[],'removed':[]}
    if len(a)*len(b)>budget:raise Limit()
    budget-=len(a)*len(b)
    for tag,i,j,k,l in SequenceMatcher(None,a,b,autojunk=True).get_opcodes():
        if tag=='equal':continue
        x,y=tokens('\n'.join(a[i:j])),tokens('\n'.join(b[k:l]))
        if len(x)*len(y)>budget or len(x)+len(y)>token_budget:raise Limit()
        token_budget-=len(x)+len(y)
        budget-=len(x)*len(y)
        for op,m,n,o,p in SequenceMatcher(None,x,y,autojunk=True).get_opcodes():
            if op=='equal':continue
            if m<n and meaningful(x[m:n]):out['removed'].append(tuple(x[m:n]))
            if o<p and meaningful(y[o:p]):out['added'].append(tuple(y[o:p]))
    if sum(map(len,out.values()))>100:raise Limit()
    return out

def grams(s):
    s=tuple(t.casefold() for t in s)
    return set(zip(s,s[1:],s[2:]))

def excerpt(seq):
    text=' '.join(seq)
    return text if len(text)<=500 else text[:500]+'…'

def match_changes(current,previous):
    """Exact fragment (whitespace-normalized), else trigram Dice. Not a probability."""
    best=None
    for direction in ('added','removed'):
        left=current[direction];right=previous[direction]
        if not left or not right:continue
        # Precompute once; cap pair count and never run an unbounded fuzzy diff.
        if len(left)*len(right)>2500:raise Limit()
        prepared=[(r,grams(r)) for r in right]
        for a in left:
            ga=grams(a)
            for b,gb in prepared:
                exact=a==b
                if not exact and (len(ga)<3 or len(gb)<3):continue
                score=100 if exact else round(200*len(ga&gb)/(len(ga)+len(gb)))
                if not exact and score<55:continue
                candidate={'exact':exact,'score':score,'direction':direction,'current_fragment':excerpt(a),'previous_fragment':excerpt(b)}
                if best is None or (exact,score)>(best['exact'],best['score']):best=candidate
                if exact:return best
    return best

def content(pageid,ids,fetch):
    result={}
    d=fetch({'prop':'revisions','revids':'|'.join(map(str,sorted(set(ids)))),'rvprop':'ids|content','rvslots':'main'})
    for page in d.get('query',{}).get('pages',[]):
        if page.get('pageid')!=pageid or 'missing' in page:continue
        for r in page.get('revisions',[]):
            slot=r.get('slots',{}).get('main',{});txt=slot.get('content')
            if r.get('revid') in ids and isinstance(txt,str) and 'texthidden' not in r and 'texthidden' not in slot and slot.get('contentmodel','wikitext')=='wikitext':result[r['revid']]=txt
    return result

def public(pageid,ids,fetch):
    if not ids:return True
    d=fetch({'prop':'revisions','revids':'|'.join(map(str,sorted(set(ids)))),'rvprop':'ids|sha1'})
    visible={r['revid'] for page in d.get('query',{}).get('pages',[]) if page.get('pageid')==pageid and 'missing' not in page for r in page.get('revisions',[]) if r.get('sha1') and 'sha1hidden' not in r and 'texthidden' not in r}
    return set(ids)<=visible

def candidates(p,history):
    # Only reverts before the first pending edit, not operations in the current range.
    since=datetime.fromisoformat(p['since'].replace('Z','+00:00'))
    entries=[r for r in history['entries'] if r.get('revert') and datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))<since]
    valid=[r for r in entries if type(r.get('parent')) is int and r['parent']>0 and type(r.get('rev')) is int and r['rev']>0]
    complete=bool(history['complete'] and history['counts']['90']<=len(history['entries']) and len(valid)==len(entries) and len(valid)<=MAX_REVERTS)
    return valid[:MAX_REVERTS],complete

def analyze(p,history,fetch,current=None):
    entries,complete=candidates(p,history);ids={p['stable'],p['rev']};checked=0;best=None
    if not entries:return {'status':'none' if complete else 'partial','complete':complete,'checked':0,'match':None,'ids':[]}
    try:
        if current is None:
            txt=content(p['pageid'],ids,fetch)
            if not ids<=txt.keys():raise Limit()
            current=changes(txt[p['stable']],txt[p['rev']])
    except Limit:return {'status':'partial','complete':False,'checked':0,'match':None,'ids':[]}
    # Fetch two reverts at a time; only a bounded pair of excerpts may stay in RAM.
    for pos in range(0,len(entries),2):
        batch=entries[pos:pos+2];wanted={r[k] for r in batch for k in ('rev','parent')}
        txt=content(p['pageid'],wanted,fetch)
        for r in batch:
            pair={r['rev'],r['parent']}
            if not pair<=txt.keys():complete=False;continue
            try:
                # Invert the revert: what it removed is what was previously added.
                previous=changes(txt[r['rev']],txt[r['parent']]);m=match_changes(current,previous)
            except Limit:complete=False;continue
            checked+=1;ids.update(pair)
            if m and (best is None or (m['exact'],m['score'])>(best['exact'],best['score'])):
                best={**m,'revert':r['rev'],'parent':r['parent'],'timestamp':r['timestamp']}
    status=('exact' if best['exact'] else 'high' if best['score']>=75 else 'similar') if best else ('none' if complete else 'partial')
    return {'status':status,'complete':complete,'checked':checked,'match':best,'ids':sorted(ids)}

def demo(p,view):
    # Fictional examples, no links to real revisions. No fake Wikipedia calls.
    a,b=view['old_text'],view['new_text'];current=changes(a,b)
    if p['pageid']==100:previous=changes(a,b)
    elif p['pageid']==102:previous=changes(a,b.replace('bezsprzecznie','zdecydowanie'))
    else:previous={'added':[],'removed':[]}
    m=match_changes(current,previous)
    if m:m.update({'timestamp':'2026-10-25T12:00:00Z','revert':None,'parent':None})
    return {'status':('exact' if m['exact'] else 'high' if m['score']>=75 else 'similar') if m else 'none','complete':True,'checked':1 if p['pageid'] in (100,102) else 0,'match':m,'ids':[]}

def matches(value,criterion):
    if not criterion:return True
    if criterion=='unknown':return value is None
    if value is None:return False
    state=value['status']
    if criterion=='any':return state in ('exact','high','similar')
    if criterion=='high':return state in ('exact','high')
    if criterion=='partial':return not value['complete']
    return state==criterion

class Cache:
    def __init__(self):self.lock=Lock();self.items=OrderedDict();self.locks=[Lock() for _ in range(32)];self.work=Lock()
    def key(self,p):return (p['pageid'],p['rev'],p['stable'],VERSION)
    def get(self,p):
        with self.lock:
            k=self.key(p);v=self.items.get(k)
            if v and time.monotonic()-v[0]<TTL:self.items.move_to_end(k);return v[1]
            self.items.pop(k,None);return None
    def put(self,p,v):
        with self.lock:
            k=self.key(p);t=time.monotonic();self.items=OrderedDict((key,item) for key,item in self.items.items() if t-item[0]<TTL);self.items[k]=(t,v);self.items.move_to_end(k)
            while len(self.items)>MAX_RESULTS:self.items.popitem(last=False)
    def drop(self,p):
        with self.lock:self.items.pop(self.key(p),None)
    def retain(self,keys):
        with self.lock:self.items=OrderedDict((k,v) for k,v in self.items.items() if k[:3] in keys and time.monotonic()-v[0]<TTL)
    def snapshot(self):
        with self.lock:
            t=time.monotonic();self.items=OrderedDict((k,v) for k,v in self.items.items() if t-v[0]<TTL)
            return {k[:3]:v[1] for k,v in self.items.items()}
