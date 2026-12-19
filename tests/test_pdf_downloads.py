"""Exercise the revised PDF downloads without making external requests."""
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import functools, threading, tempfile, json, hashlib
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

manifest=json.loads((ROOT/'review/pdf-release.json').read_text(encoding='utf-8'))
server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as pw, tempfile.TemporaryDirectory() as temporary:
    browser=pw.chromium.launch()
    context=browser.new_context(viewport={'width':390,'height':844},accept_downloads=True)
    page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('https://fonts.googleapis.com/**',lambda route:route.abort())
    page.goto(url+'pdf/');page.get_by_role('heading',name='수정 내용을 반영한 PDF').wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    for item in manifest['outputs']:
        name=item['file'].split('/')[-1]
        link=page.locator(f'a[href="{name}?v={manifest["revision"]}"]')
        with page.expect_download() as event:link.click()
        download=event.value
        assert '_r4개정_'+item['format'].upper() in download.suggested_filename
        path=Path(temporary)/name;download.save_as(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'],name
    page.goto(url+'#rc');page.locator('#translation-tools').wait_for()
    for fmt in ['a5','a4']:
        page.locator('#btn-dl').click()
        with page.expect_download() as event:page.get_by_role('menuitem',name=fmt.upper()+(' 책 판형' if fmt=='a5' else ' 판형')+' · r4 개정 PDF',exact=False).click()
        download=event.value;assert '_r4개정_'+fmt.upper() in download.suggested_filename
        path=Path(temporary)/('main-'+fmt+'.pdf');download.save_as(path)
        item=next(x for x in manifest['outputs'] if x['book']=='rc' and x['format']==fmt)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256']
    assert not errors,errors
    browser.close()
server.shutdown()
print('PASS: all8 revised PDF hub downloads, main-reader A4/A5 downloads, filenames, exact hashes, mobile width')
