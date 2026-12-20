# SPDX-License-Identifier: AGPL-3.0-or-later
"""Server-side short-lived OAuth state and sessions. No bearer tokens or raw session IDs."""
import hashlib,hmac,re,secrets,time

def digest(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()
def valid(value):return isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{43}',value))

def init(c,maria=False):
    for sql in (
        'CREATE TABLE IF NOT EXISTS wr_sessions (sid CHAR(64) PRIMARY KEY, uid BIGINT, name VARCHAR(255), state_hash CHAR(64), csrf CHAR(43), expires DOUBLE NOT NULL, checked DOUBLE, editor INTEGER)',
        'CREATE TABLE IF NOT EXISTS wr_session_skips (sid CHAR(64) NOT NULL, pageid BIGINT NOT NULL, rev BIGINT NOT NULL, stable BIGINT NOT NULL, PRIMARY KEY(sid,pageid,rev,stable), FOREIGN KEY(sid) REFERENCES wr_sessions(sid) ON DELETE CASCADE)'
    ):c.execute(sql+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin' if maria else ''))
    c.execute('CREATE INDEX IF NOT EXISTS wr_sessions_expires ON wr_sessions(expires)')
    c.execute('CREATE INDEX IF NOT EXISTS wr_sessions_uid ON wr_sessions(uid)')

def _lock(store):return ' FOR UPDATE' if store.maria else ''
def prune(c,now):
    c.execute('DELETE FROM wr_session_skips WHERE sid IN (SELECT sid FROM wr_sessions WHERE expires<=?)',(now,))
    c.execute('DELETE FROM wr_sessions WHERE expires<=?',(now,))

def _delete(c,sid_hash):
    c.execute('DELETE FROM wr_session_skips WHERE sid=?',(sid_hash,))
    c.execute('DELETE FROM wr_sessions WHERE sid=?',(sid_hash,))

class Sessions:
    def __init__(self,store):self.store=store
    def get(self,sid,now):
        if not valid(sid):return None
        with self.store.db() as c:
            r=c.execute('SELECT uid,name,csrf,expires,checked,editor FROM wr_sessions WHERE sid=? AND expires>? AND uid IS NOT NULL',(digest(sid),now)).fetchone()
        return {**dict(r),'editor':bool(r['editor'])} if r else None
    def start(self,sid,now):
        state=secrets.token_urlsafe(32);new=secrets.token_urlsafe(32)
        with self.store.db() as c:
            c.execute('BEGIN IMMEDIATE');prune(c,now)
            if valid(sid):_delete(c,digest(sid))
            if c.execute('SELECT COUNT(*) AS n FROM wr_sessions').fetchone()['n']>=2000:raise ValueError('Zbyt wiele sesji. Spróbuj później.')
            c.execute('INSERT INTO wr_sessions(sid,state_hash,expires) VALUES(?,?,?)',(digest(new),digest(state),now+600))
        return state,new
    def consume(self,sid,state,now):
        if not valid(sid) or not valid(state):return False
        key=digest(sid)
        with self.store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT state_hash FROM wr_sessions WHERE sid=? AND expires>? AND uid IS NULL'+_lock(self.store),(key,now)).fetchone()
            if not r or not r['state_hash'] or not hmac.compare_digest(r['state_hash'],digest(state)):return False
            _delete(c,key);return True
    def create(self,uid,name,editor,now):
        new=secrets.token_urlsafe(32)
        with self.store.db() as c:
            c.execute('INSERT INTO wr_sessions(sid,uid,name,csrf,expires,checked,editor) VALUES(?,?,?,?,?,?,?)',(digest(new),uid,name,secrets.token_urlsafe(32),now+28800,now,int(editor)))
        return new
    def update_rights(self,sid,editor,now):
        if valid(sid):
            with self.store.db() as c:c.execute('UPDATE wr_sessions SET editor=?,checked=? WHERE sid=? AND expires>? AND uid IS NOT NULL AND checked<=?',(int(editor),now,digest(sid),now,now))
    def delete(self,sid):
        if valid(sid):
            with self.store.db() as c:
                c.execute('BEGIN IMMEDIATE');_delete(c,digest(sid))
    def skipped(self,sid):
        if not valid(sid):return set()
        with self.store.db() as c:return {(r['pageid'],r['rev'],r['stable']) for r in c.execute('SELECT pageid,rev,stable FROM wr_session_skips WHERE sid=?',(digest(sid),))}
    def skip(self,sid,key,undo=False):
        if not valid(sid):raise ValueError('Sesja wygasła.')
        sid_hash=digest(sid)
        with self.store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT uid FROM wr_sessions WHERE sid=? AND expires>? AND uid IS NOT NULL'+_lock(self.store),(sid_hash,time.time())).fetchone()
            if not r:raise ValueError('Sesja wygasła.')
            args=(sid_hash,*key)
            present=c.execute('SELECT pageid FROM wr_session_skips WHERE sid=? AND pageid=? AND rev=? AND stable=?',args).fetchone()
            if undo:
                if not present:raise ValueError('Nie można cofnąć tego pominięcia.')
                c.execute('DELETE FROM wr_session_skips WHERE sid=? AND pageid=? AND rev=? AND stable=?',args)
                c.execute('UPDATE skips SET count=count-1 WHERE pageid=? AND rev=? AND stable=? AND count>0',key)
                c.execute('DELETE FROM skips WHERE pageid=? AND rev=? AND stable=? AND count=0',key)
                return {'ok':True}
            if present:raise ValueError('Już pominięto tę wersję w tej sesji.')
            c.execute('INSERT INTO wr_session_skips(sid,pageid,rev,stable) VALUES(?,?,?,?)',args)
            c.execute('INSERT INTO skips(pageid,rev,stable,count) VALUES(?,?,?,1) ON CONFLICT(pageid,rev,stable) DO UPDATE SET count=count+1',key)
            return {'ok':True,'undo_token':'session'}

def remove_account(c,uid):
    c.execute('DELETE FROM wr_session_skips WHERE sid IN (SELECT sid FROM wr_sessions WHERE uid=?)',(uid,))
    c.execute('DELETE FROM wr_sessions WHERE uid=?',(uid,))
