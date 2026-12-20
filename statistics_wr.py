# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aggregate statistics. No per-editor history in daily archive."""
import json
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from collections import Counter
import triage_wr
from app import REASONS, REVERT_REASONS, problem_reason, api
UTC=timezone.utc
try: WARSAW=ZoneInfo('Europe/Warsaw')
except ZoneInfoNotFoundError: WARSAW=None

def last_sunday(year,month):
    d=date(year,month,31);return d-timedelta(days=(d.weekday()+1)%7)
def local_day(stamp=None):
    stamp=stamp or datetime.now(UTC)
    if WARSAW:return stamp.astimezone(WARSAW).date()
    # Windows without tzdata: contemporary Polish EU DST rules.
    start=datetime.combine(last_sunday(stamp.year,3),time(1),UTC);end=datetime.combine(last_sunday(stamp.year,10),time(1),UTC)
    return (stamp+timedelta(hours=2 if start<=stamp<end else 1)).date()
def boundary(d):
    if WARSAW:return datetime.combine(d,time.min,WARSAW).astimezone(UTC)
    return datetime.combine(d,time.min,UTC)-timedelta(hours=2 if last_sunday(d.year,3)<d<=last_sunday(d.year,10) else 1)
def stamp(s):return datetime.fromisoformat(s.replace('Z','+00:00'))
def periods(day):return {'all':None,'30':boundary(day-timedelta(days=29)),'7':boundary(day-timedelta(days=6)),'today':boundary(day)}
def empty_periods(keys):return {k:{p:0 for p in ('all','30','7','today')} for k in keys}
def archive_rows(store):
    with store.db() as c:return {r['day']:json.loads(r['payload']) for r in c.execute('SELECT day,payload FROM daily_stats ORDER BY day')}
def save_day(store,day,patch):
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if getattr(store,'maria',False):c.execute('SELECT id FROM stats_meta WHERE id=1 FOR UPDATE').fetchone()
        r=c.execute('SELECT payload FROM daily_stats WHERE day=?'+(' FOR UPDATE' if getattr(store,'maria',False) else ''),(str(day),)).fetchone();old=json.loads(r['payload']) if r else {};old.update(patch);payload=json.dumps(old,ensure_ascii=False)
        if r:c.execute('UPDATE daily_stats SET payload=? WHERE day=?',(payload,str(day)))
        else:c.execute('INSERT INTO daily_stats(day,payload) VALUES(?,?)',(str(day),payload))

def aggregate(store,demo,day=None):
    day=day or local_day(); ps=periods(day); upper=boundary(day+timedelta(days=1));reverts=empty_periods(REVERT_REASONS);problems={r:{k:[0,0] for k in ps} for r in REASONS};reviews=empty_periods(['wiki','wikireview','other','changes','new','redirect']); unknown=0
    with store.db() as c:
        started=c.execute('SELECT started FROM stats_meta WHERE id=1').fetchone()['started']
        # Group in SQL rather than transferring the entire historical dataset.
        upper_s=upper.isoformat(timespec='seconds')
        for k,cut in ps.items():
            args=[upper_s];where="created<? AND status!='withdrawn'"
            if cut is not None:where+=' AND created>=?';args.append(cut.isoformat(timespec='seconds'))
            for r in c.execute("SELECT reason,COUNT(*) AS n,SUM(CASE WHEN status='resolved' THEN 1 ELSE 0 END) AS resolved FROM reports WHERE "+where+' GROUP BY reason',args):
                v=problems[problem_reason(r['reason'])][k];v[0]+=r['n'];v[1]+=r['resolved'] or 0
            if demo:
                where='(created IS NULL OR created<?)' if cut is None else 'created<? AND created>=?'
                for r in c.execute("SELECT decision,reason,CASE WHEN stable>0 THEN 'changes' WHEN pageid>=303 AND pageid<=307 THEN 'redirect' ELSE 'new' END AS queue_kind,COUNT(*) AS n FROM demo_decisions WHERE "+where+' GROUP BY decision,reason,queue_kind',args):
                    if r['decision']=='revert':
                        if r['reason'] not in reverts:reverts.update(empty_periods([r['reason']]))
                        reverts[r['reason']][k]+=r['n']
                    elif r['decision']=='accept':reviews['wikireview'][k]+=r['n'];reviews[r['queue_kind']][k]+=r['n']
        if demo:unknown=c.execute('SELECT COUNT(*) AS n FROM demo_decisions WHERE created IS NULL').fetchone()['n']
    archive=archive_rows(store)
    # A period is unknown if any expected day is missing, including today's unfinished log.
    start_day=local_day(stamp(started))
    for k,cut in ps.items():
        begin=max(start_day,local_day(cut)) if cut else start_day
        dates=[str(begin+timedelta(days=i)) for i in range(max(0,(day-begin).days+1))]
        if not demo:
            values=[archive.get(d,{}).get('wiki') for d in dates]
            reviews['wiki'][k]=sum(values) if values and all(v is not None for v in values) else None
            reviews['other'][k]=reviews['wiki'][k] # no real WikiReview writes in 0.3.10
        else:reviews['wiki'][k]=reviews['other'][k]=None
    if not demo:reverts= {r:{k:0 for k in ps} for r in REVERT_REASONS}
    return {'reverts':reverts,'problems':problems,'reviews':reviews,'archive':[{'day':d,**v} for d,v in archive.items()],'started':started,'today':str(day),'unknown_dates':unknown,'triage':triage_wr.aggregate(store,demo,ps,upper),'demo_pending_triage':triage_wr.demo_pending(store) if demo else []}

