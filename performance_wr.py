# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded non-content cache and opt-in server-side pagination. No user activity logs."""
import time, threading, json, hashlib
from collections import Counter
class Metrics:
    def __init__(self):self.lock=threading.Lock();self.values=Counter()
    def add(self,key,n=1):
        with self.lock:self.values[key]+=n
    def snapshot(self):
        with self.lock:return dict(self.values)
METRICS=Metrics()
INDEXES=('CREATE INDEX IF NOT EXISTS wr_reports_status_created ON reports(status,created)', 'CREATE INDEX IF NOT EXISTS wr_events_report_id ON events(report_id,id)', 'CREATE INDEX IF NOT EXISTS wr_events_created ON events(created)', 'CREATE INDEX IF NOT EXISTS wr_decisions_created ON demo_decisions(created)')
def init_cache(c):
    c.execute('CREATE TABLE IF NOT EXISTS revision_sizes (revision BIGINT PRIMARY KEY, size BIGINT NOT NULL, expires DOUBLE NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS wr_sizes_expires ON revision_sizes(expires)')
    c.execute('CREATE TABLE IF NOT EXISTS pair_cache (pageid BIGINT NOT NULL, stable BIGINT NOT NULL, revision BIGINT NOT NULL, kind VARCHAR(32) NOT NULL, version INTEGER NOT NULL, expires DOUBLE NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(pageid,stable,revision,kind,version))')
    c.execute('CREATE INDEX IF NOT EXISTS wr_pair_expires ON pair_cache(expires)')
    c.execute('CREATE TABLE IF NOT EXISTS review_seen (day VARCHAR(10) NOT NULL, logid BIGINT NOT NULL, PRIMARY KEY(day,logid))')
    c.execute('CREATE TABLE IF NOT EXISTS sync_state (name VARCHAR(40) PRIMARY KEY, payload TEXT NOT NULL)')
def chunks(items,n=50):
    items=list(items)
    for i in range(0,len(items),n):yield items[i:i+n]
def cached_sizes(store,pages,fetch,known=None,progress=None):
    # Size only: no article text, author names, or comments on disk. Revalidate daily.
    now=time.time();ids={p['stable'] for p in pages};out={k:v for k,v in (known or {}).items() if k in ids}
    with store.db() as c:
        c.execute('DELETE FROM revision_sizes WHERE expires<=?',(now,))
        c.execute('DELETE FROM pair_cache WHERE expires<=?',(now,))
        for batch in chunks(ids-set(out),500):
            for r in c.execute('SELECT revision,size FROM revision_sizes WHERE revision IN ('+','.join('?' for _ in batch)+')',batch):out[r['revision']]=r['size']
    if progress:progress(len(out),len(ids))
    METRICS.add('size_hit',len(out));METRICS.add('size_miss',len(ids-set(out)))
    for batch in chunks(ids-set(out)):
        d=fetch({'prop':'revisions','revids':'|'.join(map(str,batch)),'rvprop':'ids|size'})
        new={r['revid']:r['size'] for p in d.get('query',{}).get('pages',[]) for r in p.get('revisions',[]) if 'size' in r and 'texthidden' not in r and r['revid'] in batch}
        if new:
            with store.db() as c:
                args=[x for k,v in new.items() for x in (k,v,now+86400)]
                c.execute('INSERT OR IGNORE INTO revision_sizes(revision,size,expires) VALUES '+','.join('(?,?,?)' for _ in new),args)
        out.update(new)
        if progress:progress(len(out),len(ids))
    return out

def paginate(items,q):
    val=lambda k,d='':q.get(k,[d])[0]
    page=max(1,int(val('page','1')));size=40
    order=val('sort','old');seed=val('seed','0')[:64];skip=set(val('skipped_keys').split(','))
    def key(p):return f"{p['pageid']}:{p['rev']}:{p['stable']}"
    alphabet='aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż'
    ranks={x:i+1000 for i,x in enumerate(alphabet)}
    def alpha(x):return tuple(ranks.get(c,ord(c)) for c in x.casefold())
    def sortkey(p):
        if order=='random':return hashlib.sha256((seed+key(p)).encode()).hexdigest()
        if order=='alpha':return alpha(p['title'])
        if order=='category':return alpha((p['categories'] or [''])[0])
        if order=='skipped':return (-p['skip_count'],p['since'])
        if order=='confirmed':return (-sum(len(r['confirmations']) for r in p['reports'] if r['status']=='open'),p['since'])
        return p['since']
    items.sort(key=sortkey,reverse=order=='new');items.sort(key=lambda p:key(p) in skip)
    anchor=val('anchor')
    if anchor:
        for i,p in enumerate(items):
            if key(p)==anchor:page=i//size+1;break
    offset=min((page-1)*size,max(0,(len(items)-1)//size)*size)
    return items[offset:offset+size],offset,size

ALGORITHM_VERSION=1

def pair_get(store,p,kind):
    now=time.time();args=(p['pageid'],p['stable'],p['rev'],kind,ALGORITHM_VERSION)
    with store.db() as c:
        r=c.execute('SELECT payload FROM pair_cache WHERE pageid=? AND stable=? AND revision=? AND kind=? AND version=? AND expires>?',(*args,now)).fetchone()
    if r:METRICS.add('pair_hit');return json.loads(r['payload'])
    METRICS.add('pair_miss');return None

def pair_put(store,p,kind,value):
    # Only non-personal, bounded tag lists or aggregates; never content/author/comment.
    args=(p['pageid'],p['stable'],p['rev'],kind,ALGORITHM_VERSION)
    payload=json.dumps(value,ensure_ascii=False,separators=(',',':'))
    if len(payload.encode())>65536:return
    with store.db() as c:
        c.execute('DELETE FROM pair_cache WHERE expires<=? OR version<>?',(time.time(),ALGORITHM_VERSION))
        c.execute('DELETE FROM pair_cache WHERE pageid=? AND stable=? AND revision=? AND kind=? AND version=?',args)
        c.execute('INSERT INTO pair_cache(pageid,stable,revision,kind,version,expires,payload) VALUES(?,?,?,?,?,?,?)',(*args,time.time()+600,payload))

def invalidate_pages(store,pages):
    with store.db() as c:
        for batch in chunks(pages,500):
            c.execute('DELETE FROM pair_cache WHERE pageid IN ('+','.join('?' for _ in batch)+')',batch)
            c.execute('DELETE FROM wr_queue_signals WHERE pageid IN ('+','.join('?' for _ in batch)+')',batch)
        # Stable revision sizes are cheap and may have been hidden. Drop the shared size cache conservatively.
        if pages:c.execute('DELETE FROM revision_sizes')
