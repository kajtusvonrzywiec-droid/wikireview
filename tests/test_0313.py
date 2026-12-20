# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from app import DEMO,Service,Store
import help_wr
from test_server import ServerTests

class HelpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True);self.s.get({});self.p=DEMO[0];self.rid=self.store.report(self.p,'expert_needed','Redaktor A')
    def tearDown(self):self.tmp.cleanup()
    def act(self,action,actor='Redaktor A',**kw):return self.s.post({'action':action,'actor':actor,'id':self.rid,**kw})
    def invite(self,target='local-b',note='Sprawdź źródło'):return self.act('help_invite',recipient=target,note=note)
    def queue(self,actor='Redaktor B',**kw):return self.s.get({'actor':[actor],'my_help':['1'],**kw})
    def test_persistent_new_shared_note(self):
        self.invite();self.assertEqual(self.queue()['my_help_count'],1)
        q=self.queue();self.assertEqual(len(q['pages']),1);self.assertEqual(q['pages'][0]['pageid'],self.p['pageid']);self.assertEqual(q['pages'][0]['reports'][0]['help_requests'][0]['note'],'Sprawdź źródło')
        self.s=Service(Store(self.store.path),True);self.assertEqual(self.queue()['my_help_count'],1)
        self.assertEqual(self.queue('Redaktor C')['my_help_count'],0)
        v=self.s.get({'actor':['Redaktor C']});x=v['pages'][0]['reports'][0]['help_requests'][0];self.assertEqual(x['note'],'Sprawdź źródło');self.assertFalse(x['mine']);self.assertIsNone(x['recipient_id'])
    def test_dismiss_no_skip_no_confirmation_no_reinvite(self):
        self.invite();self.act('help_dismiss','Redaktor B',recipient='local-c');self.assertEqual(self.queue()['my_help_count'],0);self.assertEqual(self.store.skip_counts(),{});self.assertEqual(self.store.reports()[0]['confirmations'],[])
        with self.assertRaises(ValueError):self.invite()
        self.assertEqual(self.queue('Redaktor A')['my_help_count'],0)
    def test_skip_and_confirm_keep_request(self):
        self.invite();self.s.post({'action':'skip','actor':'Redaktor B',**{k:self.p[k] for k in ('pageid','rev','stable')}});self.act('confirm','Redaktor B');self.assertEqual(self.queue()['my_help_count'],1)
    def test_close_reopen_no_resurrection(self):
        self.invite();self.act('resolve','Redaktor C');self.assertEqual(self.queue()['my_help_count'],0);self.store.report(self.p,'expert_needed','Redaktor A');self.assertEqual(self.queue()['my_help_count'],0);self.invite();self.assertEqual(self.queue()['my_help_count'],1)
    def test_withdraw_and_demo_review_clear(self):
        self.invite();self.act('withdraw');self.assertEqual(self.queue()['my_help_count'],0);self.store.report(self.p,'expert_needed','Redaktor A');self.invite();self.s.post({'action':'accept','actor':'Redaktor B',**{k:self.p[k] for k in ('pageid','rev','stable')}});self.assertEqual(self.queue()['my_help_count'],0);self.store.reset_decisions();self.assertEqual(self.queue()['my_help_count'],0)
    def test_cancel_only_sender_and_dedup(self):
        self.invite();self.invite('local-c');self.assertEqual(self.queue()['my_help_count'],1)
        for actor in ('Redaktor B','Redaktor C'):
            with self.assertRaises(ValueError):self.act('help_cancel',actor,recipient='local-b')
        with self.assertRaises(ValueError):self.invite()
        self.act('help_cancel',recipient='local-b');self.assertEqual(self.queue()['my_help_count'],0);self.assertEqual(self.queue('Redaktor C')['my_help_count'],1)
    def test_opt_out_and_recipient_validation(self):
        self.invite();self.act('help_preference','Redaktor B',enabled=False);self.assertFalse(self.queue()['help_enabled']);self.assertEqual(self.queue()['my_help_count'],0);self.assertNotIn('local-b',[u['uid'] for u in help_wr.users(self.store,'local-a')]);self.act('help_preference','Redaktor B',enabled=True);self.assertTrue(self.queue()['help_enabled']);self.assertEqual(self.queue()['my_help_count'],0)
        for uid in ('local-reader','local-a','fake'):
            with self.assertRaises(ValueError):self.invite(uid)
        with self.assertRaises(ValueError):self.act('help_invite','Wikipedysta (bez uprawnień)',recipient='local-c')
    def test_distinct_pages_and_missing_sample(self):
        self.invite();rid=self.store.report(self.p,'technical','Redaktor A');self.s.post({'action':'help_invite','actor':'Redaktor A','id':rid,'recipient':'local-b'});self.assertEqual(self.queue()['my_help_count'],1)
        second=DEMO[1];rid=self.store.report(second,'technical','Redaktor A');self.s.post({'action':'help_invite','actor':'Redaktor A','id':rid,'recipient':'local-b'});q=self.queue(limit=['1']);self.assertEqual(q['my_help_count'],2);self.assertEqual(len(q['help_missing']),1);self.assertEqual(q['help_missing'][0]['report_id'],rid)
    def test_dismiss_entire_page_only_own_requests(self):
        self.invite();self.invite('local-c');rid=self.store.report(self.p,'technical','Redaktor A');self.s.post({'action':'help_invite','actor':'Redaktor A','id':rid,'recipient':'local-b'});self.act('help_dismiss_page','Redaktor B',pageid=self.p['pageid']);self.assertEqual(self.queue()['my_help_count'],0);self.assertEqual(self.queue('Redaktor C')['my_help_count'],1);self.assertEqual(self.store.skip_counts(),{});self.assertEqual(len([r for r in self.store.reports() if r['status']=='open']),2)
    def test_previous_version_request_persists(self):
        p=DEMO[1];rid=self.store.report(p,'technical','Redaktor A');self.s.post({'action':'help_invite','actor':'Redaktor A','id':rid,'recipient':'local-b'});self.s.post({'action':'accept_partial','actor':'Redaktor A',**{k:p[k] for k in ('pageid','rev','stable')},'target_rev':self.s.revisions({k:[str(p[k])] for k in ('pageid','rev','stable')})['revisions'][0]['new']});q=self.queue();self.assertEqual(q['my_help_count'],1);self.assertTrue(any(x['mine'] for r in q['pages'][0]['reports']+q['pages'][0]['previous_reports'] for x in r.get('help_requests',[])))

