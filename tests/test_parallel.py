import os,json,re,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
if (ROOT.parent/'browsers').exists():os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT.parent/'browsers')
manifest=[]
for bid in ['hv','rc','vd','ar']:
    text=(ROOT/'parallel'/(bid+'.html')).read_text(encoding='utf-8')
    book=json.loads(re.search(r'<script type="application/json" id="book-data">(.*?)</script>',text,re.S).group(1))
    manifest.append({'id':bid,'chapters':len(book['chapters'])})
tempdir=tempfile.TemporaryDirectory()
with sync_playwright()as p:
    browser=p.chromium.launch()
    for book in manifest:
        context=browser.new_context(accept_downloads=True,viewport={'width':1440,'height':1000})
        page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        requests=[];page.on('request',lambda r:requests.append(r.url)if r.url.startswith('http')else None)
        path=ROOT/'parallel'/(book['id']+'.html')
        page.goto(path.as_uri());page.locator('.pair').first.wait_for()
        assert page.locator('#chapter option').count()==book['chapters']
        assert not requests,requests
        first=page.locator('.pair').first;original=first.locator('.en').inner_text()
        page.locator('#edit').click();field=page.locator('.ko[contenteditable=true]').first
        field.press('Home');field.press('Control+Home');field.press('E');field.press('D');field.press('I');field.press('T')
        assert 'EDIT' in field.inner_text()
        first.locator('.memo summary').click();first.locator('textarea').fill('이 문단의 개인 교정 메모')
        page.locator('#changes').click();assert 'EDIT' in page.locator('#review-body').inner_text();page.locator('#close-review').click()
        with page.expect_download()as event:page.locator('#save').click()
        target=Path(tempdir.name)/(book['id']+'-saved.html');event.value.save_as(target)
        # Move to another browser context: downloaded HTML itself must retain edits.
        second=browser.new_context(viewport={'width':390,'height':844});reopened=second.new_page();reopened.goto(target.as_uri());reopened.locator('.pair').first.wait_for()
        assert 'EDIT' in reopened.locator('.ko').first.inner_text()
        assert reopened.locator('.en').first.inner_text()==original
        assert reopened.locator('#chapter option').count()==book['chapters']
        assert reopened.locator('textarea').first.input_value()=='이 문단의 개인 교정 메모'
        assert reopened.evaluate('document.documentElement.scrollWidth<=innerWidth')
        reopened.locator('#chapter').select_option(str(book['chapters']-1));assert reopened.locator('.pair').count()>0
        assert not errors,errors
        print('PASS',book['id'],'offline reading, local editing, memo, export, cross-device reopen, chapter navigation, mobile',flush=True)
        second.close();context.close()
    browser.close()
tempdir.cleanup()
