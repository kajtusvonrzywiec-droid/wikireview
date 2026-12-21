# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only, bounded presentation tree for Wikipedia revision comparisons.

No raw HTML, event handlers, CSS, arbitrary attributes or remote embeds leave
this parser. The client creates only allowlisted DOM nodes, never innerHTML.
"""
from difflib import SequenceMatcher
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
import json
import re

TAGS = set('p div section h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table tbody thead tfoot tr td th caption blockquote pre br hr figure figcaption b strong i em s strike u sup sub small span code cite abbr a img'.split())
VOID = set('br hr img area base col embed input link meta param source track wbr'.split())
SKIP = set('script style iframe object embed svg math noscript template form button input select textarea audio video'.split())
CLASSES = {'infobox': 'infobox', 'wikitable': 'wikitable', 'thumb': 'thumb',
           'thumbinner': 'thumb', 'thumbcaption': 'caption', 'gallery': 'gallery',
           'gallerybox': 'thumb', 'gallerytext': 'caption', 'reference': 'reference',
           'references': 'references', 'reflist': 'references', 'ambox': 'notice',
           'hatnote': 'notice', 'navbox': 'navbox', 'vertical-navbox': 'navbox',
           'mw-parser-output': 'root', 'mw-heading': 'heading',
           'mw-file-element': 'image', 'mw-default-size': 'image'}
MAX_NODES = 30000
MAX_DEPTH = 64
MAX_HTML = 8_000_000

def photo_url(value):
    """Only direct HTTPS images hosted by Wikimedia's media CDN."""
    if not isinstance(value, str) or len(value) > 2000: return ''
    if value.startswith('//'): value = 'https:' + value
    try:
        u = urlsplit(value)
        if (u.scheme == 'https' and u.netloc == 'upload.wikimedia.org' and
            u.path.startswith('/wikipedia/') and not u.fragment and not u.query and
            not any(c in value for c in ('\\', '\r', '\n', '\t'))):
            return value
    except ValueError: pass
    return ''

def article_url(value):
    """Allow only normal links to plwiki article paths, never edit/action URLs."""
    if not isinstance(value,str) or not value or len(value)>2000 or any(ord(c)<32 or c=='\\' for c in value):return ''
    if value.startswith('./'):value='/wiki/'+value[2:]
    if value.startswith('//'):value='https:'+value
    if value.startswith('/wiki/'):value=urljoin('https://pl.wikipedia.org',value)
    try:
        u=urlsplit(value)
        if u.scheme=='https' and u.netloc=='pl.wikipedia.org' and u.path.startswith('/wiki/') and len(u.path)>6 and not u.query:
            # Disallow special pages (including Logout), other action namespaces, and paths that normalize outside /wiki/.
            from urllib.parse import unquote
            title=unquote(u.path[6:]).replace('_',' ').strip()
            if not title or any(x in ('.','..') for x in title.split('/')) or title.casefold().lstrip(':').startswith(('specjalna:','special:','mediawiki:')):return ''
            return value
    except ValueError:pass
    return ''

def attrs_for(tag, attrs):
    a = dict(attrs)
    out = {}
    kinds = sorted({CLASSES[c] for c in (a.get('class') or '').split() if c in CLASSES})
    if kinds: out['kinds'] = kinds
    for name in ('colspan','rowspan') if tag in ('td','th') else ('start',) if tag == 'ol' else ():
        value = a.get(name) or ''
        if value.isascii() and value.isdigit() and len(value)<=4 and 0<int(value)<=1000: out[name] = int(value)
    if tag == 'img':
        out['src'] = photo_url(a.get('src'))
        out['alt'] = (a.get('alt') or '')[:1000]
        for name in ('width','height'):
            value=a.get(name) or ''
            if value.isascii() and value.isdigit() and len(value)<=4 and 0<int(value)<=4000: out[name]=int(value)
    if tag == 'a':
        # Retain the original target for detecting link changes. Only allow safe article links.
        out['target'] = (a.get('href') or '')[:2000]
        if href:=article_url(a.get('href')):out['href']=href
    if tag == 'abbr': out['title'] = (a.get('title') or '')[:1000]
    return out

class RichParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = []
        self.stack = []
        self.count = 0

    def add(self,node):
        self.count+=1
        if self.count > MAX_NODES: raise ValueError('Porównanie wizualne przekracza limit struktury. Użyj wikikodu lub Wikipedii.')
        dest = self.root if not self.stack else self.stack[-1][1]
        if dest is not None: dest.append(node)

    def handle_starttag(self,tag,attrs):
        parent_skipped = bool(self.stack and self.stack[-1][1] is None)
        if len(self.stack) >= MAX_DEPTH: raise ValueError('Porównanie wizualne przekracza limit zagnieżdżenia. Użyj wikikodu lub Wikipedii.')
        if parent_skipped or tag in SKIP:
            if tag not in VOID: self.stack.append((tag,None))
            return
        if tag in TAGS:
            a = attrs_for(tag,attrs)
            # Flatten parser output wrappers; preserve semantic blocks.
            if tag in ('div','section') and ('root' in a.get('kinds',[]) or not a):
                dest = self.root if not self.stack else self.stack[-1][1]
                self.stack.append((tag,dest))
                return
            node={'tag':tag,'attrs':a,'children':[]}
            self.add(node)
            if tag not in VOID: self.stack.append((tag,node['children']))
        elif tag not in VOID:
            dest=self.root if not self.stack else self.stack[-1][1]
            self.stack.append((tag,dest))

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID: self.handle_endtag(tag)

    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                return

    def handle_data(self,data):
        if not data or (self.stack and self.stack[-1][1] is None): return
        dest=self.root if not self.stack else self.stack[-1][1]
        # Ignore structural indentation, but preserve all inline spacing.
        if not data.strip() and (dest is self.root or not self.stack or self.stack[-1][0] in ('table','thead','tbody','tfoot','tr','ol','ul','dl')): return
        if dest and isinstance(dest[-1],str): dest[-1]+=data
        else: self.add(data)

def parse_rich(html):
    if len(html)>MAX_HTML: raise ValueError('Zbyt duża wersja wizualna. Użyj wikikodu lub Wikipedii.')
    p=RichParser();p.feed(html);p.close()
    # Group inline runs into paragraphs for valid root layout.
    blocks=[];inline=[]
    block_tags=set('p div section h1 h2 h3 h4 h5 h6 ul ol dl table blockquote pre hr figure'.split())
    for node in p.root:
        if isinstance(node,dict) and node['tag'] in block_tags:
            if inline: blocks.append({'tag':'p','attrs':{},'children':inline});inline=[]
            blocks.append(node)
        else: inline.append(node)
    if inline: blocks.append({'tag':'p','attrs':{},'children':inline})
    return blocks

def signature(node):
    return json.dumps(node,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def tagged(node):
    if isinstance(node,str): return {'text':node,'changed':True}
    return {**node,'changed':True}

def annotated(a,b):
    if a==b:return a,b
    if isinstance(a,str) and isinstance(b,str):
        # Highlight only changed words (bounded by the existing diff function).
        from live_views import parts
        x,y=parts(a,b)
        return {'parts':x},{'parts':y}
    if not isinstance(a,dict) or not isinstance(b,dict) or a['tag']!=b['tag']:
        return tagged(a),tagged(b)
    if a['attrs']!=b['attrs']:
        return tagged(a),tagged(b)
    pairs=align(a['children'],b['children'])
    return ({**a,'children':[r['old'] for r in pairs if r['old'] is not None]},
            {**b,'children':[r['new'] for r in pairs if r['new'] is not None]})

def align(old,new):
    a,b=list(map(signature,old)),list(map(signature,new))
    opcodes=SequenceMatcher(None,a,b,autojunk=True).get_opcodes() if len(a)*len(b)<=2_000_000 else [('replace',0,len(a),0,len(b))]
    result=[]
    for op,i,j,k,l in opcodes:
        for n in range(max(j-i,l-k)):
            x=old[i+n] if i+n<j else None;y=new[k+n] if k+n<l else None
            changed=x!=y
            if changed:
                if x is None:y=tagged(y)
                elif y is None:x=tagged(x)
                else:x,y=annotated(x,y)
            result.append({'old':x,'new':y,'changed':changed})
    return result

def rich_compare(old_html,new_html):
    return align(parse_rich(old_html),parse_rich(new_html))
