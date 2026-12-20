# SPDX-License-Identifier: AGPL-3.0-or-later
"""Limited, operator-controlled data retention and rights procedures.
No public deletion API. Retention mode is dry-run unless explicitly enabled.
"""
import argparse,json,os,secrets,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path

REDACTED='[dane usunięte]'
def init(c,maria=False):
    for sql in (
        'CREATE TABLE IF NOT EXISTS wr_privacy_redacted(report_id BIGINT PRIMARY KEY,stamp VARCHAR(32) NOT NULL)',
        'CREATE TABLE IF NOT EXISTS wr_account_aliases(uid VARCHAR(80) NOT NULL,name VARCHAR(255) NOT NULL,PRIMARY KEY(uid,name))',
    ):c.execute(sql+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin' if maria else ''))
    c.execute('CREATE INDEX IF NOT EXISTS wr_help_quota_hour ON help_quota(hour)')
def record_alias(c,uid,name):
    c.execute('INSERT OR IGNORE INTO wr_account_aliases(uid,name) VALUES(?,?)',(str(uid),name))
def stamp(now=None):return (now or datetime.now(timezone.utc)).isoformat(timespec='seconds')
def _rows(c,query,args=()):return [dict(r) for r in c.execute(query,args)]
def export_account(store,uid,name,aliases=()):
    uid=str(uid);names=tuple(sorted(set([name,*aliases])))
    with store.db() as c:
        # Keep export scoped to this authenticated account. For historical names,
        # only an operator may explicitly add independently verified aliases.
        r=c.execute('SELECT uid,name,editor,enabled FROM help_users WHERE uid=?',(uid,)).fetchone()
        if not r:raise ValueError('Nieznane konto.')
        if r['name']!=name:raise ValueError('Nazwa konta uległa zmianie.')
        out={'account':dict(r)}
        for table in ('wr_later','wr_expertise','wr_expertise_categories','help_quota','wr_report_owner','wr_triage_owner','personal_queues','wr_account_aliases'):
            if table=='personal_queues' and not getattr(store,'maria',False) and not c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='personal_queues'").fetchone():continue
            out[table]=_rows(c,'SELECT * FROM '+table+' WHERE uid=?',(uid,))
        out['reports']=_rows(c,'SELECT r.* FROM reports r JOIN wr_report_owner o ON o.report_id=r.id WHERE o.uid=?',(uid,))
        # Name-keyed legacy records may refer to a recycled username. They require
        # manual identity verification rather than automatic disclosure.
        marks=','.join('?'*len(names))
        if aliases:
            out['verified_events']=_rows(c,'SELECT * FROM events WHERE actor IN ('+marks+')',names)
            out['verified_confirmations']=_rows(c,'SELECT * FROM confirmations WHERE actor IN ('+marks+')',names)
            out['verified_follows']=_rows(c,'SELECT * FROM follows WHERE actor IN ('+marks+')',names)
            out['verified_legacy_reports']=_rows(c,'SELECT r.* FROM reports r LEFT JOIN wr_report_owner o ON o.report_id=r.id WHERE o.uid IS NULL AND r.actor IN ('+marks+')',names)
        out['requests_sent']=_rows(c,'SELECT report_id,recipient,note,created,state,shared FROM help_requests WHERE sender=?',(uid,))
        out['requests_received']=_rows(c,'SELECT report_id,sender,created,state,shared FROM help_requests WHERE recipient=?',(uid,))
        out['notice']='Dane starsze, zapisane tylko pod nazwą konta, oraz reakcje i komentarze wymagają indywidualnie zweryfikowanego wniosku. Nie eksportujemy prywatnych wiadomości napisanych przez inne osoby.'
    return out
def _anonymous_confirmation(c,rid,actor):
    # Distinct synthetic keys retain counts without preserving cross-report identity.
    anon='[dane usunięte '+secrets.token_hex(8)+']'
    c.execute('UPDATE confirmations SET actor=? WHERE report_id=? AND actor=?',(anon,rid,actor))
def redact_report(c,rid,now):
    c.execute('UPDATE reports SET actor=?,note=? WHERE id=?',(REDACTED,'',rid))
    c.execute('UPDATE events SET actor=?,detail=? WHERE report_id=?',(REDACTED,'',rid))
    for r in c.execute('SELECT actor FROM confirmations WHERE report_id=?',(rid,)).fetchall():
        if not r['actor'].startswith('[dane usunięte '):_anonymous_confirmation(c,rid,r['actor'])
    c.execute('DELETE FROM wr_report_owner WHERE report_id=?',(rid,))
    c.execute('DELETE FROM help_requests WHERE report_id=?',(rid,))
    c.execute('INSERT OR IGNORE INTO wr_privacy_redacted(report_id,stamp) VALUES(?,?)',(rid,stamp(now)))
def retention(store,apply=False,now=None,limit=250):
    now=now or datetime.now(timezone.utc)
    cutoff=stamp(now-timedelta(days=365));quota=(now-timedelta(hours=25)).strftime('%Y-%m-%dT%H')
    out={}
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if apply and store.maria:
            lock=' FOR UPDATE'
        else:lock=''
        # Last activity rather than creation. Reopened and still-open reports excluded.
        ids=[r['id'] for r in c.execute("SELECT r.id FROM reports r LEFT JOIN wr_privacy_redacted a ON a.report_id=r.id WHERE r.status!='open' AND a.report_id IS NULL AND r.created<? AND NOT EXISTS(SELECT 1 FROM events e WHERE e.report_id=r.id AND e.created>=?) ORDER BY r.id LIMIT ?"+lock,(cutoff,cutoff,limit))]
        out['closed_reports']=len(ids)
        if apply:
            for rid in ids:redact_report(c,rid,now)
        out['quota']=c.execute('SELECT COUNT(*) AS n FROM help_quota WHERE hour<?',(quota,)).fetchone()['n']
        out['expired_sizes']=c.execute('SELECT COUNT(*) AS n FROM revision_sizes WHERE expires<=?',(now.timestamp(),)).fetchone()['n']
        out['expired_pair_cache']=c.execute('SELECT COUNT(*) AS n FROM pair_cache WHERE expires<=?',(now.timestamp(),)).fetchone()['n']
        if apply:
            from sessions_wr import prune
            prune(c,now.timestamp())
            c.execute('DELETE FROM help_quota WHERE hour<?',(quota,))
            c.execute('DELETE FROM revision_sizes WHERE expires<=?',(now.timestamp(),))
            c.execute('DELETE FROM pair_cache WHERE expires<=?',(now.timestamp(),))
    return {'applied':apply,**out}
def remove_account(store,uid,names,apply=False):
    """Offline only after independent verification and backup/restore procedure.
    Name-only records need explicit verified aliases; no guessing.
    """
    uid=str(uid);names=tuple(sorted(set(names)))
    if not names or any(not isinstance(n,str) or not n or n.startswith('[dane usunięte') for n in names):raise ValueError('Podaj zweryfikowane nazwy konta.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT name FROM help_users WHERE uid=?',(uid,)).fetchone()
        if not r or r['name'] not in names:raise ValueError('Nieznane konto lub niezgodna nazwa.')
        marks=','.join('?'*len(names));q='('+marks+')'
        # Refuse if an alias is currently associated with another account.
        if c.execute('SELECT uid FROM help_users WHERE uid!=? AND name IN '+q,(uid,*names)).fetchone():raise ValueError('Nazwa jest przypisana innemu kontu; wymagana analiza ręczna.')
        ids=[r['id'] for r in c.execute('SELECT r.id FROM reports r LEFT JOIN wr_report_owner o ON o.report_id=r.id WHERE o.uid=? OR (o.uid IS NULL AND r.actor IN '+q+')',(uid,*names))]
        reactions=_rows(c,'SELECT report_id,actor FROM confirmations WHERE actor IN '+q,names)
        events=c.execute('SELECT COUNT(*) AS n FROM events WHERE actor IN '+q,names).fetchone()['n']
        if apply:
            from sessions_wr import remove_account as revoke_sessions
            revoke_sessions(c,uid)
            for rid in ids:c.execute('UPDATE reports SET actor=?,note=? WHERE id=?',(REDACTED,'',rid))
            for row in reactions:_anonymous_confirmation(c,row['report_id'],row['actor'])
            c.execute('UPDATE events SET actor=?,detail=? WHERE actor IN '+q,(REDACTED,'',*names))
            c.execute('DELETE FROM follows WHERE actor IN '+q,names)
            c.execute('DELETE FROM help_requests WHERE sender=? OR recipient=?',(uid,uid))
            for table in ('wr_later','wr_expertise','wr_expertise_categories','help_quota','wr_report_owner','wr_triage_owner','wr_account_aliases','personal_queues','help_users'):
                if table=='personal_queues' and not getattr(store,'maria',False) and not c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='personal_queues'").fetchone():continue
                c.execute('DELETE FROM '+table+' WHERE uid=?',(uid,))
    return {'applied':apply,'reports':len(ids),'reactions':len(reactions),'events':events,'notice':'Informacje wpisane przez inne osoby, dane Wikipedii i istniejące kopie zapasowe wymagają odrębnej obsługi.'}
def redact_text(store,event_id=None,report_id=None,recipient=None,apply=False):
    """Moderator's surgical redaction; preserves action/counters and request state."""
    if (event_id is None)==(report_id is None):raise ValueError('Wybierz dokładnie jedno miejsce.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if event_id is not None:
            row=c.execute("SELECT id FROM events WHERE id=? AND action='note'",(event_id,)).fetchone()
            if not row:raise ValueError('Nie znaleziono komentarza.')
            if apply:c.execute("UPDATE events SET detail='' WHERE id=?",(event_id,))
        else:
            if not recipient:raise ValueError('Podaj odbiorcę prośby.')
            row=c.execute('SELECT report_id FROM help_requests WHERE report_id=? AND recipient=?',(report_id,recipient)).fetchone()
            if not row:raise ValueError('Nie znaleziono prośby.')
            if apply:c.execute("UPDATE help_requests SET note='' WHERE report_id=? AND recipient=?",(report_id,recipient))
    return {'applied':apply,'texts':1}

def main():
    from server_store import CentralStore
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sqlite');sub=p.add_subparsers(dest='op',required=True)
    r=sub.add_parser('retention');r.add_argument('--apply',action='store_true')
    r=sub.add_parser('remove-account');r.add_argument('--uid',required=True);r.add_argument('--verified-name',action='append',required=True);r.add_argument('--apply',action='store_true')
    r=sub.add_parser('export-account');r.add_argument('--uid',required=True);r.add_argument('--name',required=True);r.add_argument('--verified-name',action='append',default=[]);r.add_argument('--output',required=True)
    r=sub.add_parser('redact-text');r.add_argument('--event-id',type=int);r.add_argument('--report-id',type=int);r.add_argument('--recipient');r.add_argument('--apply',action='store_true')
    a=p.parse_args()
    try:
        if a.sqlite and not Path(a.sqlite).is_file():raise ValueError('Brak bazy.')
        store=CentralStore(Path(a.sqlite)) if a.sqlite else CentralStore()
        if a.op=='retention':result=retention(store,apply=a.apply or os.getenv('WR_RETENTION_APPLY')=='1')
        elif a.op=='remove-account':result=remove_account(store,a.uid,a.verified_name,a.apply)
        elif a.op=='redact-text':result=redact_text(store,a.event_id,a.report_id,a.recipient,a.apply)
        else:
            result=export_account(store,a.uid,a.name,a.verified_name)
            with os.fdopen(os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
            result={'exported':True}
        print(json.dumps(result,ensure_ascii=False))
    except Exception:
        print('Operacja nieudana. Nie ujawniamy danych w logu.',file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
