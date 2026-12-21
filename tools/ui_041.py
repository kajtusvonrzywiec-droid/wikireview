# SPDX-License-Identifier: AGPL-3.0-or-later
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True)
 for width in [1366,390]:
  p=b.new_page(viewport=dict(width=width,height=820))
  p.set_default_timeout(3500)
  p.on('pageerror',lambda e:print('ERR',e))
  for url in ['/','/new','/later','/my-help','/my-reports','/stats']:
   p.goto('http://127.0.0.1:8894'+url)
   p.wait_for_load_state('networkidle')
   print(width,url,p.evaluate('document.documentElement.scrollWidth'),p.locator('.article-toggle').count())
   if url=='/':p.screenshot(path='q%d.png'%width)
   if url in ['/','/new']:
    p.click('#start-review')
    assert p.locator('.article-toggle').first.get_attribute('aria-expanded')=='true'
    calls=[]
    p.on('request',lambda r:calls.append(r.url) if r.method=='POST' else None)
    p.locator('.rail-row').nth(1).click()
    p.wait_for_load_state('networkidle')
    assert p.locator('.rail-row').nth(1).get_attribute('aria-current')=='true'
    assert not calls,calls
    assert p.locator('.review-actions:visible').first.bounding_box()['y'] < 820
    if url=='/':p.screenshot(path='open%d.png'%width)
    print('open',p.evaluate('document.documentElement.scrollWidth'))
    p.locator('.add-problem:visible').first.click()
    assert p.locator('.problem-guide:visible').count()
    if url=='/':p.screenshot(path='panel%d.png'%width)
    p.locator('.report-drawer:visible>button').click()
    p.locator('[data-act=skip]:visible').first.click()
    p.wait_for_load_state('networkidle')
    assert calls and p.locator('.rail-row[aria-current=true]').count()==1
    p.click('#back-list')
    p.click('#advanced summary')
    p.click('#saved summary')
    p.click('#options summary')
    print('expanded',p.evaluate('document.documentElement.scrollWidth'))
    title=p.locator('.article-title').last.inner_text().split('★')[0].strip()
    p.fill('[name=search]',title)
    p.click('#filters button[type=submit]')
    p.wait_for_load_state('networkidle')
    p.click('#start-review')
    assert title in p.locator('.article-toggle[aria-expanded=true]').first.inner_text()
