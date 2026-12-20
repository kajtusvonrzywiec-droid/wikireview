# SPDX-License-Identifier: AGPL-3.0-or-later
import tempfile,unittest
from pathlib import Path
from app import Store,Service
import draft_wr

class DraftMoveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db');self.s=Service(self.store,True)
        self.pages=self.s.get({'queue':['new']})['pages']
    def tearDown(self):self.tmp.cleanup()
    def submit(self,p,**kw):
        data={'actor':'Redaktor A','action':'draft',**{k:p[k] for k in ('pageid','rev','stable')},'reason':'refs','summary':'Test','target':'Wikipedysta:Autor demo 1/Brudnopis','advice':'* Uzupełnij źródła','message':'Cześć!\n* Uzupełnij źródła',**kw}
        return self.s.post(data)
    def test_multiple_recommendations_and_collision(self):
        self.submit(self.pages[0],advice='* Źródła\n* Styl',message='Cześć!\n* Źródła\n* Styl')
        with self.assertRaisesRegex(ValueError,'już istnieje'):self.submit(self.pages[1],target='Wikipedysta:Autor_demo_1/Brudnopis')
        self.assertEqual(len(self.s.get({'queue':['new']})['pages']),2)
        self.store.reset_decisions();self.submit(self.pages[1]);self.assertEqual(len(self.store.decisions()),1)
    def test_required_fields(self):
        for kw in [{'target':'Artykuł'},{'summary':''},{'message':''},{'advice':''},{'message':'Ogólnik'},{'reason':'invalid'}]:
            with self.assertRaises(ValueError):self.submit(self.pages[0],**kw)
        self.assertFalse(self.store.decisions())
    def test_dnu_and_no_writes(self):
        p=self.pages[0];self.s.post({'actor':'Redaktor A','action':'dnu',**{k:p[k] for k in ('pageid','rev','stable')},'reason':'dnu','summary':'Test'})
        with self.assertRaisesRegex(ValueError,'DNU'):self.submit(p)
        self.s.demo=False
        with self.assertRaisesRegex(ValueError,'nie edytuje'):self.submit(self.pages[1])
    def test_target_title(self):
        self.assertEqual(draft_wr.target_title('Autor','Hasło'),'Wikipedysta:Autor/Hasło')
        self.assertEqual(draft_wr.target_title(None,'Hasło'),'Wikipedysta:Brudnopis gościnny/Hasło')
    def test_migration_and_no_message_storage(self):
        self.submit(self.pages[0]);s=Store(self.store.path);row=next(iter(s.decisions().values()));self.assertEqual(row['draft_target'],'Wikipedysta:Autor demo 1/Brudnopis');self.assertNotIn('message',row)
