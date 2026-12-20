# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only comparisons. Never pass arbitrary Wikimedia HTML to the browser."""
from html.parser import HTMLParser
from html import escape
from difflib import SequenceMatcher
import re

BLOCKS=set('p div h1 h2 h3 h4 h5 h6 li ul ol dl dt dd table tr td th caption blockquote pre br hr figure figcaption'.split())
ALLOWED=BLOCKS|set('b strong i em s u sup sub small span code cite abbr a tbody thead tfoot'.split())
SKIP=set('script style iframe object embed svg math noscript template'.split())
class Article(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.text=[]; self.skip=[]; self.stack=[]
    def handle_starttag(self,tag,attrs):
        if self.skip:
            if tag in SKIP:self.skip.append(tag)
            return
        if tag in SKIP:self.skip.append(tag);return
        if tag in BLOCKS:self.text.append('\n')
        if tag in ALLOWED:
            # Keep presentation only. No attributes, external requests or active links.
            tag='span' if tag=='a' else tag
            self.parts.append('<'+tag+'>')
            if tag not in ('br','hr'):self.stack.append(tag)
    def handle_endtag(self,tag):
        if self.skip:
            if tag==self.skip[-1]:self.skip.pop()
            return
        if tag in BLOCKS:self.text.append('\n')
        tag='span' if tag=='a' else tag
        if tag in self.stack:
            while self.stack:
                t=self.stack.pop();self.parts.append('</'+t+'>')
                if t==tag:break
    def handle_data(self,data):
        if not self.skip:self.parts.append(escape(data));self.text.append(data)
    def result(self):
        return ''.join(self.parts+['</'+t+'>' for t in reversed(self.stack)]),'\n'.join(x for l in ''.join(self.text).splitlines() if (x:=' '.join(l.split())))

def rendered(html):
    p=Article();p.feed(html);p.close();return p.result()

def parts(a,b):
    # Bound expensive intraline diff; preserve exact text even when falling back.
    if a==b:return ([{'text':a,'changed':False}] if a else [],[{'text':b,'changed':False}] if b else [])
    aa,bb=[re.findall(r'\s+|\w+|[^\w\s]',x) for x in (a,b)]
    if len(aa)*len(bb)>200000:
        return ([{'text':a,'changed':True}] if a else [],[{'text':b,'changed':True}] if b else [])
    l=[];r=[]
    for tag,i,j,k,m in SequenceMatcher(None,aa,bb,autojunk=True).get_opcodes():
        if i<j:l.append({'text':''.join(aa[i:j]),'changed':tag!='equal'})
        if k<m:r.append({'text':''.join(bb[k:m]),'changed':tag!='equal'})
    return l,r

def rows(a,b):
    a,b=a.split('\n'),b.split('\n');out=[]
    ops=SequenceMatcher(None,a,b,autojunk=True).get_opcodes() if len(a)*len(b)<=8000000 else [('replace',0,len(a),0,len(b))]
    for tag,i,j,k,m in ops:
        for n in range(max(j-i,m-k)):
            x=a[i+n] if i+n<j else None;y=b[k+n] if k+n<m else None;l,r=parts(x or '',y or '')
            out.append({'old':l,'new':r,'old_line':i+n+1 if x is not None else None,'new_line':k+n+1 if y is not None else None,'changed':x!=y})
    return out

COMPARE_VERSION=2

def verify_public(p,fetch):
    # SHA1 is absent/hidden for inaccessible text; fail closed on missing revisions.
    ids={p['stable'],p['rev']};d=fetch({'prop':'revisions','revids':'|'.join(map(str,sorted(ids))),'rvprop':'ids|sha1'})
    visible={r['revid'] for page in d.get('query',{}).get('pages',[]) if page.get('pageid')==p['pageid'] and 'missing' not in page for r in page.get('revisions',[]) if r.get('sha1') and 'sha1hidden' not in r and 'texthidden' not in r}
    if not ids<=visible:raise ValueError('Wersja niedostępna publicznie. Otwórz porównanie w Wikipedii.')

def compare(p,fetch,mode='both'):
    ids=(p['stable'],p['rev']);out={}
    if mode in ('both','code'):
        d=fetch({'prop':'revisions','revids':'|'.join(map(str,ids)),'rvprop':'ids|content','rvslots':'main'})
        texts={}
        for page in d.get('query',{}).get('pages',[]):
            if page.get('pageid')!=p['pageid']:continue
            for r in page.get('revisions',[]):
                slot=r.get('slots',{}).get('main',{});content=slot.get('content')
                if isinstance(content,str) and not ('texthidden' in r or 'texthidden' in slot):texts[r['revid']]=content
        if any(i not in texts for i in ids):raise ValueError('Nie można odczytać obu wskazanych wersji. Otwórz porównanie w Wikipedii.')
        out['rows']=rows(texts[ids[0]],texts[ids[1]])
    if mode in ('both','visual'):
        if mode=='visual':verify_public(p,fetch)
        visual=[];html_versions=[]
        for rid in ids:
            parsed=fetch({'action':'parse','oldid':rid,'prop':'text|revid','disableeditsection':1}).get('parse',{})
            if parsed.get('pageid')!=p['pageid'] or parsed.get('revid')!=rid or not isinstance(parsed.get('text'),str):raise ValueError('API nie zwróciło oczekiwanej wersji artykułu.')
            html_versions.append(parsed['text']);_,t=rendered(parsed['text']);visual.append(t)
        out['visual_rows']=rows(*visual)
        from rich_views import rich_compare
        out['visual_blocks']=rich_compare(*html_versions)
    return out

def fetch_chain(p,fetch):
    """Only a verified contiguous path between the two queued revisions."""
    found=[];cursor={};seen=set()
    for _ in range(10):
        d=fetch({'prop':'revisions','pageids':p['pageid'],'rvstartid':p['rev'],'rvendid':p['stable'],'rvdir':'older','rvlimit':500,'rvprop':'ids|timestamp|user|comment|size|tags',**cursor})
        for page in d.get('query',{}).get('pages',[]):
            if page.get('pageid')==p['pageid']:found.extend(page.get('revisions',[]))
        cursor=d.get('continue',{})
        if not cursor:break
        marker=tuple(sorted(cursor.items()))
        if marker in seen:raise ValueError('Powtórzona kontynuacja historii.')
        seen.add(marker)
    else:raise ValueError('Historia przekracza limit 5000 wersji. Użyj historii Wikipedii.')
    return found

def revision_chain(p,fetch):
    return chain_from_rows(p,fetch_chain(p,fetch))

def chain_from_rows(p,found):
    if len(found)<2 or found[0].get('revid')!=p['rev'] or found[-1].get('revid')!=p['stable'] or len({r.get('revid') for r in found})!=len(found):raise ValueError('Niepełna historia wersji. Odśwież kolejkę lub użyj Wikipedii.')
    out=[]
    for new,old in zip(found,found[1:]):
        if new.get('parentid')!=old.get('revid'):raise ValueError('Historia nie jest ciągła. Użyj historii Wikipedii.')
        out.append({'old':old['revid'],'new':new['revid'],'timestamp':new.get('timestamp'),'author':None if 'userhidden' in new else new.get('user'),'comment':None if 'commenthidden' in new else new.get('comment'),'tags':new.get('tags',[]),'delta':new['size']-old['size'] if isinstance(new.get('size'),int) and isinstance(old.get('size'),int) else None})
    return list(reversed(out))

def refresh_chain_metadata(p,rows,fetch):
    """Fetch small current metadata batches before exposing cached author/comment names.
    Missing/hidden revisions fail closed. No article text is fetched again.
    """
    ids=[r['revid'] for r in rows];fresh={}
    for i in range(0,len(ids),50):
        batch=ids[i:i+50]
        result=fetch({'prop':'revisions','revids':'|'.join(map(str,batch)),'rvprop':'ids|user|comment|timestamp|size|tags'})
        for page in result.get('query',{}).get('pages',[]):
            if page.get('pageid')!=p['pageid'] or 'missing' in page:continue
            for r in page.get('revisions',[]):
                if r.get('revid') in batch and not any(k in r for k in ('suppressed','texthidden')):
                    clean=dict(r)
                    if 'userhidden' in clean:clean.pop('user',None)
                    if 'commenthidden' in clean:clean.pop('comment',None)
                    fresh[r['revid']]=clean
    if set(fresh)!=set(ids):raise ValueError('Historia nie jest już w całości publicznie dostępna. Otwórz ją w Wikipedii.')
    return [fresh[i] for i in ids]
