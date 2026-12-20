# SPDX-License-Identifier: AGPL-3.0-or-later
"""Original fictional excerpts for offline UI testing; not Wikipedia content."""
from difflib import SequenceMatcher
import re

TEXTS = {
    100: (
        'Tramwaje w Katowicach\nSieć tramwajowa stanowi część transportu publicznego w konurbacji górnośląskiej.\n\nHistoria\nRozwój sieci był związany z rozbudową miast i zakładów przemysłowych.\n\nInfrastruktura\nPrzystanki znajdują się m.in. w centrum miasta i w dzielnicach mieszkaniowych.',
        'Tramwaje w Katowicach\nSieć tramwajowa stanowi część transportu publicznego w konurbacji górnośląskiej.\n\nHistoria\nRozwój sieci był związany z rozbudową miast i zakładów przemysłowych. W 2025 roku uruchomiono trzy nowe linie tramwajowe.\n\nInfrastruktura\nPrzystanki znajdują się m.in. w centrum miasta i w dzielnicach mieszkaniowych.'),
    101: (
        'Linia kolejowa nr 139\nLinia służy przewozom pasażerskim i towarowym.\n\nParametry techniczne\nDopuszczalna prędkość zależy od odcinka linii.\nInformacje o parametrach są publikowane przez zarządcę infrastruktury.',
        'Linia kolejowa nr 139\nLinia służy przewozom pasażerskim i towarowym.\n\nParametry techniczne\nDopuszczalna prędkość na całej linii wynosi 160 km/h.\nInformacje o parametrach są publikowane przez zarządcę infrastruktury.'),
    102: (
        'Powstania śląskie\nPowstania śląskie były związane ze sporem o przynależność państwową Górnego Śląska po I wojnie światowej.\n\nPrzebieg\nW latach 1919–1921 doszło do trzech powstań.\nWydarzenia te są przedmiotem badań historycznych.',
        'Powstania śląskie\nPowstania śląskie były związane ze sporem o przynależność państwową Górnego Śląska po I wojnie światowej.\n\nPrzebieg\nW latach 1919–1921 doszło do trzech powstań. Były one bezsprzecznie najważniejszymi wydarzeniami w historii całego regionu.\nWydarzenia te są przedmiotem badań historycznych.'),
    103: (
        'Elektrownia jądrowa Żarnowiec\nProjekt budowy elektrowni jądrowej został rozpoczęty w XX wieku i nie został ukończony.\n\nProjekt techniczny\nPlanowana instalacja obejmowała bloki energetyczne oraz zaplecze techniczne.\nBudowę przerwano.',
        'Elektrownia jądrowa Żarnowiec\nProjekt budowy elektrowni jądrowej został rozpoczęty w XX wieku i nie został ukończony.\n\nProjekt techniczny\nPlanowana instalacja obejmowała bloki energetyczne oraz zaplecze techniczne. Zakładano zastosowanie obiegu chłodzenia o przepływie 85 000 m³/h na blok.\nBudowę przerwano.'),
    104: (
        'Jamał\nPółwysep położony jest w północnej części Syberii.\n\nPrzyroda\nNa obszarze półwyspu występuje tundra.\nWarunki klimatyczne wpływają na roślinność i osadnictwo.',
        'Jamał\nPółwysep położony jest w północnej części Syberii.\n\nPrzyroda\nNa obszarze półwyspu występuje tundra.\nWarunki klimatyczne wpływają na roślinność i osadnictwo.\n\nZobacz też\n* Syberia\n* Tundra'),
    105: (
        'Lekarz weterynarii\nLekarz weterynarii zajmuje się zdrowiem zwierząt.\n\nZakres pracy\nDo zadań należy między innymi profilaktyka, diagnostyka i leczenie chorób zwierząt.\nWykształcenie i uprawnienia zawodowe podlegają odpowiednim przepisom.',
        'Lekarz weterynarii\nLekarz weterynarii zajmuje się zdrowiem zwierząt.\n\nZakres pracy\nDo zadań należy między innymi profilaktyka, diagnostyka i leczenie chorób zwierząt.\nWykształcenie i uprawnienia zawodowe podlegają odpowiednim przepisom.\n\nKształcenie\n{{Tabela|kierunek=weterynaria|czas=}}\n[[Kategoria:Zawody'),
    106: (
        'Wędkarstwo morskie\nWędkarstwo morskie polega na rekreacyjnym połowie ryb w wodach morskich.\n\nMetody\nPołów może odbywać się z brzegu lub z jednostki pływającej.\nW zależności od miejsca obowiązują odpowiednie przepisy.',
        'Wędkarstwo morskie\nWędkarstwo morskie polega na rekreacyjnym połowie ryb w wodach morskich.\n\nMetody\nPołów może odbywać się z brzegu lub z jednostki pływającej.\n\nSprzęt\nWybór sprzętu zależy od warunków połowu i gatunku ryb.'),
}

