# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private bookmarks and self-declared expertise; opt-in ephemeral presence.
No wiki writes, no persistent presence or activity log.
"""
import json,re,time,threading
from datetime import datetime,timezone

TOPICS={
 'history':('Historia',('histori','wojn','starożyt','średniowiecz','archeolog')),
 'transport':('Transport',('transport','kolej','tramwaj','autobus','lotnictw','drog','żeglug')),
 'geography':('Geografia',('geogra','miast','miejscowo','rzek','gór','jezior','państw','region')),
 'medicine':('Medycyna i zdrowie',('medyc','zdrow','chorob','lekar','weterynar','farmac')),
 'biology':('Biologia i przyroda',('biolog','zwierzę','roślin','gatunk','ekolog','przyrod')),
 'technology':('Technika i informatyka',('technik','informat','komputer','oprogramow','inżynier','elektron')),
 'energy':('Energetyka',('energet','elektrown','paliw','jądrow')),
 'science':('Nauki ścisłe',('matemat','fizyk','chem','astronom')),
 'sport':('Sport',('sport','piłk','olimp','zawodnik','wędkar')),
 'culture':('Kultura i sztuka',('kultur','sztuk','malar','teatr','muze','architektur')),
 'music':('Muzyka',('muzyk','piosenk','album','kompozyt')),
 'film':('Film i telewizja',('film','telewiz','aktor','serial')),
 'literature':('Literatura',('literatur','pisarz','poezj','książ','powieś')),
 'politics':('Polityka i prawo',('polity','praw','parlament','wybor','sąd')),
 'economy':('Gospodarka',('gospodar','ekonom','przedsiębior','finans','bank')),
 'religion':('Religia i filozofia',('religi','filozof','kościo','wyznan')),
 'education':('Edukacja',('edukac','szkol','uczeln','naukow')),
 'biographies':('Biografie',('biograf','urodzeni','zmarli')),
}
MAX_LATER=500
PAGE_SIZE=40
TTL=90
def stamp():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def init(c,maria=False):
    for sql in (
      "CREATE TABLE IF NOT EXISTS wr_later(uid VARCHAR(80) NOT NULL,pageid BIGINT NOT NULL,rev BIGINT NOT NULL,stable BIGINT NOT NULL,kind VARCHAR(16) NOT NULL,created VARCHAR(32) NOT NULL,PRIMARY KEY(uid,pageid))",
      "CREATE TABLE IF NOT EXISTS wr_expertise(uid VARCHAR(80) PRIMARY KEY,topics TEXT NOT NULL)",
      "CREATE TABLE IF NOT EXISTS wr_expertise_categories(uid VARCHAR(80) NOT NULL,category VARCHAR(270) NOT NULL,PRIMARY KEY(uid,category))",
      "CREATE TABLE IF NOT EXISTS wr_report_owner(report_id BIGINT PRIMARY KEY,uid VARCHAR(80) NOT NULL)",
      "CREATE TABLE IF NOT EXISTS wr_triage_owner(pageid BIGINT NOT NULL,rev BIGINT NOT NULL,action VARCHAR(16) NOT NULL,demo INTEGER NOT NULL,uid VARCHAR(80) NOT NULL,PRIMARY KEY(pageid,rev,action,demo))",
    ):c.execute(sql+(' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin' if maria else ''))
    for sql in (
      'CREATE INDEX IF NOT EXISTS wr_later_created ON wr_later(uid,created)',
      'CREATE INDEX IF NOT EXISTS wr_expertise_category ON wr_expertise_categories(category,uid)',
      'CREATE INDEX IF NOT EXISTS wr_own_report ON wr_report_owner(uid,report_id)',
      'CREATE INDEX IF NOT EXISTS wr_own_triage ON wr_triage_owner(uid,demo)',
      'CREATE INDEX IF NOT EXISTS wr_reports_actor ON reports(actor,id)',
    ):c.execute(sql)

def later(store,uid):
    if not uid:return []
    with store.db() as c:return [dict(r) for r in c.execute('SELECT pageid,rev,stable,kind,created FROM wr_later WHERE uid=? ORDER BY created DESC,pageid',(uid,))]

def edit_later(store,uid,data,page=None):
    if not uid:raise ValueError('Nieznane konto.')
    pid=data.get('pageid');enabled=data.get('enabled')
    if type(pid) is not int or pid<=0 or type(enabled) is not bool:raise ValueError('Nieprawidłowa zakładka.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT uid FROM help_users WHERE uid=?'+(' FOR UPDATE' if getattr(store,'maria',False) else ''),(uid,)).fetchone():raise ValueError('Nieznane konto.')
        if enabled:
            if not page or page['pageid']!=pid:raise ValueError('Odśwież kolejkę przed zapisaniem.')
            exists=c.execute('SELECT pageid FROM wr_later WHERE uid=? AND pageid=?',(uid,pid)).fetchone()
            if not exists:
                n=c.execute('SELECT COUNT(*) AS n FROM wr_later WHERE uid=?',(uid,)).fetchone()['n']
                if n>=MAX_LATER:raise ValueError('Maksymalnie 500 zapisanych stron; usuń niepotrzebne.')
            c.execute('DELETE FROM wr_later WHERE uid=? AND pageid=?',(uid,pid))
            c.execute('INSERT INTO wr_later(uid,pageid,rev,stable,kind,created) VALUES(?,?,?,?,?,?)',(uid,pid,page['rev'],page['stable'],page.get('kind','changes'),stamp()))
        else:c.execute('DELETE FROM wr_later WHERE uid=? AND pageid=?',(uid,pid))
        count=c.execute('SELECT COUNT(*) AS n FROM wr_later WHERE uid=?',(uid,)).fetchone()['n']
    return {'ok':True,'saved':enabled,'count':count}

def expertise(store,uid):
    with store.db() as c:r=c.execute('SELECT topics FROM wr_expertise WHERE uid=?',(uid,)).fetchone()
    return json.loads(r['topics']) if r else []

def set_expertise(store,uid,topics):
    if not isinstance(topics,list) or any(not isinstance(x,str) or x not in TOPICS for x in topics) or len(set(topics))!=len(topics):raise ValueError('Nieprawidłowe obszary zainteresowań.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT uid FROM help_users WHERE uid=?'+(' FOR UPDATE' if getattr(store,'maria',False) else ''),(uid,)).fetchone():raise ValueError('Nieznane konto.')
        c.execute('DELETE FROM wr_expertise WHERE uid=?',(uid,))
        if topics:c.execute('INSERT INTO wr_expertise(uid,topics) VALUES(?,?)',(uid,json.dumps(topics)))
    return {'topics':topics}

def expertise_categories(store,uid):
    with store.db() as c:return [r['category'] for r in c.execute('SELECT category FROM wr_expertise_categories WHERE uid=? ORDER BY category',(uid,))]

def valid_category(title):
    return isinstance(title,str) and title.startswith('Kategoria:') and 10<=len(title)<=270 and len(title.removeprefix('Kategoria:').encode('utf-8'))<=255 and not any(ord(ch)<32 or ch in '[]{}|<>#' for ch in title)

def edit_expertise_category(store,uid,title,enabled):
    if not valid_category(title) or type(enabled) is not bool:raise ValueError('Nieprawidłowa kategoria.')
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT uid FROM help_users WHERE uid=?'+(' FOR UPDATE' if getattr(store,'maria',False) else ''),(uid,)).fetchone():raise ValueError('Nieznane konto.')
        if enabled:c.execute('INSERT OR IGNORE INTO wr_expertise_categories(uid,category) VALUES(?,?)',(uid,title))
        else:c.execute('DELETE FROM wr_expertise_categories WHERE uid=? AND category=?',(uid,title))
    return {'ok':True,'category':title,'enabled':enabled}

def category_catalog(fetch,prefix='',parent='',cursor='',search=False):
    if not isinstance(prefix,str) or len(prefix)>255 or not isinstance(cursor,str) or len(cursor)>1024 or (parent and not valid_category(parent)):raise ValueError('Nieprawidłowe wyszukiwanie kategorii.')
    key='cmcontinue' if parent else 'sroffset' if search and prefix else 'accontinue'
    args={'list':'categorymembers','cmtitle':parent,'cmtype':'subcat','cmlimit':50} if parent else {'list':'allcategories','acprefix':prefix.replace(' ','_'),'aclimit':50}
    if key=='sroffset':
        # The namespace restriction is a separate API parameter, not user-provided syntax.
        # Quote the search phrase to avoid accidental advanced search operators.
        clean=prefix.replace('"',' ').replace('\\',' ').strip()
        args={'list':'search','srnamespace':14,'srsearch':'intitle:"'+clean+'"','srlimit':50,'srprop':''}
    if cursor:args.update({'continue':'-||',key:int(cursor) if key=='sroffset' else cursor})
    d=fetch(args);rows=d.get('query',{}).get(args['list'])
    if not isinstance(rows,list):raise ValueError('Nie można pobrać kategorii.')
    if parent or key=='sroffset':titles=[r.get('title','') for r in rows]
    else:titles=['Kategoria:'+str(r.get('category',r.get('*',''))).replace('_',' ') for r in rows]
    return {'categories':list(dict.fromkeys(t for t in titles if valid_category(t))),'next':d.get('continue',{}).get(key,'')}

class CategoryAncestors:
    """Lazy reverse traversal: follow actual visible category parents, never expand
    the whole descendant tree of a broad root. Cycles are handled per traversal.
    A bounded request may be partial; cached parents let subsequent requests go further.
    """
    def __init__(self):
        from collections import OrderedDict
        self.parents=OrderedDict();self.lock=threading.Lock()
    def resolve(self,fetch,categories,wanted,max_requests=8):
        seen=set(categories);frontier=set(categories);wanted=set(wanted);requests=0
        while frontier and not wanted<=seen:
            missing=[];next_frontier=set()
            with self.lock:
                for title in sorted(frontier):
                    item=self.parents.get(title)
                    if item and time.monotonic()-item[0]<3600:
                        self.parents.move_to_end(title);next_frontier.update(item[1])
                    else:missing.append(title)
            for i in range(0,len(missing),40):
                batch=missing[i:i+40];found={title:set() for title in batch};cursor={}
                while True:
                    if requests>=max_requests:return seen|next_frontier|set().union(*found.values()),False
                    requests+=1
                    try:
                        d=fetch({'prop':'categories','titles':'|'.join(batch),'clshow':'!hidden','cllimit':500,**cursor})
                        if 'warnings' in d or 'error' in d:raise ValueError('Niepełne drzewo')
                        for page in d['query']['pages']:
                            title=page.get('title')
                            if title in found:found[title].update(c['title'] for c in page.get('categories',[]) if valid_category(c.get('title')))
                        new=d.get('continue',{})
                        if not new:break
                        if new==cursor:raise ValueError('Niepełne drzewo')
                        cursor=new
                    except Exception:return seen|next_frontier|set().union(*found.values()),False
                with self.lock:
                    for title,parents in found.items():
                        self.parents[title]=(time.monotonic(),parents);self.parents.move_to_end(title);next_frontier.update(parents)
                    while len(self.parents)>10000:self.parents.popitem(last=False)
            frontier=next_frontier-seen;seen.update(frontier)
        return seen,True

def matched_topics(categories):
    # Prefix of a category word, no guesses about individual users or external requests.
    words=re.findall(r'[^\W\d_]+',' '.join(categories).casefold())
    return {key for key,(_,prefixes) in TOPICS.items() if any(w.startswith(p) for w in words for p in prefixes)}

def suggested_users(store,uid,query='',allowed=None,categories=(),resolve=None):
    if not isinstance(query,str) or len(query)>80:raise ValueError('Nieprawidłowa nazwa użytkownika.')
    term=query.strip().lower().replace('!','!!').replace('%','!%').replace('_','!_')
    sql="SELECT u.uid,u.name,e.topics FROM help_users u LEFT JOIN wr_expertise e ON e.uid=u.uid WHERE u.editor=1 AND u.enabled=1 AND u.uid!=? AND LOWER(u.name) LIKE ? ESCAPE '!'"
    args=[uid,'%'+term+'%']
    if allowed is not None:
        if not allowed:return []
        sql+=' AND u.name IN ('+','.join('?' for _ in allowed)+')';args.extend(sorted(allowed))
    wanted=matched_topics(categories)
    with store.db() as c:
        rows=[dict(r) for r in c.execute(sql+' ORDER BY u.name,u.uid',tuple(args))]
        # Load specializations of eligible candidates, then release the DB before API calls.
        matches={};specified=[]
        from performance_wr import chunks
        for batch in chunks({str(row['uid']) for row in rows},100):
            specified.extend(dict(row) for row in c.execute('SELECT uid,category FROM wr_expertise_categories WHERE uid IN ('+','.join('?' for _ in batch)+')',batch))
    ancestors,complete=set(categories),True
    if resolve and ancestors and specified:
        ancestors,complete=resolve(ancestors,{r['category'] for r in specified})
    for row in specified:
        if row['category'] in ancestors:matches.setdefault(str(row['uid']),[]).append(row['category'].removeprefix('Kategoria:'))
    for r in rows:
        keys=json.loads(r.pop('topics') or '[]');r['topics']=[TOPICS[k][0] for k in keys if k in TOPICS];r['matches']=[TOPICS[k][0] for k in keys if k in wanted]+sorted(matches.get(str(r['uid']),[]));r['category_partial']=not complete
    rows.sort(key=lambda r:-len(r['matches']))
    return rows[:15]

def own_reports(store,uid,name,tab='reports',status='all',page=1,demo=False):
    if not uid:raise ValueError('Nieznane konto.')
    if tab not in ('reports','sent','triage') or status not in ('all','open','resolved','withdrawn','obsolete') or not 1<=page<=100000:raise ValueError('Niepoprawny filtr.')
    offset=(page-1)*PAGE_SIZE
    with store.db() as c:
        if tab=='reports':
            # New records have stable OAuth identity; older records have only the then-used account name.
            base=' FROM reports r LEFT JOIN wr_report_owner o ON o.report_id=r.id WHERE (o.uid=? OR (o.uid IS NULL AND r.actor=?))'
            args=[uid,name]
            if status!='all':base+=' AND r.status=?';args.append(status)
            n=c.execute('SELECT COUNT(*) AS n'+base,args).fetchone()['n']
            rows=[dict(r) for r in c.execute('SELECT r.id,r.pageid,r.rev,r.stable,r.reason,r.status,r.created,(SELECT COUNT(*) FROM confirmations f WHERE f.report_id=r.id) AS confirmations,(SELECT COUNT(*) FROM events e WHERE e.report_id=r.id AND e.action=\'note\') AS comments,(SELECT e.action FROM events e WHERE e.report_id=r.id ORDER BY e.id DESC LIMIT 1) AS last_action,(SELECT e.actor FROM events e WHERE e.report_id=r.id ORDER BY e.id DESC LIMIT 1) AS last_actor'+base+' ORDER BY r.id DESC LIMIT ? OFFSET ?',(*args,PAGE_SIZE,offset))]
        elif tab=='sent':
            base=" FROM help_requests h JOIN reports r ON r.id=h.report_id JOIN help_users u ON u.uid=h.recipient WHERE h.sender=? AND h.state='open' AND r.status='open'"
            n=c.execute('SELECT COUNT(*) AS n'+base,(uid,)).fetchone()['n']
            rows=[dict(r) for r in c.execute('SELECT r.id,r.pageid,r.rev,r.stable,r.reason,h.created,u.name AS recipient,u.uid AS recipient_id'+base+' ORDER BY h.created DESC,r.id,u.uid LIMIT ? OFFSET ?',(uid,PAGE_SIZE,offset))]
        else:
            base=" FROM triage_events t JOIN wr_triage_owner o ON o.pageid=t.pageid AND o.rev=t.rev AND o.action=t.action AND o.demo=t.demo WHERE o.uid=? AND t.demo=? AND t.action IN ('ek','dnu')"
            args=(uid,int(demo))
            n=c.execute('SELECT COUNT(*) AS n'+base,args).fetchone()['n']
            rows=[dict(r) for r in c.execute('SELECT t.pageid,t.rev,0 AS stable,t.action,t.created,t.outcome,t.kind'+base+' ORDER BY t.created DESC,t.pageid LIMIT ? OFFSET ?',(*args,PAGE_SIZE,offset))]
    return {'items':rows,'total':n,'page':page,'page_size':PAGE_SIZE}

class Presence:
    """One visible, opted-in tab per UID. No reservation or exclusion."""
    def __init__(self):
        self.items={};self.lock=threading.Lock()
    def prune(self,now):
        self.items={k:v for k,v in self.items.items() if v[3]>now}
    def clear(self,uid,tab=None):
        with self.lock:
            if uid in self.items and (tab is None or self.items[uid][0]==tab):self.items.pop(uid,None)
    def retain(self,keys):
        with self.lock:
            self.prune(time.monotonic())
            self.items={k:v for k,v in self.items.items() if v[2] in keys}
    def update(self,uid,name,tab,active,visible,can_review):
        if not uid or not isinstance(tab,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',tab):raise ValueError('Nieprawidłowa karta.')
        if not isinstance(visible,list) or len(visible)>40 or any(type(x) is not int or x<=0 for x in visible):raise ValueError('Nieprawidłowy zakres.')
        now=time.monotonic()
        with self.lock:
            self.prune(now)
            if active and can_review:
                if uid in self.items or len(self.items)<2000:self.items[uid]=(tab,name,active,now+TTL)
            elif uid in self.items and (self.items[uid][0]==tab or not can_review):self.items.pop(uid,None)
            found={}
            wanted=set(visible)
            for k,(_,actor,key,_) in self.items.items():
                if key[0] in wanted and k!=uid:found.setdefault(str(key[0]),[]).append({'name':actor,'rev':key[1],'stable':key[2]})
            return {'checking':found,'shared':bool(active and uid in self.items and self.items[uid][0]==tab)}