class HelpServerTests(unittest.TestCase):
    # Reuse the WSGI harness without inheriting and rerunning all its tests.
    setUp=ServerTests.setUp;tearDown=ServerTests.tearDown;call=ServerTests.call;login=ServerTests.login
    def test_server_identity_privacy_csrf_and_rights(self):
        a,ta=self.login('A');b,tb=self.login('B');p=DEMO[0];rid=self.call('/api/action','POST',a,ta,{'action':'report','reason':'technical',**{k:p[k] for k in ('pageid','rev','stable')}})['body']['id'];payload={'action':'help_invite','id':rid,'recipient':'2','actor':'B','uid':'2','note':'prywatna wiadomość'}
        self.assertEqual(self.call('/api/help-action','POST',a,'wrong',payload)['status'],403)
        self.assertEqual(self.call('/api/help-action','POST',a,ta,payload)['status'],200)
        self.assertEqual(self.call('/api/pages?my_help=1&actor=B&help_uid=2',cookie=a)['body']['my_help_count'],0)
        q=self.call('/api/pages?my_help=1&actor=A',cookie=b)['body'];self.assertEqual(q['my_help_count'],1);self.assertEqual(q['pages'][0]['reports'][0]['help_requests'][0]['sender'],'A')
        self.assertEqual(self.call('/api/help-action','POST',b,tb,{'action':'help_cancel','id':rid,'recipient':'2'})['status'],400)
        self.web.editor=lambda n:n=='A'
        self.assertEqual(self.call('/api/help-action','POST',b,tb,{'action':'help_invite','id':rid,'recipient':'1'})['status'],400)
        self.assertEqual(self.call('/api/help-action','POST',b,tb,{'action':'help_dismiss','id':rid,'recipient':'1'})['status'],200)
        self.assertEqual(self.call('/api/pages?my_help=1',cookie=b)['body']['my_help_count'],0)
    def test_self_dismiss_without_wikimedia_api(self):
        a,ta=self.login('A');b,tb=self.login('B');p=DEMO[0];rid=self.call('/api/action','POST',a,ta,{'action':'report','reason':'technical',**{k:p[k] for k in ('pageid','rev','stable')}})['body']['id'];self.assertEqual(self.call('/api/help-action','POST',a,ta,{'action':'help_invite','id':rid,'recipient':'2'})['status'],200)
        def unavailable(name):raise OSError('API unavailable')
        self.web.editor=unavailable
        self.assertEqual(self.call('/api/help-action','POST',b,tb,{'action':'help_dismiss_page','pageid':p['pageid']})['status'],200);self.assertEqual(help_wr.mine(self.db,'2'),0)
    def test_server_registry_rename_and_route(self):
        a,ta=self.login('A');b,tb=self.login('B');self.assertEqual(self.call('/my-help',cookie=b)['status'],200);self.assertEqual(self.call('/api/help-users?q=B',cookie=a)['body']['users'],[{'uid':'2','name':'B'}]);help_wr.register(self.db,2,'Nowa nazwa',True);self.assertEqual(self.call('/api/help-users',cookie=a)['body']['users'],[]) # no longer in pilot allowlist

# Avoid unittest collecting imported ServerTests twice.
del ServerTests
