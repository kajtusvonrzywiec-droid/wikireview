# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional Chromium/Playwright smoke test (not a production dependency).
Run: python tools/smoke_0322.py
Uses temporary demo data and never contacts Wikimedia.
"""
import os,sys,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Store,Service,ThreadingHTTPServer,handler
from demo_texts import TEXTS
from playwright.sync_api import sync_playwright
original=TEXTS[100]
TEXTS[100]=tuple(text+'\n\n'+'\n'.join('Fikcyjny akapit szkoleniowy '+str(i)+'. '*1+'Treść do sprawdzenia.' for i in range(60)) for text in original)
with tempfile.TemporaryDirectory() as tmp:
    with ThreadingHTTPServer(('127.0.0.1',0),handler(Service(Store(Path(tmp)/'demo.sqlite3'),True))) as http:
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(**({'executable_path':os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') else {}))
                page=browser.new_page(viewport={'width':1440,'height':900})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith('http://127.0.0.1:') else route.abort())
                page.goto(f'http://127.0.0.1:{http.server_port}/')
                card=page.locator('.article').filter(has=page.get_by_text('Tramwaje w Katowicach',exact=True)).first
                card.locator('.article-toggle').click()
                card.get_by_role('button',name='Cały artykuł',exact=True).click()
                assert card.locator('.rich-aligned table').count()==2
                assert card.locator('.rich-aligned .rich-change-new').filter(has_text='3').count()>0
                card.get_by_role('button',name='Dwie kolumny',exact=True).click()
                assert card.locator('.rich-columns .rich-column').count()==2
                assert card.locator('.rich-columns table').count()==2
                page.evaluate("(c)=>{let r=c.getBoundingClientRect(); window.scrollBy(0,r.top+600)}",card.element_handle())
                page.wait_for_timeout(200)
                rect=card.locator('.article-sticky').bounding_box()
                assert rect is not None and abs(rect['y'])<=3,rect
                assert rect['height']<0.7*900,rect
                assert card.get_by_role('button',name='Dwie kolumny',exact=True).is_visible()
                if os.environ.get('WR_SMOKE_SCREENSHOT'):page.screenshot(path=os.environ['WR_SMOKE_SCREENSHOT'])
                card.get_by_role('button',name='Wikikod',exact=True).click()
                assert not card.get_by_role('button',name='Dwie kolumny',exact=True).is_visible()
                assert '{| class="wikitable"' in card.locator('.diff-grid').inner_text()
                card.get_by_role('button',name='Wizualny',exact=True).click()
                card.get_by_role('button',name='Edycja po edycji',exact=True).click()
                card.locator('.revision-nav').wait_for()
                card.locator('.rich-fragments').wait_for()
                # Keyboard action controls are part of the same current pane.
                card.get_by_role('button',name='+ Dodaj problem (F)',exact=True).click()
                assert card.locator('.menu').is_visible()
                card.get_by_role('button',name='+ Dodaj problem (F)',exact=True).click()
                second=page.locator('.article').filter(has=page.get_by_text('Linia kolejowa nr 139',exact=True)).first
                second.locator('.article-toggle').click()
                assert not card.locator('.article-toolbar').is_visible()
                assert second.locator('.article-toolbar').is_visible()
                second.locator('.article-toggle').click()
                assert not second.locator('.article-toolbar').is_visible()
                page.set_viewport_size({'width':390,'height':700})
                card.locator('.article-toggle').click()
                card.get_by_role('button',name='Dwie kolumny',exact=True).click()
                assert card.locator('.rich-columns').is_visible()
                assert card.locator('.article-sticky').bounding_box()['height']<=0.49*700
                assert not errors,errors
                browser.close()
        finally:http.shutdown();t.join()
print('OK: Chromium – tryby porównania, tabela, przypięcie panelu, przełączanie kart, akcja, mały ekran.')
