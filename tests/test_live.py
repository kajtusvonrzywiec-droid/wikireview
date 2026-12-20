# SPDX-License-Identifier: AGPL-3.0-or-later
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import pending, Service, Store, api
from live_views import compare, rendered, rows

def page(i):
    return {'pageid':i,'title':f'Artykuł {i}','lastrevid':i+1000,'length':42,'flagged':{'stable_revid':i+2000,'pending_since':'2026-01-01T00:00:00Z'},'categories':[{'title':'Kategoria:A'}]}

def fixture(p):
    def fetch(q):
        if q.get('action')=='parse':
            rid=q['oldid'];return {'parse':{'pageid':p['pageid'],'revid':rid,'text':f'<p>Tekst {rid}</p><script>evil()</script><a href="javascript:evil()">link</a>'}}
        return {'query':{'pages':[{'pageid':p['pageid'],'revisions':[{'revid':i,'sha1':'public','slots':{'main':{'content':f'== Sekcja ==\nTekst {i}'}}} for i in [p['stable'],p['rev']]]}]}}
    return fetch

class Live(unittest.TestCase):
    def test_full_queue_over_500(self):
        def fetch(q):
            start=int(q.get('gorcontinue',1));result={'query':{'pages':[page(i) for i in range(start,min(621,start+50))]}}
            if start+50<621:result['continue']={'gorcontinue':str(start+50),'continue':'||'}
            return result
        r=pending(None,fetch);self.assertEqual(len(r),620);self.assertEqual(len({p['pageid'] for p in r}),620)
        self.assertEqual(len(pending(100,fetch)),100)
    def test_repeated_continuation_rejected(self):
        with self.assertRaises(RuntimeError):pending(None,lambda q:{'query':{'pages':[page(1)]},'continue':{'gorcontinue':'same'}})
    def test_views_exact_ids_and_safe_html(self):
        p={'pageid':1,'stable':2,'rev':3};c=compare(p,fixture(p))
        self.assertTrue(any(r['changed'] for r in c['rows']));self.assertTrue(any(r['changed'] for r in c['visual_rows']))
        self.assertNotIn('article_html',c);text='\n'.join(''.join(part['text'] for part in r['new']) for r in c['visual_rows']);self.assertIn('Tekst 3',text);self.assertNotIn('evil',text);self.assertNotIn('href',text)
    def test_wrong_or_hidden_revision(self):
        p={'pageid':1,'stable':2,'rev':3}
        with self.assertRaises(ValueError):compare(p,lambda q:{'query':{'pages':[{'pageid':99,'revisions':[]}]}})
        with self.assertRaises(ValueError):compare(p,lambda q: {'parse':{'pageid':1,'revid':99,'text':'wrong'}} if q.get('action')=='parse' else fixture(p)(q))
    def test_sanitizer(self):
        h,t=rendered('<p onclick="evil()">&lt;img src=x&gt;<img src=x><svg><script>bad</script></svg><a href="javascript:x">link</a></p>')
        self.assertNotIn('onclick',h);self.assertNotIn('<img',h);self.assertNotIn('bad',h);self.assertIn('&lt;img src=x&gt;',h);self.assertIn('link',t)
    def test_diff_reconstruction(self):
        a,b='one\n\nthree','one\ntwo\nthree\nfour';r=rows(a,b)
        for side,text in [('old',a),('new',b)]:self.assertEqual('\n'.join(''.join(x['text'] for x in line[side]) for line in r if line[side+'_line'] is not None),text)
    def test_refresh_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Store(Path(tmp)/'x.db'));p={'pageid':1,'stable':2,'rev':3,'title':'T','categories':[],'since':'2026-01-01T00:00:00Z','length':10}
            with patch('app.pending',side_effect=[[p],[],RuntimeError('offline')]) as f:
                self.assertEqual(service.get({})['loaded'],1);self.assertEqual(service.get({})['loaded'],1);self.assertEqual(f.call_count,1)
                q={k:[str(p[k])] for k in ('pageid','stable','rev')}
                with patch('app.api',side_effect=fixture(p)) as api_mock:
                    service.view(q);service.view(q);self.assertEqual(api_mock.call_count,4)
                self.assertEqual(service.get({'refresh':['1']})['loaded'],0)
                with self.assertRaises(ValueError):service.view(q)
                with self.assertRaises(RuntimeError):service.get({'refresh':['1']})
                self.assertEqual(service.pages,[])
    def test_write_api_blocked(self):
        with self.assertRaises(ValueError):api({'action':'edit'})
if __name__=='__main__':unittest.main()
