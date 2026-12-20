# SPDX-License-Identifier: AGPL-3.0-or-later
"""Centralna baza. SQLite wyłącznie do lokalnych testów; ToolsDB w pilotażu."""
import os, json, time, sqlite3
from contextlib import contextmanager
from pathlib import Path
from app import Store
import help_wr
import collaboration_wr as collab
import triage_wr

EXTRA = '''CREATE TABLE IF NOT EXISTS queue_snapshot (id INTEGER PRIMARY KEY, stamp REAL NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS personal_queues (uid INTEGER PRIMARY KEY, version INTEGER NOT NULL, payload TEXT NOT NULL);'''
MARIA = '''CREATE TABLE IF NOT EXISTS reports(id BIGINT AUTO_INCREMENT PRIMARY KEY, pageid BIGINT NOT NULL, rev BIGINT NOT NULL, stable BIGINT NOT NULL, reason VARCHAR(40) NOT NULL, actor VARCHAR(255) NOT NULL, note TEXT NOT NULL DEFAULT '', status VARCHAR(16) NOT NULL DEFAULT 'open', created VARCHAR(32) NOT NULL, UNIQUE(pageid,rev,stable,reason));
CREATE TABLE IF NOT EXISTS confirmations(report_id BIGINT NOT NULL, actor VARCHAR(255) NOT NULL, created VARCHAR(32) NOT NULL, kind VARCHAR(16) NOT NULL DEFAULT 'unable', PRIMARY KEY(report_id,actor), FOREIGN KEY(report_id) REFERENCES reports(id));
CREATE TABLE IF NOT EXISTS events(id BIGINT AUTO_INCREMENT PRIMARY KEY, report_id BIGINT NOT NULL, actor VARCHAR(255) NOT NULL, action VARCHAR(32) NOT NULL, detail TEXT NOT NULL, created VARCHAR(32) NOT NULL, FOREIGN KEY(report_id) REFERENCES reports(id));
CREATE TABLE IF NOT EXISTS follows(actor VARCHAR(255) NOT NULL, kind VARCHAR(16) NOT NULL, value VARCHAR(255) NOT NULL, PRIMARY KEY(actor,kind,value));
CREATE TABLE IF NOT EXISTS skips(pageid BIGINT NOT NULL, rev BIGINT NOT NULL, stable BIGINT NOT NULL, count BIGINT NOT NULL DEFAULT 0, PRIMARY KEY(pageid,rev,stable));
CREATE TABLE IF NOT EXISTS demo_decisions(pageid BIGINT NOT NULL, rev BIGINT NOT NULL, stable BIGINT NOT NULL, decision VARCHAR(16) NOT NULL, reason VARCHAR(40) NOT NULL DEFAULT '', summary TEXT, created VARCHAR(32), PRIMARY KEY(pageid,rev,stable));
CREATE TABLE IF NOT EXISTS queue_snapshot(id INTEGER PRIMARY KEY, stamp DOUBLE NOT NULL, payload LONGTEXT NOT NULL);
CREATE TABLE IF NOT EXISTS personal_queues(uid BIGINT PRIMARY KEY, version BIGINT NOT NULL, payload MEDIUMTEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daily_stats(day VARCHAR(10) PRIMARY KEY, payload LONGTEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stats_meta(id INTEGER PRIMARY KEY, started VARCHAR(32) NOT NULL);'''

class Cursor:
    def __init__(self,cur): self.cur=cur
    def __iter__(self): return iter(self.cur.fetchall())
    def fetchone(self): return self.cur.fetchone()
    def fetchall(self): return self.cur.fetchall()
    @property
    def lastrowid(self): return self.cur.lastrowid
    @property
    def rowcount(self): return self.cur.rowcount

class MariaConnection:
    def __init__(self,c): self.c=c
    def execute(self,sql,args=()):
        if sql=='BEGIN IMMEDIATE': return self.c.begin()
        sql=sql.replace('?', '%s').replace('INSERT OR IGNORE','INSERT IGNORE')
        sql=sql.replace(' ON CONFLICT(report_id,actor) DO UPDATE SET kind=excluded.kind,created=excluded.created WHERE confirmations.kind!=excluded.kind', ' ON DUPLICATE KEY UPDATE created=IF(kind<>VALUES(kind),VALUES(created),created),kind=VALUES(kind)')
        sql=sql.replace(' ON CONFLICT(pageid,rev,stable) DO UPDATE SET count=count+1',' ON DUPLICATE KEY UPDATE count=count+1')
        sql=sql.replace(' ON CONFLICT(id) DO UPDATE SET stamp=excluded.stamp,payload=excluded.payload',' ON DUPLICATE KEY UPDATE stamp=VALUES(stamp),payload=VALUES(payload)')
        cur=self.c.cursor();cur.execute(sql,args);return Cursor(cur)

