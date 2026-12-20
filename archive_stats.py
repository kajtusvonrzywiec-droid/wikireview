# SPDX-License-Identifier: AGPL-3.0-or-later
"""Toolforge job: incremental current-day log, full reconciliation for closed days."""
import argparse, os, json
from datetime import timedelta,datetime,timezone
from statistics_wr import local_day, archive_rows, count_reviews, review_ids, save_day, stamp, daily_activity
from server_store import CentralStore
from app import api
from triage_wr import sync_outcomes

def current_day(store,day,fetch,cutoff):
    # Persist only public numeric log IDs; never usernames or comments. The cursor
    # and dedup set are committed together, so failed runs can be retried.
    daykey=str(day)
    with store.db() as c:
        row=c.execute('SELECT payload FROM sync_state WHERE name=?',('review_cursor',)).fetchone()
        cursor=json.loads(row['payload']) if row else {}
    same_day=cursor.get('day')==daykey and cursor.get('until')
    since=stamp(cursor['until'])-timedelta(minutes=2) if same_day else None
    if same_day and stamp(cursor['until'])>cutoff:raise RuntimeError('Zegar cofnął się – ponów archiwizację.')
    ids=review_ids(day,fetch,cutoff,since)
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not same_day:c.execute('DELETE FROM review_seen')
        from performance_wr import chunks
        for batch in chunks(ids,250):
            c.execute('INSERT OR IGNORE INTO review_seen(day,logid) VALUES '+','.join('(?,?)' for _ in batch),[x for rid in batch for x in (daykey,rid)])
        count=c.execute('SELECT COUNT(*) AS n FROM review_seen WHERE day=?',(daykey,)).fetchone()['n']
        c.execute('DELETE FROM sync_state WHERE name=?',('review_cursor',))
        c.execute('INSERT INTO sync_state(name,payload) VALUES(?,?)',('review_cursor',json.dumps({'day':daykey,'until':cutoff.isoformat()})))
    save_day(store,day,{'wiki':count,'wikireview':0,'other':count,'provisional':True,'review_at':cutoff.isoformat()})
    return count

def run(store,fetch=None):
    fetch=fetch or api
    with store.sync_lock() as acquired:
        if not acquired:return False
        today=local_day();rows=archive_rows(store)
        with store.db() as c:start=local_day(stamp(c.execute('SELECT started FROM stats_meta WHERE id=1').fetchone()['started']))
        for n in range(7,0,-1):
            day=today-timedelta(days=n)
            if day<start or (rows.get(str(day),{}).get('wiki') is not None and not rows.get(str(day),{}).get('provisional')):continue
            count=count_reviews(day,fetch)
            save_day(store,day,{'wiki':count,'wikireview':0,'other':count,'provisional':False,**daily_activity(store,day)})
        cutoff=datetime.now(timezone.utc).replace(microsecond=0)
        current_day(store,today,fetch,cutoff)
        sync_outcomes(store,fetch)
        return True
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--sqlite');a=p.parse_args()
    if not os.environ.get('WIKIREVIEW_CONTACT'):p.error('Ustaw WIKIREVIEW_CONTACT.')
    run(CentralStore(a.sqlite))