def word_parts(old, new):
    a, b = [re.findall(r'\s+|\w+|[^\w\s]', text) for text in (old, new)]
    left, right = [], []
    for tag,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if i<j: left.append({'text': ''.join(a[i:j]), 'changed':tag!='equal'})
        if k<l: right.append({'text': ''.join(b[k:l]), 'changed':tag!='equal'})
    return left,right

def diff_rows(old,new):
    a,b=old.split('\n'),new.split('\n'); rows=[]
    for tag,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        for n in range(max(j-i,l-k)):
            x=a[i+n] if i+n<j else None; y=b[k+n] if k+n<l else None
            left,right=word_parts(x or '',y or '')
            rows.append({'old':left,'new':right,'old_line':i+n+1 if x is not None else None,'new_line':k+n+1 if y is not None else None,'changed':x!=y})
    return rows

def as_wikicode(text):
    lines=text.split('\n')
    for i,line in enumerate(lines):
        if i and line and not lines[i-1] and i+1<len(lines) and not line.startswith(('*','{{','[[')) and len(line)<45:lines[i]='== '+line+' =='
        elif line.startswith('* '):lines[i]='* [['+line[2:]+']]'
        elif i==0:lines[i]="\'\'\'"+line+"\'\'\'"
    return '\n'.join(lines)

# A deliberately fictional table to exercise the renderer; no real article data.
TEXTS[100] = tuple(text + '\n\nDane szkoleniowe\n{| class="wikitable"\n! Parametr !! Wartość\n|-\n| Linie demo || ' + value + '\n|}' for text,value in zip(TEXTS[100],('2','3')))

def demo_rich(old,new):
    from html import escape
    from rich_views import rich_compare
    def html(text):
        chunks=[]; in_table=False
        for line in text.splitlines():
            if line.startswith('{|'):
                chunks.append('<table class="wikitable">');in_table=True
            elif in_table and line.startswith('|}'):
                chunks.append('</table>');in_table=False
            elif in_table and line.startswith('!'):
                chunks.append('<tr>'+''.join('<th>'+escape(x.strip())+'</th>' for x in line[1:].split('!!'))+'</tr>')
            elif in_table and line.startswith('|-'):
                continue
            elif in_table and line.startswith('|'):
                chunks.append('<tr>'+''.join('<td>'+escape(x.strip())+'</td>' for x in line[1:].split('||'))+'</tr>')
            elif line:
                chunks.append('<p>'+escape(line)+'</p>')
        if in_table:chunks.append('</table>')
        return ''.join(chunks)
    return rich_compare(html(old), html(new))

def comparison(pageid):
    old,new=TEXTS[pageid]; a,b=as_wikicode(old),as_wikicode(new)
    return {'old_text':a,'new_text':b,'rows':diff_rows(a,b),'visual_rows':diff_rows(old,new),'visual_blocks':demo_rich(old,new)}


def demo_steps(p,meta):
    """Fictional intermediate versions, ending in the exact existing demo text."""
    from datetime import datetime,timedelta
    old,new=TEXTS[p['pageid']];count=meta['edit_count'];authors=meta['authors'];texts=[old]
    for i in range(1,count):
        texts.append(old+'\n\nNotatka robocza demo: etap '+str(i)+'.')
    texts.append(new)
    ids=[p['stable']]+[p['pageid']*10000+i for i in range(1,count)]+[p['rev']]
    chain=[];views=[]
    for i in range(count):
        a,b=texts[i:i+2];ac,bc=as_wikicode(a),as_wikicode(b)
        chain.append({'old':ids[i],'new':ids[i+1],'author':authors[i%len(authors)],'timestamp':(datetime.fromisoformat(p['since'].replace('Z','+00:00'))+timedelta(minutes=i)).isoformat(),'comment':'Fikcyjna edycja szkoleniowa '+str(i+1),'delta':len(bc.encode())-len(ac.encode())})
        views.append({'rows':diff_rows(ac,bc),'visual_rows':diff_rows(a,b),'visual_blocks':demo_rich(a,b)})
    return chain,views
