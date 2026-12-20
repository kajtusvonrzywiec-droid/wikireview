# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared, version-bound queue signals. Bounded resumable worker, no user activity or revision text."""
import argparse,json,os,time
from performance_wr import chunks
from signals_wr import recent_history

TTL={'tags':86400,'history':86400}
RETRY=1800

def init(c,maria=False):
    c.execute('CREATE TABLE IF NOT EXISTS wr_queue_signals (pageid BIGINT NOT NULL, kind VARCHAR(16) NOT NULL, rev BIGINT NOT NULL, stable BIGINT NOT NULL, expires DOUBLE NOT NULL, retry_at DOUBLE NOT NULL, payload TEXT, PRIMARY KEY(pageid,kind))'+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin' if maria else ''))

def key(p):return (p['pageid'],p['rev'],p['stable'])
def put_status(store,name,value):
    payload=json.dumps({**value,'updated':time.time()},separators=(',',':'))
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM sync_state WHERE name=?',(name,))
        c.execute('INSERT INTO sync_state(name,payload) VALUES(?,?)',(name,payload))

def get_status(store,name):
    with store.db() as c:r=c.execute('SELECT payload FROM sync_state WHERE name=?',(name,)).fetchone()
    return json.loads(r['payload']) if r else None

def records(store):
    with store.db() as c:return {(r['pageid'],r['kind']):dict(r) for r in c.execute('SELECT pageid,kind,rev,stable,expires,retry_at,payload FROM wr_queue_signals')}

def current_rows(pages,rows,now=None):
    now=time.time() if now is None else now
    result={'tags':{},'history':{}}
    for p in pages:
        if not p['stable']:continue
        for kind in result:
            r=rows.get((p['pageid'],kind))
            if r and r['rev']==p['rev'] and r['stable']==p['stable'] and r['expires']>now and r['payload'] is not None:
                result[kind][key(p)]=json.loads(r['payload'])
    return result

def progress(store,pages):
    items=[p for p in pages if p['stable']]
    data=current_rows(items,records(store))
    return {'total':len(items),'tags':len(data['tags']),'history':sum(v.get('complete') is True for v in data['history'].values()),'job':get_status(store,'signals-progress')}

def save_many(store,items):
    stamp=time.time();rows=[]
    for p,kind,value in items:
        # Persist only tags or aggregate counts, never authors, comments or revision content.
        if value is not None:
            if kind=='history':value={k:value[k] for k in ('complete','counts','reverted30','vandalism','vandalism30')}
            payload=json.dumps(value,separators=(',',':'),ensure_ascii=False)
            if len(payload.encode())>60000:value=None
        if value is None:payload=None
        rows.append((p['pageid'],kind,p['rev'],p['stable'],stamp+TTL[kind] if value is not None else stamp,stamp+RETRY if value is None or kind=='history' and not value['complete'] else stamp+TTL[kind],payload))
    if not rows:return
    suffix=' ON DUPLICATE KEY UPDATE rev=VALUES(rev),stable=VALUES(stable),expires=VALUES(expires),retry_at=VALUES(retry_at),payload=VALUES(payload)' if store.maria else ' ON CONFLICT(pageid,kind) DO UPDATE SET rev=excluded.rev,stable=excluded.stable,expires=excluded.expires,retry_at=excluded.retry_at,payload=excluded.payload'
    with store.db() as c:
        sql='INSERT INTO wr_queue_signals(pageid,kind,rev,stable,expires,retry_at,payload) VALUES '+','.join('(?,?,?,?,?,?,?)' for _ in rows)
        c.execute(sql+suffix,[x for r in rows for x in r])

def save(store,p,kind,value):save_many(store,[(p,kind,value)])

def needed(p,kind,rows,now):
    r=rows.get((p['pageid'],kind))
    return not r or r['rev']!=p['rev'] or r['stable']!=p['stable'] or r['retry_at']<=now

def tags_api(p,fetch):
    found=[];cursor={};seen=set()
    for _ in range(10):
        d=fetch({'prop':'revisions','pageids':p['pageid'],'rvstartid':p['rev'],'rvendid':p['stable'],'rvdir':'older','rvlimit':500,'rvprop':'ids|tags',**cursor})
        if 'error' in d or 'warnings' in d:raise ValueError('Niepełne znaczniki.')
        for page in d.get('query',{}).get('pages',[]):
            if page.get('pageid')==p['pageid']:found.extend(page.get('revisions',[]))
        cursor=d.get('continue',{})
        if not cursor:break
        marker=tuple(sorted(cursor.items()))
        if marker in seen:raise ValueError('Powtórzona kontynuacja.')
        seen.add(marker)
    else:raise ValueError('Niepełna historia.')
    from live_views import chain_from_rows
    if any('tags' not in r or 'suppressed' in r or 'texthidden' in r for r in found):raise ValueError('Brak publicznych danych.')
    return sorted({tag for r in chain_from_rows(p,found) for tag in r['tags']})

def replica_connection():
    import pymysql
    if not os.environ.get('TOOL_REPLICA_USER') or not os.environ.get('TOOL_REPLICA_PASSWORD'):return None
    return pymysql.connect(host='plwiki.analytics.db.svc.wikimedia.cloud',database='plwiki_p',user=os.environ['TOOL_REPLICA_USER'],password=os.environ['TOOL_REPLICA_PASSWORD'],charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor,connect_timeout=5,read_timeout=20,autocommit=True)

def replica_tags(conn,pages,deadline=None):
    """Walk only the exact public parent chain in batches of revision IDs.
    A lagging or incomplete replica cannot turn missing revisions into empty tag lists."""
    active={p['pageid']:(p,p['rev'],set(),set()) for p in pages};out={}
    for _ in range(100):
        if not active or deadline is not None and time.monotonic()>=deadline:break
        ids=sorted({v[1] for v in active.values()});rows={}
        with conn.cursor() as c:
            c.execute('SELECT r.rev_id,r.rev_page,r.rev_parent_id,r.rev_deleted,t.ct_tag_id,d.ctd_name FROM revision r LEFT JOIN change_tag t ON t.ct_rev_id=r.rev_id LEFT JOIN change_tag_def d ON d.ctd_id=t.ct_tag_id WHERE r.rev_id IN ('+','.join(['%s']*len(ids))+')',ids)
            for r in c.fetchall():
                entry=rows.setdefault(r['rev_id'],[r['rev_page'],r['rev_parent_id'],r['rev_deleted'],set()])
                tag=r['ctd_name']
                if isinstance(tag,bytes):tag=tag.decode('utf-8')
                if tag:entry[3].add(tag)
                elif r.get('ct_tag_id') is not None:entry[2]=1
        for pid,(p,rid,tags,seen) in list(active.items()):
            row=rows.get(rid)
            if not row or row[0]!=pid or row[2] or rid in seen:
                del active[pid];continue
            if rid==p['stable']:
                out[key(p)]=sorted(tags);del active[pid];continue
            if not row[1]:
                del active[pid];continue
            seen.add(rid);tags.update(row[3]);active[pid]=(p,row[1],tags,seen)
        if active:time.sleep(.15)
    return out

class BudgetExceeded(Exception):pass

def work(store,fetch=None,seconds=2700,max_requests=1800,use_replica=True):
    from app import api
    fetch=fetch or api
    with store.sync_lock('signals') as acquired:
        if not acquired:return False
        start=time.monotonic();deadline=start+seconds;calls=0;errors=0
        def bounded(q):
            nonlocal calls
            if time.monotonic()>=deadline or calls>=max_requests:raise BudgetExceeded()
            calls+=1;return fetch(q)
        snapshot=store.snapshot()
        if not snapshot:return False
        pages=[p for p in snapshot[1]['pages'] if p['stable']]
        rows=records(store);now=time.time()
        # Prune obsolete pairs, not just expired data. Bound storage to current queue.
        current={p['pageid']:key(p)[1:] for p in pages}
        with store.db() as c:
            obsolete=[pid for (pid,kind),r in rows.items() if pid not in current or current[pid]!=(r['rev'],r['stable'])]
            # Delete only the observed stale pair; both kinds can have different revisions.
            for pid in set(obsolete):
                for kind in TTL:
                    r=rows.get((pid,kind))
                    if r and (pid not in current or current[pid]!=(r['rev'],r['stable'])):
                        c.execute('DELETE FROM wr_queue_signals WHERE pageid=? AND kind=? AND rev=? AND stable=?',(pid,kind,r['rev'],r['stable']))
        put_status(store,'signals-progress',{'state':'running','snapshot_at':snapshot[0],'requests':0,'errors':0})
        jobs={kind:[p for p in pages if needed(p,kind,rows,now)] for kind in TTL}
        # New or changed pairs precede revalidation; old attempts are deferred by retry_at.
        for kind in jobs:jobs[kind].sort(key=lambda p:((p['pageid'],kind) in rows and (rows[(p['pageid'],kind)]['rev'],rows[(p['pageid'],kind)]['stable'])==key(p)[1:],p['since']))
        conn=None;replica_used=False
        processed=0;status='idle';staged=[]
        try:
            if use_replica and jobs['tags']:
                try:conn=replica_connection()
                except Exception:print('WikiReview: replika niedostępna; używam ograniczonego API.',flush=True)
            if conn:
                for batch in chunks(jobs['tags'],50):
                    if time.monotonic()>=deadline:break
                    try:found=replica_tags(conn,batch,deadline);replica_used=True
                    except Exception:
                        print('WikiReview: odczyt repliki niepełny; pozostałe znaczniki przez API.',flush=True);break
                    items=[(p,'tags',found[key(p)]) for p in batch if key(p) in found]
                    save_many(store,items);processed+=len(items)
                    if processed%100==0 or len(batch)==50:put_status(store,'signals-progress',{'state':'running','snapshot_at':snapshot[0],'requests':calls,'errors':errors,'replica':replica_used})
                    time.sleep(.15)
                fresh=records(store);jobs['tags']=[p for p in jobs['tags'] if needed(p,'tags',fresh,time.time())]
            # Alternate kinds so both make progress even without the replica.
            from itertools import zip_longest
            for pair in zip_longest(jobs['tags'],jobs['history']):
                for kind,p in zip(('tags','history'),pair):
                    if p is None:continue
                    if time.monotonic()>=deadline or calls>=max_requests:raise BudgetExceeded()
                    try:value=tags_api(p,bounded) if kind=='tags' else recent_history(p,bounded)
                    except BudgetExceeded:raise
                    except Exception:
                        errors+=1;value=None
                    staged.append((p,kind,value));processed+=1
                    if len(staged)>=10:
                        save_many(store,staged);staged.clear()
                        put_status(store,'signals-progress',{'state':'running','snapshot_at':snapshot[0],'requests':calls,'errors':errors,'replica':replica_used})
                    # Fail closed and yield on repeated API unavailability.
                    if errors>=20:raise BudgetExceeded()
        except BudgetExceeded:pass
        except Exception:
            status='error';raise
        finally:
            if staged:save_many(store,staged)
            if conn:conn.close()
            put_status(store,'signals-progress',{'state':status,'snapshot_at':snapshot[0],'requests':calls,'errors':errors,'replica':replica_used})
        print(f'WikiReview: uzupełnianie sygnałów: zapisano {processed}, zapytania API {calls}, błędy {errors}.',flush=True)
        return True

if __name__=='__main__':
    from server_store import CentralStore
    p=argparse.ArgumentParser();p.add_argument('--sqlite');p.add_argument('--seconds',type=int,default=2700);p.add_argument('--max-requests',type=int,default=1800);p.add_argument('--api-only',action='store_true');a=p.parse_args()
    if not 30<=a.seconds<=3300 or not 1<=a.max_requests<=2500:p.error('Nieprawidłowy budżet zadania.')
    if not os.environ.get('WIKIREVIEW_CONTACT'):p.error('Ustaw WIKIREVIEW_CONTACT.')
    work(CentralStore(a.sqlite),seconds=a.seconds,max_requests=a.max_requests,use_replica=not a.api_only)
