# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression tests for real MediaWiki category flags and snapshot filtering."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app import pending
from new_wr import pending as new_pending
from server import SnapshotService
from server_store import CentralStore
from signals_wr import visible_category
from sync_queue import CATEGORY_SCHEMA, incremental_pages, synchronize

ROOT = 'Kategoria:Ostrogscy herbu własnego'
CHILD = 'Kategoria:Potomkowie Ostrogskich'
HIDDEN = 'Kategoria:Ukryta'
LEGACY_HIDDEN = 'Kategoria:Ukryta starszy format'
AWARD = 'Kategoria:Dobre Artykuły'
CATEGORIES = [
    {'title': ROOT, 'hidden': False},
    {'title': HIDDEN, 'hidden': True},
    {'title': LEGACY_HIDDEN, 'hidden': ''},
    {'title': AWARD, 'hidden': True},
    {'title': 'Kategoria:Historia'},
]

def page(pid=1, title='Artykuł testowy', categories=None):
    return {'pageid':pid,'ns':0,'title':title,'lastrevid':pid+1000,
            'length':200,'flagged':{'stable_revid':pid+100,'pending_since':'2026-01-01T00:00:00Z'},
            'categories':CATEGORIES if categories is None else categories}

def full_fetch(q):
    if 'revids' in q:
        return {'query':{'pages':[{'revisions':[{'revid':int(i),'size':100} for i in q['revids'].split('|')]}]}}
    if q.get('generator')=='oldreviewedpages':
        # The second response carries additional category properties for the same page.
        if 'clcontinue' not in q:
            return {'query':{'pages':[page(categories=CATEGORIES[:2]),page(2,'Drugi artykuł',[{'title':CHILD,'hidden':False}])]},
                    'continue':{'clcontinue':'1|abc','continue':'||'}}
        return {'query':{'pages':[{'pageid':1,'categories':CATEGORIES[2:]}]}}
    raise AssertionError(q)

class Categories(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=CentralStore(Path(self.tmp.name)/'test.sqlite3')

    def tearDown(self):
        self.tmp.cleanup()

    def test_api_flags(self):
        self.assertEqual([visible_category(c) for c in CATEGORIES],[True,False,False,False,True])

    def test_full_snapshot_inclusion_exclusion_and_title(self):
        self.assertTrue(synchronize(self.store,full_fetch))
        stamp,payload=self.store.snapshot()
        self.assertEqual(payload['sync']['category_schema'],CATEGORY_SCHEMA)
        first=next(p for p in payload['pages'] if p['pageid']==1)
        self.assertEqual(first['categories'],sorted([ROOT,'Kategoria:Historia']))
        self.assertEqual(first['quality'],'da')
        s=SnapshotService(self.store)
        with patch('app.descendants',side_effect=AssertionError('depth 0 must not fetch category tree')):
            self.assertEqual(s.get({'search':['Artykuł testowy']})['total'],1)
            r=s.get({'category':['ostrogscy_herbu_własnego']})
            self.assertEqual([p['pageid'] for p in r['pages']],[1])
            self.assertIn(ROOT,r['category_suggestions'])
            self.assertEqual([p['pageid'] for p in s.get({'exclude':[ROOT]})['pages']],[2])
            self.assertEqual(s.get({'category':[HIDDEN]})['total'],0)
            self.assertEqual(s.get({'category':[LEGACY_HIDDEN]})['total'],0)

    def test_old_snapshot_forces_full_rebuild_even_if_incremental_requested(self):
        bad=pending(fetch=full_fetch)
        for p in bad:p['categories']=[]
        self.store.publish(bad,{},state={'cursor':time.time(),'full_at':time.time()})
        self.assertTrue(synchronize(self.store,full_fetch,incremental=True))
        _,p=self.store.snapshot()
        self.assertEqual(p['sync']['mode'],'full')
        self.assertEqual(p['sync']['category_schema'],CATEGORY_SCHEMA)
        self.assertEqual(SnapshotService(self.store).get({'category':[ROOT]})['total'],1)

    def test_incremental_categories(self):
        def fetch(q):
            if q.get('list')=='recentchanges':return {'query':{'recentchanges':[{'pageid':1}]}}
            if q.get('list')=='logevents':return {'query':{'logevents':[]}}
            return {'query':{'pages':[page()]}}
        result,_=incremental_pages([],fetch,100,200)
        self.assertEqual(result[0]['categories'],sorted([ROOT,'Kategoria:Historia']))
        self.assertEqual(result[0]['quality'],'da')

    def test_new_page_categories(self):
        p=page();p.pop('flagged');p['revisions']=[{'revid':p['lastrevid'],'timestamp':'2026-01-01T00:00:00Z'}]
        results=new_pending(lambda q:{'query':{'pages':[p]}})
        self.assertEqual(results[0]['categories'],sorted([ROOT,'Kategoria:Historia']))
        self.assertEqual(results[0]['quality'],'da')

    def test_inactive_counters_do_not_fetch_tree_and_active_does(self):
        synchronize(self.store,full_fetch)
        s=SnapshotService(self.store)
        countsets=json.dumps([{'category':ROOT,'depth':'1'},{'category':ROOT,'depth':'0'},{'exclude':ROOT,'depth':'1'}])
        with patch('app.descendants',return_value={ROOT,CHILD}) as tree:
            r=s.get({'countsets':[countsets]})
            self.assertEqual(r['queue_counts'],[None,1,None])
            tree.assert_not_called()
            self.assertEqual(s.get({'category':[ROOT],'depth':['1'],'countsets':[countsets]})['queue_counts'],[2,1,0])
            tree.assert_called_once_with(ROOT,1)

if __name__=='__main__':unittest.main()
