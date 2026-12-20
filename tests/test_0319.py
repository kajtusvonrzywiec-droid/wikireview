# SPDX-License-Identifier: AGPL-3.0-or-later
import os, tempfile, unittest, sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import backup_wr as b
import privacy_wr as p
import help_wr as h
import collaboration_wr as collab
from app import Store,Service,DEMO
from server_store import CentralStore
import test_server
from test_0311 import p as page

class NewPrivacy(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=CentralStore(self.root/'db');self.s=Service(self.store,True)
        self.s.get({});self.page=DEMO[0]
        self.rid=self.store.report(self.page,'technical','Redaktor A','local-a')
    def tearDown(self):self.tmp.cleanup()
    def test_old_schema_migration_preserves_private_notes(self):
        # Simulate the real 0.3.18 table, then run additive migration.
        with self.store.db() as c:
            c.execute('DROP TABLE help_requests')
            c.execute('CREATE TABLE help_requests(report_id BIGINT NOT NULL,recipient VARCHAR(80) NOT NULL,sender VARCHAR(80) NOT NULL,note VARCHAR(500) NOT NULL,created VARCHAR(32) NOT NULL,state VARCHAR(16) NOT NULL DEFAULT \'open\',PRIMARY KEY(report_id,recipient))')
            c.execute('INSERT INTO help_requests(report_id,recipient,sender,note,created) VALUES(?,?,?,?,?)',(self.rid,'local-b','local-a','tajna',p.stamp()))
        self.store=CentralStore(self.root/'db')
        for uid,note in [('local-a','tajna'),('local-b','tajna'),('local-c','')]:
            rows=self.store.reports();h.attach(self.store,rows,uid);self.assertEqual(rows[0]['help_requests'][0]['note'],note)
        h.change(self.store,'local-a',{'action':'help_invite','id':self.rid,'recipient':'local-c','note':'wspólna'},True,public_notes=True)
        rows=self.store.reports();h.attach(self.store,rows,'local-admin')
        self.assertEqual([x['note'] for x in rows[0]['help_requests']],['','wspólna'])
    def test_retain_counts_and_reopen(self):
        self.store.change(self.rid,'Redaktor B','confirm')
        self.store.change(self.rid,'Redaktor C','confirm')
        self.store.change(self.rid,'Redaktor B','note','dane testowe')
        self.store.change(self.rid,'Redaktor C','resolve')
        old='2024-01-01T00:00:00+00:00'
        with self.store.db() as c:
            c.execute('UPDATE reports SET created=?',(old,));c.execute('UPDATE events SET created=?',(old,))
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertEqual(p.retention(self.store,False,now)['closed_reports'],1)
        self.assertEqual(self.store.reports()[0]['actor'],'Redaktor A')
        self.assertTrue(p.retention(self.store,True,now)['applied'])
        report=self.store.reports()[0];self.assertEqual(report['actor'],p.REDACTED);self.assertEqual(len(report['confirmations']),2)
        self.assertTrue(all(not e['detail'] for e in report['events']))
        self.assertEqual(p.retention(self.store,True,now)['closed_reports'],0)
        self.assertEqual(self.store.report(self.page,'technical','Redaktor B','local-b'),self.rid)
        self.assertEqual(self.store.reports()[0]['actor'],'Redaktor B')
        self.assertEqual(collab.own_reports(self.store,'local-b','Redaktor B')['total'],1)
    def test_remove_preserves_other_users(self):
        collab.edit_later(self.store,'local-a',{'pageid':self.page['pageid'],'enabled':True},self.page)
        collab.edit_later(self.store,'local-b',{'pageid':self.page['pageid'],'enabled':True},self.page)
        self.store.change(self.rid,'Redaktor B','confirm')
        p.remove_account(self.store,'local-a',['Redaktor A'],True)
        self.assertEqual(collab.later(self.store,'local-a'),[]);self.assertEqual(len(collab.later(self.store,'local-b')),1)
        self.assertEqual(self.store.reports()[0]['confirmations'],['Redaktor B'])
        self.assertEqual(self.store.reports()[0]['actor'],p.REDACTED)
    def test_moderator_can_remove_single_note(self):
        self.store.change(self.rid,'Redaktor A','note','do usunięcia')
        event=self.store.reports()[0]['events'][-1]
        with self.store.db() as c:eid=c.execute("SELECT id FROM events WHERE report_id=? AND action='note'",(self.rid,)).fetchone()['id']
        p.redact_text(self.store,event_id=eid,apply=False)
        self.assertEqual(self.store.reports()[0]['events'][-1]['detail'],event['detail'])
        p.redact_text(self.store,event_id=eid,apply=True)
        self.assertEqual(self.store.reports()[0]['events'][-1]['detail'],'')
        h.change(self.store,'local-a',{'action':'help_invite','id':self.rid,'recipient':'local-b','note':'do usunięcia'},True)
        p.redact_text(self.store,report_id=self.rid,recipient='local-b',apply=True)
        self.assertEqual(h.mine(self.store,'local-b'),1)
        self.assertEqual(h.mine(self.store,'local-b',True)[0]['note'],'')
    def test_export_is_private(self):
        h.change(self.store,'local-a',{'action':'help_invite','id':self.rid,'recipient':'local-b','note':'priv'},True)
        got=p.export_account(self.store,'local-b','Redaktor B')
        self.assertNotIn('priv',str(got));self.assertEqual(got['reports'],[])
        self.assertEqual(p.export_account(self.store,'local-a','Redaktor A')['requests_sent'][0]['note'],'priv')
    def test_metadata_hidden_after_cache(self):
        s=Service(self.store);a=page(1);s.pages=[a];q={k:[str(a[k])] for k in ('pageid','rev','stable')}
        def response(hidden=False,missing=False):
            rows=[{'revid':a['rev'],'parentid':a['stable'],'size':100,'user':'A','comment':'prywatny'}, {'revid':a['stable'],'size':80}]
            if hidden:rows[0].update(userhidden=True,commenthidden=True)
            if missing:rows=rows[1:]
            return {'query':{'pages':[{'pageid':1,'revisions':rows}]}}
        with patch('app.api',side_effect=[response(),response(True),response(missing=True)]):
            self.assertEqual(s.revisions(q)['revisions'][0]['author'],'A')
            got=s.revisions(q)['revisions'][0];self.assertIsNone(got['author']);self.assertIsNone(got['comment'])
            with self.assertRaises(ValueError):s.revisions(q)
            self.assertFalse(s.history_cache)
    @unittest.skipIf(b.AESGCM is None,'optional cryptography not installed')
    def test_encrypted_restore_roundtrip_corruption_and_rotation(self):
        private=self.root/'private.pem';public=self.root/'public.pem';password=b'test-only-password!'
        b.keygen(private,public,password)
        self.store.change(self.rid,'Redaktor A','note','testowy sekret')
        self.store.save_presets(1,0,[{'name':'Zachowaj','settings':{}}])
        with self.store.db() as c:c.execute('INSERT INTO revision_sizes(revision,size,expires) VALUES(?,?,?)',(99,9,9999999999))
        d=self.root/'backups';dest=b.create(self.store,d,public,include_demo=True)
        self.assertNotIn(b'testowy sekret',dest.read_bytes());self.assertNotIn(b'Zachowaj',dest.read_bytes())
        got=b.decrypt(dest,private,password);target=self.root/'new.sqlite';counts=b.restore_test(got,target);self.assertEqual(counts['reports'],1)
        s=CentralStore(target);self.assertEqual(s.reports()[0]['events'][-1]['detail'],'testowy sekret');self.assertEqual(s.presets(1)['items'][0]['name'],'Zachowaj')
        with s.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM revision_sizes').fetchone()['n'],0)
        with self.assertRaises(FileExistsError):b.restore_test(got,target)
        corrupt=d/'corrupt.wrb';z=bytearray(dest.read_bytes());z[-1]^=1;corrupt.write_bytes(z)
        with self.assertRaises(Exception):b.decrypt(corrupt,private,password)
        old=d/'wr-backup-20240101T000000000000Z-000000000000.wrb';old.write_bytes(b'old')
        other=d/'unrelated.wrb';other.write_bytes(b'keep')
        b.rotate(d);self.assertFalse(old.exists());self.assertTrue(other.exists());self.assertTrue(dest.exists());self.assertEqual(b.status(d)['count'],1)
class ServerPrivacy(unittest.TestCase):
    setUp=test_server.ServerTests.setUp;tearDown=test_server.ServerTests.tearDown;call=test_server.ServerTests.call;login=test_server.ServerTests.login
    def test_export_identity_and_admin_access(self):
        self.assertEqual(self.call('/api/privacy-export')['status'],401)
        a,ta=self.login('A');bb,tb=self.login('B')
        self.assertEqual(self.call('/api/privacy-export?uid=2',cookie=a)['body']['account']['name'],'A')
        self.assertEqual(self.call('/api/backup-status',cookie=a)['status'],403)
        self.web.backup_admins={'A'}
        self.assertEqual(self.call('/api/backup-status',cookie=a)['status'],200)
        self.assertEqual(self.call('/api/backup-status',cookie=bb)['status'],403)

    def test_server_shared_notes_flag_and_legacy(self):
        self.web.allowlist.add('C')
        aa,ta=self.login('A');bb,tb=self.login('B');cc,tc=self.login('C')
        pg=DEMO[0];key={k:pg[k] for k in ('pageid','rev','stable')}
        rid=self.call('/api/action','POST',aa,ta,{'action':'report','reason':'technical',**key})['body']['id']
        self.web.public_help_notes=False
        self.assertEqual(self.call('/api/help-action','POST',aa,ta,{'action':'help_invite','id':rid,'recipient':'2','note':'stara prywatna'})['status'],200)
        self.web.public_help_notes=True
        rid2=self.call('/api/action','POST',aa,ta,{'action':'report','reason':'expert_needed',**key})['body']['id']
        self.assertEqual(self.call('/api/help-action','POST',aa,ta,{'action':'help_invite','id':rid2,'recipient':'2','note':'nowa wspólna'})['status'],200)
        out=self.call('/api/pages',cookie=cc)['body']
        notes={r['id']:r['help_requests'][0]['note'] for p in out['pages'] for r in p['reports'] if r['help_requests']}
        self.assertEqual(notes[rid],'');self.assertEqual(notes[rid2],'nowa wspólna')
        self.assertEqual(self.call('/api/pages')['status'],401)
