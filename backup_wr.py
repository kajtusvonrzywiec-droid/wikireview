# SPDX-License-Identifier: AGPL-3.0-or-later
"""Encrypted, versioned database snapshots. No external transfer or secret defaults.

The scheduled process needs only the public key. Restore is deliberately into a
new SQLite test database, not the live ToolsDB. See BACKUP.md.
"""
import argparse, base64, gzip, hashlib, json, os, re, secrets, sqlite3, sys, tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    AESGCM=None # status remains available for local demos without optional dependencies

# Order is FK-safe. Only durable collaboration data, no queue snapshot or caches.
TABLES=('reports','confirmations','events','follows','skips','personal_queues',
        'daily_stats','stats_meta','help_users','help_requests',
        'wr_later','wr_expertise','wr_expertise_categories','wr_report_owner','triage_events','wr_triage_owner',
        'wr_privacy_redacted','wr_account_aliases')
DEMO_TABLES=('demo_decisions',)
MAX_RAW=64*1024*1024 # conservative fail-closed pilot limit; measure before changing
MAX_FILE=MAX_RAW+1024*1024
MAGIC=b'WRBACKUP1\n'
PATTERN=re.compile(r'^wr-backup-\d{8}T\d{12}Z-[0-9a-f]{12}\.wrb$')
def stamp():return datetime.now(timezone.utc)
def oaep():return padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()),algorithm=hashes.SHA256(),label=None)
def private_dir(path):
    path=Path(path).expanduser().resolve()
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name=='posix' and path.stat().st_mode & 0o077:raise ValueError('Katalog kopii musi mieć uprawnienia 0700.')
    return path
def exclusive_file(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
def keygen(private,public,password):
    if AESGCM is None:raise ValueError('Zainstaluj cryptography.')
    a,b=Path(private),Path(public)
    if a.exists() or b.exists() or a.resolve()==b.resolve():raise ValueError('Wybierz nowe, różne pliki kluczy.')
    if len(password)<12:raise ValueError('Hasło do prywatnego klucza musi mieć min. 12 znaków.')
    key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    exclusive_file(a,key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(password)))
    exclusive_file(b,key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
def _counted(obj):
    raw=json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>MAX_RAW:raise ValueError('Kopia przekracza pilotażowy limit; skontaktuj się z opiekunem.')
    return raw
def snapshot(store,include_demo=False):
    data={};size=0
    with store.db() as c:
        if store.maria:
            # One consistent snapshot; no table locks. Replica optional.
            c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            c.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
        else:c.execute('BEGIN')
        for table in TABLES+DEMO_TABLES:
            if table in DEMO_TABLES and not include_demo:continue
            # Chunk rows to bound temporary memory. OFFSET under a consistent snapshot.
            # Tables are small during pilot; order by all PK columns using schema.
            cols=primary(c,table,store.maria)
            if not cols:raise ValueError('Brak klucza tabeli: '+table)
            rows=[];offset=0
            while True:
                batch=[dict(r) for r in c.execute('SELECT * FROM '+table+' ORDER BY '+','.join(cols)+' LIMIT ? OFFSET ?',(250,offset))]
                for row in batch:
                    size+=len(_counted(row))+1
                    if size>MAX_RAW:raise ValueError('Kopia przekracza pilotażowy limit.')
                    rows.append(row)
                if len(batch)<250:break
                offset+=len(batch)
            if not include_demo and table in ('triage_events','wr_triage_owner'):rows=[r for r in rows if not r['demo']]
            data[table]=rows
    return {'version':1,'created':stamp().isoformat(),'demo':bool(include_demo),'tables':data}
def primary(c,table,maria):
    if maria:
        return [r['Column_name'] for r in sorted(c.execute("SHOW INDEX FROM "+table+" WHERE Key_name='PRIMARY'"),key=lambda x:x['Seq_in_index'])]
    return [r['name'] for r in sorted((r for r in c.execute('PRAGMA table_info('+table+')') if r['pk']),key=lambda r:r['pk'])]
def encrypt(obj,public_path):
    if AESGCM is None:raise ValueError('Zainstaluj cryptography.')
    key=serialization.load_pem_public_key(Path(public_path).read_bytes())
    if not isinstance(key,rsa.RSAPublicKey) or key.key_size<3072:raise ValueError('Wymagany klucz RSA min. 3072 bitów.')
    raw=_counted(obj);secret=AESGCM.generate_key(bit_length=256);nonce=secrets.token_bytes(12)
    header=json.dumps({'key':base64.b64encode(key.encrypt(secret,oaep())).decode(),'nonce':base64.b64encode(nonce).decode()},separators=(',',':')).encode()
    return MAGIC+header+b'\n'+AESGCM(secret).encrypt(nonce,gzip.compress(raw,mtime=0),MAGIC+header)
def decrypt(path,private_path,password):
    if AESGCM is None:raise ValueError('Zainstaluj cryptography.')
    p=Path(path)
    if p.stat().st_size>MAX_FILE:raise ValueError('Za duży plik kopii.')
    b=p.read_bytes()
    if not b.startswith(MAGIC):raise ValueError('Nieznany format kopii.')
    header,ct=b[len(MAGIC):].split(b'\n',1)
    if len(header)>8192:raise ValueError('Nieprawidłowy nagłówek.')
    h=json.loads(header);key=serialization.load_pem_private_key(Path(private_path).read_bytes(),password=password)
    secret=key.decrypt(base64.b64decode(h['key'],validate=True),oaep())
    packed=AESGCM(secret).decrypt(base64.b64decode(h['nonce'],validate=True),ct,MAGIC+header)
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as gz:raw=gz.read(MAX_RAW+1)
    if len(raw)>MAX_RAW:raise ValueError('Za duża zawartość kopii.')
    obj=json.loads(raw);validate(obj);return obj
def validate(obj):
    if not isinstance(obj,dict) or obj.get('version')!=1 or type(obj.get('demo')) is not bool:raise ValueError('Nieznana wersja kopii.')
    if isinstance(obj.get('tables'),dict) and 'wr_expertise_categories' not in obj['tables']:obj['tables']['wr_expertise_categories']=[]
    if set(obj.get('tables',{}))!=set(TABLES+(DEMO_TABLES if obj['demo'] else ())):raise ValueError('Niekompletna kopia.')
    for table,rows in obj['tables'].items():
        if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):raise ValueError('Nieprawidłowe rekordy.')
