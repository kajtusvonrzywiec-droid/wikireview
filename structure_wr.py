# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded heuristics for structural changes, no ML, no classification of quality.
The output contains counts only, keyed by exact revisions and algorithm version.
"""
import re,time,threading
from collections import Counter,OrderedDict
from live_views import verify_public
from performance_wr import METRICS
VERSION=1
MAX_CHARS=240_000  # pilot guardrail; benchmarked separately, not an API limit
TTL=600
IGNORE=re.compile(r'<!--.*?(?:-->|$)|<(nowiki|pre|syntaxhighlight|source|math|code)\b[^<>]*>.*?(?:</\1[ \t]*>|$)',re.I|re.S)
REF_TAG=re.compile(r'<(/?)ref\b[^<>]*>',re.I)
LINK=re.compile(r'\[\[([^\[\]\n|]+)(?:\|[^\[\]\n]*)?\]\]')
URL=re.compile(r'https?://[^\s<>\[\]{}|"\']+',re.I)
TEMPLATE=re.compile(r'\{\{([^{}|\n]+)(?=[|}])')
HEADING=re.compile(r'^[ \t]*={2,6}[ \t]*(.*?)[ \t]*={2,6}[ \t]*$',re.M)
NUMBER=re.compile(r'(?<!\w)\d+(?:[.,]\d+)?(?!\w)')
ISSUES={'dopracować','bez źródeł','fakt','źródła','npov','nierzetelne źródła','do weryfikacji','nieency','reklama','ek','dnu','stub','zalążek','nieaktualne'}
def norm(s):return ' '.join(s.replace('_',' ').split()).casefold()
def count_delta(a,b):return {'added':sum((b-a).values()),'removed':sum((a-b).values())}
def parse_refs(text):
    # Single pass, even on malicious/unbalanced markup. Preserve all non-ref text.
    counts=Counter();chunks=[];end=0;opened=None;malformed=False
    for m in REF_TAG.finditer(text):
        if m.group(1):
            if opened is None:malformed=True;continue
            counts[norm(text[opened:m.end()])]+=1;chunks.append(text[end:opened]);end=m.end();opened=None
        elif m.group(0).rstrip().endswith('/>'):
            if opened is not None:malformed=True;continue
            counts[norm(m.group(0))]+=1;chunks.append(text[end:m.start()]);end=m.end()
        else:
            if opened is not None:malformed=True
            else:opened=m.start()
    if opened is not None:malformed=True
    chunks.append(text[end:])
    return counts,''.join(chunks),malformed

def infoboxes(text):
    # Collect balanced, explicitly named infobox invocations including parameters.
    # No template expansion or type inference.
    stack=[];out=Counter();max_depth=64;overflow=0
    for m in re.finditer(r'\{\{|\}\}',text):
        if m.group(0)=='{{':
            if overflow or len(stack)>=max_depth:overflow+=1;continue
            stack.append(m.start())
        elif overflow:overflow-=1
        elif stack:
            start=stack.pop()
            name=re.match(r'\{\{([^{}|\n]{1,120})(?=[|}])',text[start:start+125])
            if name and re.search(r'\binfobo(?:x|ks)\b',norm(name.group(1)),re.I):
                out[norm(text[start:m.end()])]+=1
    return out

def extract(text):
    text=IGNORE.sub('',text)
    refs,plain,malformed=parse_refs(text)
    links=Counter();cats=Counter()
    for x in LINK.finditer(text):
        value=norm(x.group(1))
        if value.startswith(('kategoria:','category:')):cats[value]+=1
        else:links[value]+=1
    urls=Counter(URL.findall(text))
    names=Counter(norm(m.group(1)).removeprefix('szablon:') for m in TEMPLATE.finditer(text))
    headings=Counter(norm(x) for x in HEADING.findall(text))
    # Strip simple templates, links retain visible anchor text or target.
    plain=re.sub(r'\{\{[^{}]*\}\}','',plain)
    plain=re.sub(r'\[\[([^\[\]\n]+)\]\]',lambda m: '' if norm(m.group(1)).startswith(('kategoria:','category:','plik:','file:','grafika:')) else m.group(1).split('|')[-1],plain)
    plain=URL.sub('',plain)
    stripped=re.sub(r"'{2,5}",'',plain)
    nums=Counter(NUMBER.findall(stripped))
    # Heuristic: prose-like lines, not a proof of absent sourcing or new facts.
    prose=Counter(norm(line) for line in text.splitlines() if not re.match(r'^\s*(?:[=*#:;|!]|\{\{|\[\[(?:Kategoria|Category|Plik|File):)',line,re.I) and len(line.split())>=5)
    without=Counter(norm(line) for line in text.splitlines() if norm(line) in prose and not re.search(r'<ref\b',line,re.I))
    return {'references':refs,'links':links,'categories':cats,'urls':urls,'templates':names,'infoboxes':infoboxes(text),'headings':headings,'numbers':nums,'issue_templates':Counter({k:v for k,v in names.items() if k in ISSUES}),'prose':prose,'without_refs':without,'plain':norm(stripped),'malformed':malformed}

def analyze(old,new):
    if len(old)+len(new)>MAX_CHARS:return {'status':'partial','reason':'size','version':VERSION}
    a,b=extract(old),extract(new)
    changes={k:count_delta(a[k],b[k]) for k in ('references','links','categories','urls','templates','infoboxes','headings','numbers','issue_templates','prose')}
    # A same-count modification may still appear as one removal and one addition.
    # Do not call these actual new sentences or missing citations.
    return {'status':'partial' if a['malformed'] or b['malformed'] else 'complete','reason':'markup' if a['malformed'] or b['malformed'] else None,'version':VERSION,'changes':changes,'new_prose_without_ref':sum((b['without_refs']-a['without_refs']).values()),'same_plain':a['plain']==b['plain'],'identical':old==new,'net_bytes':len(new.encode())-len(old.encode())}

class Cache:
    def __init__(self):
        self.lock=threading.Lock();self.raw=OrderedDict();self.results=OrderedDict();self.keys=[threading.Lock() for _ in range(32)];self.work=threading.Lock()
    @staticmethod
    def key(p):return (p['pageid'],p['rev'],p['stable'])
    def retain(self,keys):
        with self.lock:
            self.raw=OrderedDict((k,v) for k,v in self.raw.items() if k in keys)
            self.results=OrderedDict((k,v) for k,v in self.results.items() if k[:3] in keys)
    def purge(self):
        now=time.monotonic()
        for d in (self.raw,self.results):
            for k in list(d):
                if now-d[k][0]>=TTL:d.pop(k,None)
    def drop(self,k):
        with self.lock:
            self.raw.pop(k,None);self.results.pop((*k,VERSION),None)
    def pair_fetch(self,p,fetch,params):
        """Share exact current-pair content with ordinary wikicode diff/similarity. Never cache history batches."""
        key=self.key(p)
        if params.get('rvprop')!='ids|content' or params.get('rvslots')!='main' or set(str(params.get('revids','')).split('|'))!={str(p['stable']),str(p['rev'])}:return fetch(params)
        with self.keys[hash(key)%len(self.keys)]:
            with self.lock:
                self.purge();item=self.raw.get(key)
            if item:
                try:verify_public(p,fetch)
                except Exception:self.drop(key);raise
                METRICS.add('structure_raw_hit');return item[1]
            d=fetch(params);texts=self.texts(p,d)
            if texts is not None and sum(map(len,texts))<=MAX_CHARS:
                # Store only sanitized public content payload, no unrelated metadata.
                safe={'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':rid,'slots':{'main':{'content':txt,'contentmodel':'wikitext'}}} for rid,txt in zip((p['stable'],p['rev']),texts)]}]}}
                with self.lock:
                    self.raw[key]=(time.monotonic(),safe)
                    while len(self.raw)>8:self.raw.popitem(last=False)
            METRICS.add('structure_raw_miss');return d
    @staticmethod
    def texts(p,d):
        found={}
        for page in d.get('query',{}).get('pages',[]):
            if page.get('pageid')!=p['pageid'] or 'missing' in page:continue
            for r in page.get('revisions',[]):
                slot=r.get('slots',{}).get('main',{});txt=slot.get('content')
                if isinstance(txt,str) and 'texthidden' not in r and 'texthidden' not in slot and slot.get('contentmodel','wikitext')=='wikitext':found[r['revid']]=txt
        if p['stable'] in found and p['rev'] in found:return found[p['stable']],found[p['rev']]
    def get(self,p,fetch,demo_text=None):
        key=self.key(p);k=(*key,VERSION)
        # One optional computation at a time; don't queue up expensive work.
        if not self.work.acquire(blocking=False):return {'status':'busy'}
        try:
            with self.lock:self.purge();hit=self.results.get(k)
            if hit:
                if demo_text is None:
                    try:verify_public(p,fetch)
                    except Exception:self.drop(key);raise
                METRICS.add('structure_hit');return hit[1]
            t=time.perf_counter()
            if demo_text is not None:texts=demo_text()
            else:
                d=self.pair_fetch(p,fetch,{'prop':'revisions','revids':f"{p['stable']}|{p['rev']}",'rvprop':'ids|content','rvslots':'main'})
                texts=self.texts(p,d)
                if texts is None:raise ValueError('Nie można odczytać obu publicznych wersji wikikodu.')
            result=analyze(*texts)
            with self.lock:
                self.results[k]=(time.monotonic(),result)
                while len(self.results)>256:self.results.popitem(last=False)
            METRICS.add('structure_miss');METRICS.add('structure_ms',round((time.perf_counter()-t)*1000,3))
            return result
        finally:self.work.release()
