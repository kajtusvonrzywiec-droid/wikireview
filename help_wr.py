# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voluntary requests tied to open reports, not a notification inbox.
Server identity comes from OAuth, never from client-supplied actor/uid.
Local identities are deliberately simulated and isolated in the local database.
"""
from datetime import datetime, timezone

LOCAL = {'Redaktor A':'local-a','Redaktor B':'local-b','Redaktor C':'local-c','Administrator demo':'local-admin','Wikipedysta (bez uprawnień)':'local-reader'}
MAX_PER_REPORT=5
MAX_PER_HOUR=20
MAX_INCOMING=100
SCHEMA=(
    "CREATE TABLE IF NOT EXISTS help_users(uid VARCHAR(80) PRIMARY KEY,name VARCHAR(255) NOT NULL,editor INTEGER NOT NULL,enabled INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS help_requests(report_id BIGINT NOT NULL,recipient VARCHAR(80) NOT NULL,sender VARCHAR(80) NOT NULL,note VARCHAR(500) NOT NULL,created VARCHAR(32) NOT NULL,state VARCHAR(16) NOT NULL DEFAULT 'open',PRIMARY KEY(report_id,recipient))",
    "CREATE TABLE IF NOT EXISTS help_quota(uid VARCHAR(80) PRIMARY KEY,hour VARCHAR(13) NOT NULL,count INTEGER NOT NULL)",
)
INDEXES=("CREATE INDEX IF NOT EXISTS wr_help_recipient ON help_requests(recipient,state,report_id)","CREATE INDEX IF NOT EXISTS wr_help_sender ON help_requests(sender,state)")

def init(c,maria=False):
    for sql in SCHEMA:c.execute(sql+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin' if maria else ''))
    # Additive migration: pre-0.3.19 messages remain private forever.
    cols={r['Field'] for r in c.execute('SHOW COLUMNS FROM help_requests')} if maria else {r['name'] for r in c.execute('PRAGMA table_info(help_requests)')}
    if 'shared' not in cols:c.execute('ALTER TABLE help_requests ADD COLUMN shared INTEGER NOT NULL DEFAULT 0')
    for sql in INDEXES:c.execute(sql)

def local_uid(actor):return LOCAL.get(actor,'')

def register(store,uid,name,editor):
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT OR IGNORE INTO help_users(uid,name,editor) VALUES(?,?,?)',(str(uid),name,int(editor)))
        import privacy_wr
        privacy_wr.record_alias(c,uid,name)
        c.execute('UPDATE help_users SET name=?,editor=? WHERE uid=? AND (name!=? OR editor!=?)',(name,int(editor),str(uid),name,int(editor)))

def update_editor(store,uid,editor):
    with store.db() as c:c.execute('UPDATE help_users SET editor=? WHERE uid=?',(int(editor),str(uid)))

def init_local(store):
    for name,uid in LOCAL.items():register(store,uid,name,uid!='local-reader')

def lock_suffix(store):return ' FOR UPDATE' if getattr(store,'maria',False) else ''

def profile(store,uid):
    with store.db() as c:r=c.execute('SELECT enabled FROM help_users WHERE uid=?',(uid,)).fetchone()
    return bool(r and r['enabled'])

def users(store,uid,query='',allowed=None):
    if not isinstance(query,str) or len(query)>80:raise ValueError('Nieprawidłowa nazwa użytkownika.')
    # Escape LIKE metacharacters, including the escape marker itself.
    term=query.strip().lower().replace('!','!!').replace('%','!%').replace('_','!_')
    sql="SELECT uid,name FROM help_users WHERE editor=1 AND enabled=1 AND uid!=? AND LOWER(name) LIKE ? ESCAPE '!'"
    args=[uid,'%'+term+'%']
    if allowed is not None:
        if not allowed:return []
        sql+=' AND name IN ('+','.join('?' for _ in allowed)+')';args.extend(sorted(allowed))
    with store.db() as c:return [dict(r) for r in c.execute(sql+' ORDER BY name,uid LIMIT 15',tuple(args))]

def mine(store,uid,details=False):
    if not uid:return [] if details else 0
    with store.db() as c:
        base=" FROM help_requests h JOIN reports r ON r.id=h.report_id WHERE h.recipient=? AND h.state='open' AND r.status='open'"
        if not details:return c.execute('SELECT COUNT(DISTINCT r.pageid) AS n'+base,(uid,)).fetchone()['n']
        return [dict(r) for r in c.execute('SELECT h.report_id,h.created,h.note,r.pageid,r.rev,r.stable,r.reason,(SELECT name FROM help_users WHERE uid=h.sender) AS sender'+base+' ORDER BY h.created,r.id',(uid,))]

def attach(store,reports,uid):
    """One batched query per visible page group, new shared notes visible; legacy private notes protected."""
    if not reports:return
    indexed={r['id']:r for r in reports}
    for r in reports:r['help_requests']=[]
    ids=list(indexed)
    with store.db() as c:
        for start in range(0,len(ids),300):
            chunk=ids[start:start+300]
            sql="SELECT h.*,u.name AS recipient_name,s.name AS sender_name FROM help_requests h JOIN reports r ON r.id=h.report_id JOIN help_users u ON u.uid=h.recipient JOIN help_users s ON s.uid=h.sender WHERE h.state='open' AND r.status='open' AND h.report_id IN ("+','.join('?' for _ in chunk)+') ORDER BY h.created,h.recipient'
            for row in c.execute(sql,tuple(chunk)):
                own=row['recipient']==uid; sent=row['sender']==uid
                indexed[row['report_id']]['help_requests'].append({'recipient':row['recipient_name'],'sender':row['sender_name'],'mine':own,'can_cancel':sent,'recipient_id':row['recipient'] if sent else None,'note':row['note'] if own or sent or row['shared'] else '', 'created':row['created']})

def clear(c,rid):c.execute('DELETE FROM help_requests WHERE report_id=?',(rid,))

def change(store,uid,data,can_review,allowed=None,public_notes=False):
    action=data.get('action')
    if not uid:raise ValueError('Nieznany profil WikiReview.')
    if action=='help_preference':
        enabled=data.get('enabled')
        if type(enabled) is not bool:raise ValueError('Nieprawidłowe ustawienie.')
        with store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT uid FROM help_users WHERE uid=?'+lock_suffix(store),(uid,)).fetchone():raise ValueError('Nieznane konto.')
            c.execute('UPDATE help_users SET enabled=? WHERE uid=?',(int(enabled),uid))
            if not enabled:c.execute("UPDATE help_requests SET state='dismissed',note='' WHERE recipient=? AND state='open'",(uid,))
        return {'ok':True}
    if action=='help_dismiss_page':
        pageid=data.get('pageid')
        if type(pageid) is not int or pageid<=0:raise ValueError('Nieprawidłowy identyfikator strony.')
        with store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            changed=c.execute("UPDATE help_requests SET state='dismissed',note='' WHERE recipient=? AND state='open' AND report_id IN (SELECT id FROM reports WHERE pageid=? AND status='open')",(uid,pageid)).rowcount
            if not changed:raise ValueError('Brak aktywnych próśb skierowanych do Ciebie przy tej stronie.')
        return {'ok':True}
    rid=data.get('id')
    if type(rid) is not int or rid<=0:raise ValueError('Nieprawidłowe zgłoszenie.')
    if action not in ('help_invite','help_dismiss','help_cancel'):raise ValueError('Nieznana czynność.')
    if action!='help_dismiss' and not can_review:raise ValueError('Operacja dostępna tylko dla redaktorów.')
    target=uid if action=='help_dismiss' else data.get('recipient')
    if not isinstance(target,str) or not target or len(target)>80:raise ValueError('Nieprawidłowy odbiorca.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE');suffix=lock_suffix(store)
        r=c.execute('SELECT id,status FROM reports WHERE id=?'+suffix,(rid,)).fetchone()
        if not r or r['status']!='open':raise ValueError('Zgłoszenie nie jest już aktywne.')
        existing=c.execute('SELECT sender,state FROM help_requests WHERE report_id=? AND recipient=?'+suffix,(rid,target)).fetchone()
        if action=='help_dismiss':
            if not existing or existing['state']!='open':raise ValueError('Brak aktywnej prośby skierowanej do Ciebie.')
            c.execute("UPDATE help_requests SET state='dismissed',note='' WHERE report_id=? AND recipient=?",(rid,uid))
        elif action=='help_cancel':
            if not existing or existing['sender']!=uid or existing['state']!='open':raise ValueError('Możesz cofnąć tylko własną aktywną prośbę.')
            c.execute("DELETE FROM help_requests WHERE report_id=? AND recipient=?",(rid,target))
        else:
            if uid==target:raise ValueError('Nie można prosić siebie o pomoc.')
            note=data.get('note','')
            if not isinstance(note,str) or len(note)>500:raise ValueError('Wiadomość może mieć do 500 znaków.')
            if existing:raise ValueError('Nie można ponownie skierować tej prośby do wybranej osoby.')
            # Consistent lock order for two accounts, serializes sender quota and incoming limit.
            account_rows={}
            for key in sorted({uid,target}):
                account_rows[key]=c.execute('SELECT * FROM help_users WHERE uid=?'+suffix,(key,)).fetchone()
            u=account_rows[target]
            if not u or not u['editor'] or not u['enabled'] or (allowed is not None and u['name'] not in allowed):raise ValueError('Wybrany redaktor jest niedostępny.')
            if not account_rows[uid]:raise ValueError('Nieznane konto.')
            n=c.execute("SELECT COUNT(*) AS n FROM help_requests WHERE report_id=? AND state='open'",(rid,)).fetchone()['n']
            if n>=MAX_PER_REPORT:raise ValueError('Osiągnięto limit aktywnych próśb dla zgłoszenia.')
            n=c.execute("SELECT COUNT(*) AS n FROM help_requests h JOIN reports r ON r.id=h.report_id WHERE h.recipient=? AND h.state='open' AND r.status='open'",(target,)).fetchone()['n']
            if n>=MAX_INCOMING:raise ValueError('Wybrany redaktor jest niedostępny.')
            stamp=datetime.now(timezone.utc).isoformat(timespec='seconds');hour=stamp[:13]
            c.execute('INSERT OR IGNORE INTO help_quota(uid,hour,count) VALUES(?,?,0)',(uid,hour))
            q=c.execute('SELECT hour,count FROM help_quota WHERE uid=?'+suffix,(uid,)).fetchone()
            count=q['count'] if q['hour']==hour else 0
            if count>=MAX_PER_HOUR:raise ValueError('Osiągnięto godzinny limit próśb o pomoc.')
            c.execute('UPDATE help_quota SET hour=?,count=? WHERE uid=?',(hour,count+1,uid))
            c.execute('INSERT INTO help_requests(report_id,recipient,sender,note,created,shared) VALUES(?,?,?,?,?,?)',(rid,target,uid,note.strip(),stamp,int(public_notes)))
    return {'ok':True}
