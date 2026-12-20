# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic CPU/allocation benchmark, no API or user data."""
import sys,time,statistics,tracemalloc
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from similarity_wr import changes,match_changes
for n in (100,500,1000):
    old='\n'.join(f'Akapit {i}. Tekst przykładowy niezmieniony w obydwu wersjach.' for i in range(n))
    new=old+'\nW 2020 roku zbudowano nową linię tramwajową na terenie miasta.'
    prev=old+'\nW 2021 roku zbudowano nową linię tramwajową na terenie miasta.'
    vals=[]
    for _ in range(10):
        t=time.perf_counter();m=match_changes(changes(old,new),changes(old,prev));vals.append((time.perf_counter()-t)*1000)
    tracemalloc.start();match_changes(changes(old,new),changes(old,prev));_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    print(n,'lines',len(old),'chars',round(statistics.median(vals),3),'ms',round(peak/1024,1),'KiB',m['score'])
