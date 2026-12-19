import json,re,threading,functools,hashlib,subprocess,sys,zipfile,tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
s=(ROOT/'index.html').read_text(encoding='utf-8');data=json.JSONDecoder().raw_decode(s[s.index('window.__DATA__=')+16:])[0]
public=json.loads((ROOT/'translation-edits.json').read_text(encoding='utf-8'))
parallel={}
for bid,book in data['books'].items():
 soup=BeautifulSoup((ROOT/'translations'/f'{book["title"]}.html').read_text(encoding='utf-8'),'html.parser')
 normalized=lambda t:re.sub(r'\s+','',BeautifulSoup(t,'html.parser').get_text())
 texts={normalized(str(n)) for n in soup.find_all(['p','li','blockquote','figure','h3','h4','table'])}
 p=json.loads(BeautifulSoup((ROOT/'parallel'/f'{bid}.html').read_text(encoding='utf-8'),'html.parser').find(id='book-data').string);parallel[bid]=p
 pairs={p['id']:p for c in p['chapters'] for p in c['pairs']};notes={p.get('anchor'):p for p in pairs.values() if p.get('type')=='note'}
 for c in book['chapters']:
  for unit in c['blocks']+c['notes']:
   id=unit.get('id',unit.get('n'));expected=public['edits'].get(bid+'/'+id,{}).get('html',unit['html'])
   expected_text=normalized(expected)
   assert any(expected_text==t or (expected_text in t and len(t)-len(expected_text)<5) for t in texts),(bid,id,'standalone')
   pair=pairs.get(id) if 'id' in unit else notes.get(id)
   assert pair and normalized(pair['ko'])==expected_text,(bid,id,'parallel')
 assert len(p['chapters'])==len(book['chapters'])
 assert p['storageRevision']=='8b7afa399ca4'
with zipfile.ZipFile(ROOT/'parallel/jameson-parallel.zip') as z:
 assert len([n for n in z.namelist() if n.endswith('_대조작업본.md')])==4
 assert z.testzip() is None
digest=lambda:hashlib.sha256(b''.join(p.read_bytes() for p in sorted((ROOT/'parallel').glob('*.html')))+(ROOT/'parallel/jameson-parallel.zip').read_bytes()).hexdigest()
before=digest();subprocess.run([sys.executable,str(ROOT/'tools/sync_parallel.py')],check=True,capture_output=True);assert before==digest(),'Generator must be reproducible'
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)));threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as pw:
 browser=pw.chromium.launch();context=browser.new_context(viewport={'width':390,'height':844},accept_downloads=True);page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.route('https://fonts.googleapis.com/**',lambda r:r.abort())
 # Public overlays also reach the parallel view, without destroying existing local edits/memos.
 legacy='jameson.personal.parallel.v1.rc.8b7afa399ca4';pid='rc_c6_p003';state={'chapter':0,'edits':{pid:'개인 보존 '+parallel['rc']['previousKo'][pid]},'memos':{'rc_intro_p001':'기존 메모'},'at':9999999999999}
 context.add_init_script('localStorage.setItem('+json.dumps(legacy)+','+json.dumps(json.dumps(state,ensure_ascii=False))+')')
 patched={'version':1,'edits':{'rc/rc_intro_p001':{'html':'공개 실시간 교정'}}}
 page.route('**/translation-edits.json',lambda r:r.fulfill(json=patched));page.goto(url+'parallel/rc.html');page.locator('.pair').first.wait_for();assert '공개 실시간 교정' in page.locator('#content').inner_text()
 ci=next(i for i,c in enumerate(parallel['rc']['chapters']) if any(p['id']==pid for p in c['pairs']));page.locator('#chapter').select_option(str(ci));assert '개인 보존' in page.locator('#pair-'+pid).inner_text();assert '공개 검토본 갱신' in page.locator('#pair-'+pid).inner_text()
 ci40=next(i for i,c in enumerate(parallel['rc']['chapters']) if any(p.get('anchor')=='rc-note-40' for p in c['pairs']));ci17=next(i for i,c in enumerate(parallel['rc']['chapters']) if any(p.get('anchor')=='rc-note-17' for p in c['pairs']));assert ci40!=ci17
 page.locator('#chapter').select_option(str(ci40));page.locator('a[href="#rc-note-17"]').first.click();assert page.locator('#chapter').input_value()==str(ci17);assert page.locator('#rc-note-17').count()==1
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 # The current public base is embedded in a downloaded file; reopening it must be offline.
 with tempfile.TemporaryDirectory() as folder:
  with page.expect_download() as event:page.locator('#save').click()
  saved=Path(folder)/'saved.html';event.value.save_as(saved)
  offline=browser.new_context();reopened=offline.new_page();requests=[];reopened.on('request',lambda r:requests.append(r.url) if r.url.startswith('http') else None);reopened.goto(saved.as_uri());reopened.locator('.pair').first.wait_for();reopened.locator('#chapter').select_option('0');assert '공개 실시간 교정' in reopened.locator('#content').inner_text();assert not requests;offline.close()
 # Main-reader note-to-note links must not be mistaken for book route hashes.
 clean=browser.new_context(viewport={'width':390,'height':844});main=clean.new_page();main.on('pageerror',lambda e:errors.append(str(e)));main.route('https://fonts.googleapis.com/**',lambda r:r.abort());main.goto(url+'#rc');main.locator('#translation-tools').wait_for();main.locator('#btn-toc').click();main.locator(f'#toc button[data-ci="{ci40}"]').click();main.locator('sup.fn[data-n="rc-note-40"]').click();main.locator('.fnpop a[href="#rc-note-17"]').click();assert main.locator('.fnpop b').inner_text()=='17';assert main.url.endswith('#rc')
 assert not errors,errors
 browser.close()
server.shutdown()
print('PASS: all copies/notes match, existing public edit retained, reproducible HTML+MD export, old personal edits/memos, live public overlays, cross-chapter notes, mobile')