def dashboard(service,q):
    # Full queue in server; local keeps requested diagnostic sample.
    q={k:v for k,v in q.items() if k in ('limit','actor','queue')};q['summary_only']=['1'];data=service.get(q);s=data['stats'];cats=Counter();counts=Counter()
    for p in data['pages']:
        reasons={r['reason'] for r in p['reports'] if r['status']=='open'};counts.update(reasons)
        if 'expert_needed' in reasons:cats.update(set(p['categories']))
    return {'demo':service.demo,'full_queue':data['full_queue'],'snapshot_at':data['snapshot_at'],'stats':s,'queue_counts_kind':data['queue_counts_kind'],'problem_counts':dict(counts),'expert_categories':sorted(cats.items(),key=lambda x:(-x[1],x[0])),'reasons':REASONS,'revert_reasons':REVERT_REASONS,**aggregate(service.store,service.demo)}

def review_ids(day,fetch=api,until=None,since=None):
    # Explicit manual approvals; -i denotes initial review, approve2 higher level.
    start=max(boundary(day),since) if since else boundary(day);end=min(boundary(day+timedelta(days=1)),until) if until else boundary(day+timedelta(days=1));cursor={};seen=set();ids=set()
    if end<=start:return set()
    while True:
        result=fetch({'list':'logevents','letype':'review','lenamespace':0,'leprop':'ids|type|timestamp','lelimit':500,'lestart':(end-timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ'),'leend':start.strftime('%Y-%m-%dT%H:%M:%SZ'),**cursor})
        for r in result['query']['logevents']:
            if r.get('action') in ('approve','approve2','approve-i','approve2-i') and not r.get('actionhidden') and start<=stamp(r['timestamp'])<end:ids.add(r['logid'])
        cursor=result.get('continue',{})
        if not cursor:return ids
        marker=tuple(sorted(cursor.items()))
        if marker in seen:raise RuntimeError('Powtórzona kontynuacja rejestru.')
        seen.add(marker)

def count_reviews(day,fetch=api,until=None):
    return len(review_ids(day,fetch,until))

def record_queue(store,pages,when=None,include_new=False):
    when=when or datetime.now(UTC);day=local_day(when);keys={(p['pageid'],p['rev'],p['stable']) for p in pages};rs=store.reports(history=False,active_only=True);opened=[r for r in rs if r['status']=='open' and (r['pageid'],r['rev'],r['stable']) in keys];ages=[max(0,(when-stamp(p['since'])).total_seconds()/86400) for p in pages];skips=store.skip_counts()
    save_day(store,day,{'queue_at':when.isoformat(),'pending':sum(p.get('kind','changes')=='changes' for p in pages),'pending_changes':sum(p.get('kind','changes')=='changes' for p in pages),'pending_new':sum(p.get('kind')=='new' for p in pages) if include_new else None,'pending_redirect':sum(p.get('kind')=='redirect' for p in pages) if include_new else None,'active':dict(Counter(r['reason'] for r in opened)),'skips':sum(skips.get(k,0) for k in keys),'confirmations':sum(len(r['confirmations']) for r in opened),'unable':sum(r['confirmation_counts']['unable'] for r in opened),'mean_days':sum(ages)/len(ages) if ages else 0,'older180':sum(a>=180 for a in ages)})

def close_verified(store,fetch=api):
    # Exact or later stable revision, with membership of both revisions verified
    # by querying the reported revision and current stable on the same page.
    open_rows=store.reports(history=False,active_only=True);pids=sorted({r['pageid'] for r in open_rows});stable={};valid={}
    for i in range(0,len(pids),50):
        d=fetch({'prop':'flagged','pageids':'|'.join(map(str,pids[i:i+50]))})
        for p in d['query']['pages']:
            if p.get('missing') or p.get('invalid'):continue
            f=p.get('flagged') or {};rid=f.get('stable_revid')
            if rid:stable[p['pageid']]=rid
    candidates=[r for r in open_rows if stable.get(r['pageid'],0)>=r['rev']];ids=sorted({r['rev'] for r in candidates})
    for i in range(0,len(ids),50):
        d=fetch({'prop':'revisions','revids':'|'.join(map(str,ids[i:i+50])),'rvprop':'ids'})
        for p in d['query']['pages']:
            for rev in p.get('revisions',[]):valid[rev['revid']]=p['pageid']
    # A later edit alone is never enough; stable must cover the reported revision.
    return store.close_reports({(r['pageid'],r['rev'],r['stable']) for r in candidates if valid.get(r['rev'])==r['pageid']})


def daily_activity(store,day):
    start,end=boundary(day).isoformat(timespec='seconds'),boundary(day+timedelta(days=1)).isoformat(timespec='seconds')
    submitted=Counter();resolved=Counter();reactions=Counter()
    with store.db() as c:
        for r in c.execute("SELECT reason FROM reports WHERE created>=? AND created<? AND status!='withdrawn'",(start,end)):
            submitted[problem_reason(r['reason'])]+=1
        for r in c.execute("SELECT r.reason,e.action FROM events e JOIN reports r ON r.id=e.report_id WHERE e.created>=? AND e.created<?",(start,end)):
            if r['action'] in ('resolve','reviewed'):resolved[problem_reason(r['reason'])]+=1
            elif r['action'] in ('confirm_general','confirm_unable'):reactions[r['action']]+=1
    return {'submitted':dict(submitted),'resolved_events':dict(resolved),'reaction_events':dict(reactions),'reverts':{r:0 for r in REVERT_REASONS},'triage':triage_wr.aggregate(store,False,{'today':boundary(day)},boundary(day+timedelta(days=1)))}