class CentralStore(Store):
    def __init__(self, path=None):
        self.maria=path is None
        if not self.maria:
            super().__init__(path)
            with self.db() as c:c.executescript(EXTRA)
            import sessions_wr
            with self.db() as c:sessions_wr.init(c)
        else:
            self.name=os.environ['WR_DB_NAME']
            with self.db() as c:
                for sql in MARIA.split(';'):
                    if sql.strip():c.execute(sql+' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin')
                from app import now
                c.execute('INSERT IGNORE INTO stats_meta(id,started) VALUES(1,?)',(now(),))
                from performance_wr import init_cache, INDEXES
                init_cache(c)
                for sql in INDEXES:c.execute(sql)
                help_wr.init(c,maria=True)
                triage_wr.init(c,maria=True)
                collab.init(c,maria=True)
                import privacy_wr
                privacy_wr.init(c,maria=True)
                import sessions_wr
                sessions_wr.init(c,maria=True)
                import queue_signals_wr
                queue_signals_wr.init(c,maria=True)
    @contextmanager
    def db(self):
        if not self.maria:
            with super().db() as c:yield c
            return
        import pymysql
        kwargs={'host':'tools-readonly.db.svc.wikimedia.cloud' if getattr(self,'read_replica',False) else 'tools.db.svc.wikimedia.cloud','database':self.name,'charset':'utf8mb4','cursorclass':pymysql.cursors.DictCursor,'connect_timeout':10,'read_timeout':30,'write_timeout':30}
        if os.environ.get('WR_DB_USER'):
            kwargs.update(user=os.environ['WR_DB_USER'],password=os.environ['WR_DB_PASSWORD'])
        elif os.environ.get('TOOL_TOOLSDB_USER'):
            kwargs.update(user=os.environ['TOOL_TOOLSDB_USER'],password=os.environ['TOOL_TOOLSDB_PASSWORD'])
        else:kwargs['read_default_file']=str(Path(os.environ.get('TOOL_DATA_DIR',str(Path.home())))/'replica.my.cnf')
        conn=pymysql.connect(**kwargs)
        try:
            yield MariaConnection(conn);conn.commit()
        except BaseException:conn.rollback();raise
        finally:conn.close()
    def snapshot_stamp(self):
        with self.db() as c:r=c.execute('SELECT stamp FROM queue_snapshot WHERE id=1').fetchone()
        return r['stamp'] if r else None
    def snapshot(self):
        with self.db() as c:r=c.execute('SELECT stamp,payload FROM queue_snapshot WHERE id=1').fetchone()
        if r is None:return None
        return r['stamp'],json.loads(r['payload'])
    def publish(self,pages,sizes,stamp=None,state=None):
        with self.db() as c:c.execute('INSERT INTO queue_snapshot(id,stamp,payload) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET stamp=excluded.stamp,payload=excluded.payload',(time.time() if stamp is None else stamp,json.dumps({'pages':pages,'sizes':sizes,**({'sync':state} if state else {})},ensure_ascii=False,separators=(',',':'))))
    @contextmanager
    def sync_lock(self,job="queue"):
        if job not in ("queue","signals"):raise ValueError("Nieznany rodzaj blokady.")
        if self.maria:
            with self.db() as c:
                import hashlib
                lockname=('wr_sync_' if job=='queue' else 'wr_signals_')+hashlib.sha256(self.name.encode()).hexdigest()[:40]
                acquired=c.execute('SELECT GET_LOCK(?,0) AS ok',(lockname,)).fetchone()['ok']==1
                try:yield acquired
                finally:
                    if acquired:c.execute('SELECT RELEASE_LOCK(?)',(lockname,))
        else:
            # Cross-process local lock; released by OS even after a crash.
            lockfile=str(self.path)+('.sync.lock' if job=='queue' else '.signals.lock')
            with open(lockfile,'a+b') as handle:
                handle.seek(0,2)
                if not handle.tell():handle.write(b'0');handle.flush()
                handle.seek(0);acquired=False
                if os.name=='nt':
                    import msvcrt
                    try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1);acquired=True
                    except OSError:pass
                else:
                    import fcntl
                    try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);acquired=True
                    except BlockingIOError:pass
                try:yield acquired
                finally:
                    if acquired:
                        if os.name=='nt':handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
                        else:fcntl.flock(handle,fcntl.LOCK_UN)
    def presets(self,uid):
        with self.db() as c:r=c.execute('SELECT version,payload FROM personal_queues WHERE uid=?',(uid,)).fetchone()
        return {'version':r['version'],'items':json.loads(r['payload'])} if r else {'version':0,'items':[]}
    def save_presets(self,uid,version,items):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT version FROM personal_queues WHERE uid=?'+(' FOR UPDATE' if self.maria else ''),(uid,)).fetchone()
            if (row['version'] if row else 0)!=version:raise ValueError('Kolejki zmieniono na innym urządzeniu. Odśwież stronę.')
            payload=json.dumps(items,ensure_ascii=False)
            if row:c.execute('UPDATE personal_queues SET version=?,payload=? WHERE uid=?',(version+1,payload,uid))
            else:c.execute('INSERT INTO personal_queues(uid,version,payload) VALUES(?,?,?)',(uid,version+1,payload))
        return {'version':version+1,'items':items}