def rotate(directory,now=None):
    now=now or stamp();files=sorted((p for p in directory.iterdir() if PATTERN.fullmatch(p.name) and p.is_file() and not p.is_symlink()),key=lambda p:p.name)
    # Retain at least one successful copy; never delete unrelated files.
    for p in files[:-1]:
        t=datetime.strptime(p.name.split('-')[2],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
        if t<now-timedelta(days=30):p.unlink(missing_ok=True)
def create(store,directory,public,include_demo=False):
    directory=private_dir(directory);obj=snapshot(store,include_demo);validate(obj);blob=encrypt(obj,public)
    name='wr-backup-'+stamp().strftime('%Y%m%dT%H%M%S%fZ')+'-'+secrets.token_hex(6)+'.wrb'
    tmp=directory/('.'+name+'.partial');dest=directory/name
    try:
        exclusive_file(tmp,blob)
        if hashlib.sha256(tmp.read_bytes()).digest()!=hashlib.sha256(blob).digest():raise ValueError('Błąd odczytu kopii.')
        os.replace(tmp,dest)
        rotate(directory)
    finally:
        if tmp.exists():tmp.unlink()
    return dest
def restore_test(obj,target):
    # Never overwrite anything, even an empty pre-existing database.
    from server_store import CentralStore
    validate(obj);p=Path(target)
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    try:
        store=CentralStore(p)
        with store.db() as c:
            c.execute('BEGIN IMMEDIATE')
            for table,rows in obj['tables'].items():
                cols={r['name'] for r in c.execute('PRAGMA table_info('+table+')')}
                c.execute('DELETE FROM '+table) # newly initialized tables only
                for row in rows:
                    if not set(row)<=cols or not row:raise ValueError('Niezgodny schemat.')
                    names=list(row);c.execute('INSERT INTO '+table+'('+','.join(names)+') VALUES('+','.join('?' for _ in names)+')',tuple(row[k] for k in names))
            if c.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Niespójne zależności kopii.')
            if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Błąd integralności SQLite.')
        return {k:len(v) for k,v in obj['tables'].items()}
    except BaseException:
        p.unlink(missing_ok=True);raise
def status(directory):
    if not directory:return {'configured':False}
    p=Path(directory)
    if not p.is_dir():return {'configured':True,'count':0,'status':'missing'}
    files=sorted(x for x in p.iterdir() if PATTERN.fullmatch(x.name) and x.is_file() and not x.is_symlink())
    if not files:return {'configured':True,'count':0}
    last=files[-1];when=datetime.strptime(last.name.split('-')[2],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
    out={'configured':True,'count':len(files),'last':when.isoformat(),'size':last.stat().st_size,'stale':stamp()-when>timedelta(hours=36)}
    # Optional operator-provided receipt, never inferred from file existence.
    receipt=p/'backup-test.json'
    if receipt.is_file() and not receipt.is_symlink() and receipt.stat().st_size<=4096:
        try:
            v=json.loads(receipt.read_text());t=datetime.fromisoformat(v['checked_at'])
            if v.get('kind')=='sqlite-test' and t.tzinfo and t<=stamp() and re.fullmatch('[0-9a-f]{64}',v['backup_sha256']):out['last_test']=t.isoformat()
        except (ValueError,TypeError,KeyError,OSError):pass
    return out
def main():
    from getpass import getpass
    from server_store import CentralStore
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='op',required=True)
    k=sub.add_parser('keygen');k.add_argument('--private',required=True);k.add_argument('--public',required=True)
    b=sub.add_parser('create');b.add_argument('--sqlite');b.add_argument('--directory',default=os.getenv('WR_BACKUP_DIR'));b.add_argument('--public',default=os.getenv('WR_BACKUP_PUBLIC_KEY'));b.add_argument('--include-demo',action='store_true');b.add_argument('--replica',action='store_true')
    r=sub.add_parser('restore-test');r.add_argument('backup');r.add_argument('--private',required=True);r.add_argument('--target',required=True);r.add_argument('--receipt',help='Nowy prywatny plik potwierdzający test odtworzenia SQLite')
    s=sub.add_parser('status');s.add_argument('--directory',default=os.getenv('WR_BACKUP_DIR'))
    a=parser.parse_args()
    try:
        if a.op=='keygen':
            pw=getpass('Hasło klucza prywatnego: ').encode()
            if pw!=getpass('Powtórz hasło: ').encode():raise ValueError('Hasła różnią się.')
            keygen(a.private,a.public,pw);print('Utworzono klucze.')
        elif a.op=='create':
            if not a.directory or not a.public:raise ValueError('Skonfiguruj katalog i klucz publiczny.')
            if a.sqlite and not Path(a.sqlite).is_file():raise ValueError('Brak bazy źródłowej.')
            if a.include_demo and not a.sqlite:raise ValueError('Demo nie może być eksportowane z ToolsDB.')
            store=CentralStore(Path(a.sqlite)) if a.sqlite else CentralStore()
            if a.replica and store.maria:store.read_replica=True
            p=create(store,a.directory,a.public,a.include_demo);print('Zapisano szyfrowaną kopię. Bajty:',p.stat().st_size)
        elif a.op=='restore-test':
            obj=decrypt(a.backup,a.private,getpass('Hasło klucza prywatnego: ').encode());counts=restore_test(obj,a.target)
            if a.receipt:
                receipt={'checked_at':stamp().isoformat(),'backup_sha256':hashlib.sha256(Path(a.backup).read_bytes()).hexdigest(),'kind':'sqlite-test'}
                exclusive_file(Path(a.receipt),json.dumps(receipt,separators=(',',':')).encode())
            print('Odtworzono do NOWEJ lokalnej bazy testowej; rekordy:',sum(counts.values()))
        else:print(json.dumps(status(a.directory),ensure_ascii=False))
    except Exception:
        print('Operacja nieudana. Sprawdź konfigurację, klucz, uprawnienia i limit rozmiaru. Nie wypisujemy zawartości ani sekretów.',file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
