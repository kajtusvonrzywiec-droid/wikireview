# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline reproducible benchmark: python tools/benchmark.py [--legacy]."""
import argparse,json,statistics,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store
from server import SnapshotService
from server_store import CentralStore

def page(i):return {'pageid':i,'rev':i+100000,'stable':i+50000,'length':100,'since':'2026-01-01T00:00:00Z','title':f'Artykuł {i:06d}','categories':['Kategoria:A','Kategoria:B'],'quality':''}
def measure(fn):
    times=[]
    for _ in range(3):
        start=time.perf_counter();result=fn();times.append((time.perf_counter()-start)*1000)
    return round(statistics.median(times),2),result

def run(legacy=False):
    with tempfile.TemporaryDirectory() as tmp:
        db=CentralStore(Path(tmp)/'bench.sqlite3');service=SnapshotService(db)
        for n in (1000,10000,30000):
            pages=[page(i) for i in range(1,n+1)];db.publish(pages,{p['stable']:80 for p in pages})
            elapsed,payload=measure(lambda:json.dumps(service.get({} if legacy else {'page':['1']}),ensure_ascii=False).encode())
            print(f'queue {n}: {elapsed:.2f} ms; JSON {len(payload)} B')
        for i in range(1,3001):db.report(page(i),'technical','A')
        elapsed,rows=measure(db.reports)
        print(f'reports {len(rows)}: {elapsed:.2f} ms (full history)')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--legacy',action='store_true');run(parser.parse_args().legacy)
