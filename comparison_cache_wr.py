# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded in-process cache; no persistent copies of revision text."""
import json
import time
import zlib
from collections import OrderedDict
from threading import Lock

TTL=1800

class ByteCache:
    """LRU with a compressed byte budget and a bounded uncompressed entry size.
    Callers serialize access with a lock, and revalidate public visibility.
    """
    def __init__(self,budget,max_entry=12*1024*1024):
        self.budget=budget;self.max_entry=max_entry;self.bytes=0;self.data=OrderedDict()
    def __len__(self):return len(self.data)
    def get(self,key,default=None):
        item=self.data.get(key)
        if item is None:return default
        if time.monotonic()-item[0]>=TTL:self.pop(key,None);return default
        self.data.move_to_end(key)
        return item[0],json.loads(zlib.decompress(item[1]))
    def __setitem__(self,key,item):
        stamp,value=item
        raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()
        if len(raw)>self.max_entry:return
        packed=zlib.compress(raw,3);weight=len(packed)+256
        if weight>self.budget:return
        self.pop(key,None)
        self.data[key]=(stamp,packed,weight);self.bytes+=weight
        while self.bytes>self.budget:
            k=next(iter(self.data));self.pop(k)
    def move_to_end(self,key):self.data.move_to_end(key)
    def pop(self,key,default=None):
        item=self.data.pop(key,None)
        if item is not None:self.bytes-=item[2]
        return default
    def retain(self,predicate):
        for key in list(self.data):
            if not predicate(key):self.pop(key)
    def fresh(self,key,ttl=TTL):
        item=self.data.get(key)
        if item is None:return False
        if time.monotonic()-item[0]>=ttl:self.pop(key);return False
        return True

class RevisionCache:
    """Share raw text and parsed HTML by individual revision across pairs.
    All reuse of raw text is checked against the public revision API. Parsed HTML
    is used only after live_views/new_wr has validated the requested revision(s).
    """
    def __init__(self,budget=16*1024*1024):
        self.cache=ByteCache(budget);self.lock=Lock()
    def drop_pages(self,ids):
        with self.lock:self.cache.retain(lambda k:k[0] not in ids)
    def fetch(self,p,fetch,params):
        pid=p['pageid']
        if params.get('action')=='parse' and params.get('prop')=='text|revid' and params.get('disableeditsection')==1:
            rid=params.get('oldid');key=(pid,rid,'html')
            with self.lock:item=self.cache.get(key)
            if item:return item[1]
            response=fetch(params);parsed=response.get('parse',{})
            if parsed.get('pageid')==pid and parsed.get('revid')==rid and isinstance(parsed.get('text'),str):
                with self.lock:self.cache[key]=(time.monotonic(),{'parse':{k:parsed[k] for k in ('pageid','revid','text')}})
            return response
        if params.get('rvprop')!='ids|content' or params.get('rvslots')!='main' or not params.get('revids'):return fetch(params)
        try:ids=[int(x) for x in str(params['revids']).split('|')]
        except ValueError:return fetch(params)
        if set(ids)!={p['stable'],p['rev']} and ids!=[p['rev']]:return fetch(params)
        found={}
        with self.lock:
            for rid in ids:
                item=self.cache.get((pid,rid,'code'))
                if item:found[rid]=item[1]
        if found:
            try:
                from live_views import verify_public
                if p['stable']:verify_public(p,fetch)
                else:
                    from new_wr import verify_public
                    verify_public(p,fetch)
            except Exception:
                self.drop_pages({pid});raise
        missing=[rid for rid in ids if rid not in found]
        if missing:
            response=fetch({**params,'revids':'|'.join(map(str,missing))})
            if 'warnings' in response or 'error' in response:return response
            for page in response.get('query',{}).get('pages',[]):
                if page.get('pageid')!=pid or 'missing' in page:continue
                for r in page.get('revisions',[]):
                    rid=r.get('revid');slot=r.get('slots',{}).get('main',{})
                    if rid not in missing or 'texthidden' in r or 'texthidden' in slot or not isinstance(slot.get('content'),str) or slot.get('contentmodel','wikitext')!='wikitext':continue
                    safe={'revid':rid,'slots':{'main':{'content':slot['content'],'contentmodel':'wikitext'}}};found[rid]=safe
                    with self.lock:self.cache[(pid,rid,'code')]=(time.monotonic(),safe)
            # Preserve the API response when no previous content was reused, including errors.
            if len(missing)==len(ids):return response
        return {'query':{'pages':[{'pageid':pid,'revisions':[found[rid] for rid in ids if rid in found]}]}}
