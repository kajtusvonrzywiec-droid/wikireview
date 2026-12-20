# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scheduled Toolforge synchronization; experimental incremental mode is opt-in.
A cursor and its queue are published atomically. Full reconciliation remains mandatory.
"""
import argparse, os, time
from datetime import datetime, timezone
from app import pending, api
from signals_wr import AWARDS, visible_category
from server_store import CentralStore
from performance_wr import cached_sizes,chunks,METRICS
from queue_signals_wr import put_status

CATEGORY_SCHEMA=2

def iso(t):return datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def continued(fetch,params,key):
    cursor={};seen=set()
    while True:
        d=fetch({**params,**cursor})
        if 'error' in d or 'warnings' in d:raise RuntimeError('API: niepewny wynik synchronizacji przyrostowej.')
        yield from d['query'][key]
        cursor=d.get('continue',{})
        if not cursor:return
        marker=tuple(sorted(cursor.items()))
        if marker in seen:raise RuntimeError('Powtórzona kontynuacja.')
        seen.add(marker)

def incremental_pages(previous,fetch,start,end):
    # Read edits/category changes plus logs, including manual reviews outside RC.
    # Requery current page state; do NOT infer review status from event type.
    params={'list':'recentchanges','rcnamespace':0,'rctype':'edit|new|log|categorize','rcprop':'title|ids|timestamp|loginfo','rcdir':'newer','rcstart':iso(start),'rcend':iso(end),'rclimit':500}
    ids=set();titles=set();sensitive=set();bytitle={p['title']:p['pageid'] for p in previous}
    def mark(r,log=False):
        if r.get('titlehidden') or r.get('actionhidden') or r.get('suppressed'):raise RuntimeError('Zdarzenie ukryte – wymagana pełna kontrola.')
        pid=r.get('pageid') or r.get('logpage');title=r.get('title')
        if pid and pid>0:ids.add(pid)
        if title and not pid:titles.add(title)
        if log and (r.get('logtype') or r.get('type')) in ('delete','suppress','merge','move'):
            if pid:sensitive.add(pid)
            if title in bytitle:sensitive.add(bytitle[title])
        if title in bytitle:ids.add(bytitle[title])
        details=r.get('logparams') or r.get('params') or {}
        target=details.get('target_title')
        if target:titles.add(target)
    for r in continued(fetch,params,'recentchanges'):mark(r,r.get('type')=='log' or 'logtype' in r)
    for typ in ('review','delete','move','merge'):
        for r in continued(fetch,{'list':'logevents','letype':typ,'leprop':'ids|title|type|timestamp|details','ledir':'newer','lestart':iso(start),'leend':iso(end),'lelimit':500},'logevents'):
            if r.get('ns')==0 or r.get('title') in bytitle or typ=='move':mark(r,True)
    # Titles are needed for pages newly restored and move destinations. No redirects followed.
    fresh={};requested=set(ids)
    for field,values in (('pageids',sorted(ids)),('titles',sorted(titles))):
        for batch in chunks(values):
            args={'prop':'info|flagged|categories','clprop':'hidden','cllimit':500,field:'|'.join(map(str,batch))}
            for p in continued(fetch,args,'pages'):
                pid=p.get('pageid')
                if not pid or pid<0:continue
                requested.add(pid)
                cur=fresh.setdefault(pid,{'categories':set(),'awards':set()})
                cur.update({k:v for k,v in p.items() if k!='categories'})
                cur['categories'].update(c['title'] for c in p.get('categories',[]) if visible_category(c))
                cur['awards'].update(AWARDS[c['title']] for c in p.get('categories',[]) if c['title'] in AWARDS)
    result={p['pageid']:p for p in previous if p['pageid'] not in requested}
    for pid,p in fresh.items():
        f=p.get('flagged') or {};rev=p.get('lastrevid');stable=f.get('stable_revid');since=f.get('pending_since')
        if p.get('ns')!=0 or 'missing' in p or not (rev and stable and since and rev!=stable):continue
        result[pid]={'pageid':pid,'title':p['title'],'rev':rev,'stable':stable,'since':since,'length':p.get('length',0),'categories':sorted(p['categories']),'quality':'anm' if 'anm' in p['awards'] else 'da' if 'da' in p['awards'] else ''}
    return sorted(result.values(),key=lambda p:p['since']),sensitive

def synchronize(store,fetch=None,archive=False,incremental=False,full_interval=86400,include_new=False):
    with store.sync_lock() as acquired:
        if not acquired:return False
        fetch=fetch or api;started=time.time();old=store.snapshot();prior=old[1] if old else {};state=prior.get('sync',{});mode='full';sensitive=set()
        status={'state':'running','phase':'queue','queue_done':0,'queue_total':None,'sizes_done':0,'sizes_total':None,'started':started}
        def report(**kwargs):
            status.update(kwargs);put_status(store,'queue-progress',status)
        def queue_progress(n):report(queue_done=n)
        def size_progress(n,total):report(sizes_done=n,sizes_total=total)
        report()
        published=False
        try:
            # Overlap protects timestamp ties and moderate replication delays; periodic full reconciliation protects gaps.
            if incremental and state.get('category_schema')==CATEGORY_SCHEMA and state.get('cursor') and state.get('full_at') and 0<=started-state['full_at']<full_interval and 0<=started-state['cursor']<full_interval:
                try:
                    pages,sensitive=incremental_pages(prior['pages'],fetch,max(0,state['cursor']-120),started);mode='incremental'
                except Exception as exc:
                    print('WikiReview: przyrost niekompletny; wykonuję pełną synchronizację.',flush=True)
                    pages=pending(fetch=fetch,progress=queue_progress);sensitive={p['pageid'] for p in prior.get('pages',[])}
            else:pages=pending(fetch=fetch,progress=queue_progress)
            # Metadata only; stable size is reused across snapshots and expires independently.
            if sensitive:
                from performance_wr import invalidate_pages
                invalidate_pages(store,sensitive)
            report(phase="sizes",queue_done=len(pages),queue_total=len(pages))
            sizes=cached_sizes(store,pages,fetch,progress=size_progress)
            extra={}
            if include_new:
                from new_wr import pending as new_pending
                extra['new_pages']=new_pending(fetch)
            store.publish(pages,sizes,state={'category_schema':CATEGORY_SCHEMA,'cursor':started,'full_at':started if mode=='full' else state['full_at'],'mode':mode,'invalidate':sorted(sensitive),**extra})
            published=True
            report(state='idle',phase='done',snapshot_at=store.snapshot_stamp())
            if archive:
                from statistics_wr import close_verified, record_queue
                close_verified(store,fetch)
                record_queue(store,pages+extra.get('new_pages',[]),include_new=include_new)
            METRICS.add('sync_'+mode);print(f'WikiReview: zapisano migawkę {mode} ({len(pages)} artykułów).',flush=True)
            return True
        except Exception:
            report(state='idle' if published else 'error',archive_error=published);raise
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--sqlite');p.add_argument('--include-new',action='store_true',help='Włącz pełną synchronizację nowych stron (pilotaż).');p.add_argument('--incremental',action='store_true',help='Eksperymentalna synchronizacja przyrostowa, z pełną kontrolą co 24 h.');p.add_argument('--full-interval',type=int,default=86400);a=p.parse_args()
    if not os.environ.get('WIKIREVIEW_CONTACT'):p.error('Ustaw WIKIREVIEW_CONTACT (publiczny kontakt do opiekuna narzędzia).')
    if a.full_interval<=0:p.error('Dodatni interwał pełnej synchronizacji.')
    synchronize(CentralStore(a.sqlite),archive=True,incremental=a.incremental,full_interval=a.full_interval,include_new=a.include_new)
