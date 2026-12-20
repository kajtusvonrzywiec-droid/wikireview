# SPDX-License-Identifier: AGPL-3.0-or-later
"""Measure rule analysis only, no API or browser; python tools/benchmark_structure.py."""
from pathlib import Path
import sys,time,statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import structure_wr as s
def measure(a,b):
    times=[]
    for _ in range(7):
        t=time.perf_counter();r=s.analyze(a,b);times.append((time.perf_counter()-t)*1000)
    return (len(a)+len(b),round(statistics.median(times),2),r['status'])
line='Przykładowe zdanie w artykule z [[linkiem]] i przypisem <ref>Przykład</ref>.\n'
for n in (100,500,1300):
    a=line*n;b=a.replace('Przykład','Źródło',1)+'\n[[Kategoria:Test]]'
    print('typowy syntetyczny:',*measure(a,b))
for name,b in [('niezamknięte przypisy','<ref>'*40000),('długie białe znaki',' '*200000),('ponad limit','x'*(s.MAX_CHARS+1))]:
    print(name+':',*measure('',b))
