import os, json, threading, functools, base64, tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
if (ROOT.parent/'browsers').exists():
    os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT.parent/'browsers')
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('https://fonts.googleapis.com/**',lambda r:r.abort())
    page.goto(url+'#rc');page.locator('#translation-tools').wait_for()
    page.get_by_role('button',name='번역 편집',exact=True).click()
    block=page.locator('#text .b').first
    block_id=block.get_attribute('id')
    original=page.evaluate('(id)=>window.__DATA__.books.rc.chapters.flatMap(c=>c.blocks).find(b=>b.id===id).html',block_id)
    block.get_by_role('button',name='바로 수정',exact=True).click()
    field=page.locator('.translation-field')
    field.evaluate('(n)=>n.prepend(document.createTextNode("교정시험 "))')
    page.get_by_role('button',name='원문과 함께 교정',exact=True).click()
    page.locator('.translation-source h4').wait_for()
    bounds=page.evaluate('''() => Object.fromEntries(['#stage','#page','.translation-panel'].map(s=>{const n=document.querySelector(s),r=n.getBoundingClientRect();return [s,{left:r.left,right:r.right,width:r.width,margin:getComputedStyle(n).marginRight}]}))''')
    assert bounds['#page']['right'] <= bounds['.translation-panel']['left'],bounds
    assert page.locator('.translation-field').inner_text().startswith('교정시험')
    page.get_by_role('button',name='임시 저장',exact=True).click()
    assert page.locator('#'+block_id).inner_text().startswith('교정시험')
    page.reload();page.locator('#translation-tools').wait_for()
    assert page.locator('#'+block_id).inner_text().startswith('교정시험')
    # Search must use the modified text.
    page.locator('#btn-search').click(); page.locator('#q').fill('교정시험')
    page.locator('.hit').first.wait_for();page.locator('.hit').first.click()
    page.get_by_role('button',name='수정 목록 (1)',exact=True).click()
    page.get_by_label('검토 완료',exact=True).check()
    page.get_by_role('button',name='검토한 수정 공개 반영',exact=True).click()
    # GitHub writes are mocked: test the complete tree/commit/ref sequence.
    calls=[]; uploaded={}
    html=(ROOT/'index.html').read_text(encoding='utf-8')
    def github(route):
        req=route.request;path=req.url.split('/mmmm/')[1];calls.append((req.method,path))
        if path=='git/ref/heads/main':data={'object':{'sha':'head'}}
        elif path=='git/commits/head':data={'tree':{'sha':'tree'}}
        elif path=='git/trees/tree':data={'tree':[{'path':'index.html','sha':'index'},{'path':'translation-edits.json','sha':'edits'}]}
        elif path=='git/blobs/edits':data={'content':base64.b64encode(b'{"version":1,"edits":{}}').decode()}
        elif path=='git/blobs/index':data={'content':base64.b64encode(html.encode()).decode()}
        elif path=='git/blobs':
            uploaded.update(json.loads(req.post_data_json['content']));data={'sha':'blob'}
        elif path=='git/trees':data={'sha':'newtree'}
        elif path=='git/commits':data={'sha':'newcommit'}
        elif path=='git/refs/heads/main':
            assert req.post_data_json['force']==False;data={}
        else:raise AssertionError(path)
        route.fulfill(json=data)
    page.route('https://api.github.com/repos/gigabgim59-sketch/mmmm/**',github)
    page.get_by_label('GitHub 토큰',exact=True).fill('TEST_ONLY')
    page.get_by_role('button',name='확인하고 공개 반영',exact=True).click()
    page.get_by_role('link',name='반영 내역',exact=True).wait_for()
    assert list(uploaded['edits'])==['rc/'+block_id]
    assert uploaded['edits']['rc/'+block_id]['html'].startswith('교정시험')
    assert json.loads(page.evaluate('localStorage.getItem("jr.translation-drafts.v1")'))=={}
    assert 'TEST_ONLY' not in page.evaluate('JSON.stringify(localStorage)')
    assert calls[-1]==('PATCH','git/refs/heads/main')
    # Fresh reader gets published corrections, not only the author's local draft.
    page.route('**/translation-edits.json?*',lambda r:r.fulfill(json=uploaded))
    page.reload();page.locator('#translation-tools').wait_for()
    assert page.locator('#'+block_id).inner_text().startswith('교정시험')
    # A protected footnote survives direct editing.
    page.get_by_role('button',name='번역 편집',exact=True).click()
    note_block=page.locator('#text .b').filter(has=page.locator('sup.fn')).first
    count=note_block.locator('sup.fn').count()
    note_id=note_block.get_attribute('id')
    note_block.get_by_role('button',name='바로 수정',exact=True).click()
    page.locator('.translation-field').evaluate('(n)=>n.prepend(document.createTextNode("각주교정 "))')
    page.get_by_role('button',name='임시 저장',exact=True).click()
    assert page.locator('#'+note_id+' sup.fn').count()==count
    # Unreviewed edits are never included, and changed public paragraphs block writes.
    page.get_by_role('button',name='수정 목록 (1)',exact=True).click()
    page.get_by_label('검토 완료',exact=True).check()
    page.get_by_role('button',name='검토한 수정 공개 반영',exact=True).click()
    page.get_by_label('GitHub 토큰',exact=True).fill('TEST_ONLY')
    page.get_by_label('검토 완료',exact=True).uncheck()
    page.get_by_role('button',name='확인하고 공개 반영',exact=True).click()
    page.get_by_text('검토 상태가 변경되었습니다.',exact=False).wait_for()
    page.locator('.translation-auth').get_by_role('button',name='취소',exact=True).click()
    page.get_by_label('검토 완료',exact=True).check()
    calls.clear()
    newer={'version':1,'edits':{'rc/'+note_id:{'html':'다른 사람이 먼저 수정한 문장'}}}
    page.route('**/git/blobs/edits',lambda r:r.fulfill(json={'content':base64.b64encode(json.dumps(newer).encode()).decode()}))
    page.get_by_role('button',name='검토한 수정 공개 반영',exact=True).click()
    page.get_by_label('GitHub 토큰',exact=True).fill('TEST_ONLY')
    page.get_by_role('button',name='확인하고 공개 반영',exact=True).click()
    page.get_by_text('의 공개 번역이 변경되었습니다.',exact=False).wait_for()
    assert not any(method!='GET' for method,path in calls),calls
    page.locator('.translation-review').get_by_role('button',name='닫기',exact=True).click()
    # Mobile editor remains inside viewport.
    page.set_viewport_size({'width':390,'height':844})
    page.locator('#'+note_id).get_by_role('button',name='원문과 교정',exact=True).click()
    rect=page.locator('.translation-panel').bounding_box()
    assert rect['x']>=0 and rect['width']<=390 and rect['y']>=0
    page.locator('.translation-source h4').wait_for()
    page.screenshot(path=str(Path(tempfile.gettempdir())/'jameson-mobile-editor.png'))
    assert not errors,errors
    browser.close()
print('PASS: inline/panel switching, persistence, search, review invalidation, mocked publish, conflict prevents writes, public reload, footnotes, mobile layout')
server.shutdown()
