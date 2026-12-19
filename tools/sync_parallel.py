"""Rebuild personal parallel snapshots from the canonical reader and public edits.

Run from any directory: python tools/sync_parallel.py
Storage revision stays stable so existing personal edits/memos remain accessible.
"""
from pathlib import Path
import json,re,hashlib,zipfile
import html as markup

ROOT=Path(__file__).resolve().parents[1]
def data_from_reader(text):
 start=text.index('window.__DATA__=')+len('window.__DATA__=')
 return json.JSONDecoder().raw_decode(text[start:])[0]
def serial(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('</script','<\\/script')
def rebuild():
 data=data_from_reader((ROOT/'index.html').read_text(encoding='utf-8'))
 public=json.loads((ROOT/'translation-edits.json').read_text(encoding='utf-8'))['edits']
 results=[]; exports={}
 for bid,book in data['books'].items():
  path=ROOT/'parallel'/f'{bid}.html';text=path.read_text(encoding='utf-8')
  pattern=r'(<script type="application/json" id="book-data">)(.*?)(</script>)'
  match=re.search(pattern,text,re.S);old=json.loads(match[2]);oldpairs={p['id']:p for c in old['chapters'] for p in c['pairs']}
  noteids={p['anchor']:p for c in old['chapters'] for p in c['pairs'] if p.get('type')=='note' and p.get('anchor')}
  chapters=[];previous=dict(old.get('previousKo',{}))
  for ci,c in enumerate(book['chapters']):
   source=data['orig'][bid]['chapters'][ci]['s'];pairs=[]
   for number,b in enumerate(c['blocks'],1):
    p=dict(oldpairs.get(b['id'],{}));prior=p.get('ko');o=b.get('o') or {};rg=o.get('s');html=public.get(bid+'/'+b['id'],{}).get('html',b['html'])
    if prior is not None and prior!=html:previous.setdefault(b['id'],prior)
    p.update(id=b['id'],ko=html,en='\n\n'.join(f"[p.{x.get('p','?')}] {x['t']}" for x in source[rg[0]:rg[1]]) if rg else '원문은 원전 PDF에서 확인하세요.',type=b['t'],source_ids=list(range(*rg)) if rg else [],pages=o.get('p') or [],pending=bool(o.get('mode')=='page-ocr' or o.get('shared') or o.get('c') in ['l','m']),status='쪽 단위 작업 OCR · 정밀 문단 대조 아님' if o.get('mode')=='page-ocr' else '공유/추정 원문 경계' if o.get('shared') or o.get('c')=='m' else '기준 원문 연결' if rg else '원전 PDF/앞부분 참조',editable=b['t'] not in ['fig','diagram'],label=f"문단 {number}"+(f" · 원서 {o['p'][0]}쪽" if o.get('p') else ''))
    pairs.append(p)
   for ni,n in enumerate(c['notes']):
    p=dict(noteids.get(n['n'],{}));pid=p.get('id',f'{bid}-{c["id"]}-note-{ni}');prior=p.get('ko')
    if prior is not None and prior!=n['html']:previous.setdefault(pid,prior)
    p.update(id=pid,anchor=n['n'],ko=n['html'],en=p.get('en','원주는 원전 PDF에서 확인하세요.'),type='note',note=n.get('display',str(ni+1)),label='주석 '+n.get('display',str(ni+1)),status='번역·원주 검토 기록 있음 · 표시 원문 연결은 별도',pending=bool(p.get('pending')),editable=False)
    pairs.append(p)
   # Preserve unmatched source units and their personal memo IDs.
   if ci<len(old['chapters']):pairs.extend(p for p in old['chapters'][ci]['pairs'] if p.get('type') in ['unmatched','unmatched-note'])
   chapters.append(dict(title=c['title'],pairs=pairs,notice='본문·주석 검토 완료(r4). 원시 OCR·자동 문단 연결의 정확성을 전수 인증한 것은 아닙니다.'))
  revision=hashlib.sha256(serial(chapters).encode()).hexdigest()[:12]
  updated=dict(old,chapters=chapters,revision=revision,storageRevision=old.get('storageRevision',old['revision']),previousKo=previous,contentRevision='r4-'+revision,scope='검토·수정본 r4. '+('원저19장 중 제공 선별10장만 수록·대조했습니다.' if bid=='vd' else '수록 본문·원주·색인 텍스트 대조를 마쳤습니다.')+' 원서·해석 질문은 별도 기록하며 원문 연결의 추정 표시는 유지합니다.',provenance='메인 서재의 r4 내장 데이터와 공개 교정 파일에서 동기화. 기존 개인 편집·메모 저장소를 유지합니다. 독립 전문가 감수는 아닙니다.')
  text=text[:match.start(2)]+serial(updated)+text[match.end(2):]
  path.write_text(text,encoding='utf-8');results.append(dict(book=bid,units=sum(len(c['pairs']) for c in chapters),revision=revision))
  exports[book['title']+'_원문번역_개인대조본.html']=text
  md=['# '+book['title']+' · 원문·번역 대조본 r4','',updated['scope'],'','HTML 형식의 강조·주석·표·도표를 보존했습니다. SVG 표시는 앱에 따라 다를 수 있으며 HTML 파일이 표시 기준입니다.','']
  for chapter in chapters:
   md+=['## '+chapter['title'],'',chapter['notice'],'']
   for pair in chapter['pairs']:
    md+=['### '+pair['label'],'',pair['status'],'','<blockquote lang="en">'+markup.escape(pair.get('en','')).replace('\n','<br/>')+'</blockquote>','']
    if pair.get('anchor'):md+=['<a id="'+pair['anchor']+'"></a>','']
    md+=[pair['ko'],'']
  exports[book['title']+'_원문번역_대조작업본.md']='\n'.join(md)
 with zipfile.ZipFile(ROOT/'parallel/jameson-parallel.zip','w',zipfile.ZIP_DEFLATED) as z:
  exports.update({name:(ROOT/'parallel'/name).read_text(encoding='utf-8') for name in ['index.html','rc.html','hv.html','vd.html','ar.html','README.md','REVIEW_STATUS.md']})
  for name,value in sorted(exports.items()):
   info=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,value.encode('utf-8'))
 return results
if __name__=='__main__':print(json.dumps(rebuild(),ensure_ascii=False))
