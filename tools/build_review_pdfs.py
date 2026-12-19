"""Print the reviewed standalone translations as A4/A5 PDF snapshots.

Dependencies: beautifulsoup4, playwright + Chromium, pymupdf.
Windows font files are read from --font-dir (default C:/Windows/Fonts).
No network resources are needed. Existing PDF files are backed up outside
the repository before replacement. Run verify_review_pdfs.py afterwards.
"""
from pathlib import Path
from datetime import datetime
import argparse, hashlib, json, re, shutil, sys
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BOOKS = {'rc':'자본을 재현하기','hv':'헤겔 변주','vd':'변증법의 원자가','ar':'리얼리즘의 이율배반'}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical():
    text=(ROOT/'index.html').read_text(encoding='utf-8')
    data=json.JSONDecoder().raw_decode(text[text.index('window.__DATA__=')+16:])[0]
    edits=json.loads((ROOT/'translation-edits.json').read_text(encoding='utf-8'))['edits']
    return data, edits

def normalize(text):
    return re.sub(r'\s+','',BeautifulSoup(text,'html.parser').get_text())

def font_css(folder):
    faces=[('PrintSerif','NotoSerif-Regular.ttf','normal','normal'),
           ('PrintSerif','NotoSerif-Bold.ttf','bold','normal'),
           ('PrintSerif','NotoSerif-Italic.ttf','normal','italic'),
           ('PrintSerif','NotoSerif-BoldItalic.ttf','bold','italic'),
           ('PrintKorean','HANBatang.ttf','normal','normal'),
           ('PrintKorean','HANBatangB.ttf','bold','normal')]
    css=[]
    for family,filename,weight,style in faces:
        path=folder/filename
        if not path.exists(): raise FileNotFoundError(path)
        css.append(f'@font-face{{font-family:{family};src:url("{path.as_uri()}");font-weight:{weight};font-style:{style};font-display:block}}')
    return '\n'.join(css)

def prepare(bid,title,folder,fontdir,date):
    source=ROOT/'translations'/f'{title}.html'
    soup=BeautifulSoup(source.read_text(encoding='utf-8'),'html.parser')
    soup.title.string=title+' — 검토·수정본 r4 · PDF 개정판 '+date
    data,edits=canonical()
    # Never publish PDFs from stale standalone snapshots.
    source_texts={normalize(str(n)) for n in soup.find_all(['p','li','blockquote','figure','h3','h4','table'])}
    units=[]
    for chapter in data['books'][bid]['chapters']:
        for unit in chapter['blocks']+chapter['notes']:
            ident=unit.get('id',unit.get('n'))
            expected=edits.get(bid+'/'+ident,{}).get('html',unit['html'])
            text=normalize(expected)
            if not any(text==t or (text in t and len(t)-len(text)<5) for t in source_texts):
                raise ValueError(f'Standalone differs from current public text: {bid}/{ident}')
            units.append({'id':ident,'html':expected,'type':unit.get('t','note')})
    for node in soup.select('style, script, aside.revision-notice'):
        node.decompose()
    for node in soup.select('a.back'):
        node.decompose()  # Screen navigation arrow; note text/calls are retained.
    for i,node in enumerate(soup.select('div.chapter')):
        if i==0:
            node['class']=node.get('class',[])+['title-page']
        elif len(node.get_text(strip=True))<160 and not node.select('div.notes') and node.find('h2'):
            node['class']=node.get('class',[])+['part-page']
    titlepage=soup.select_one('.title-page')
    badge=soup.new_tag('p',attrs={'class':'edition-label'})
    badge.string='검토·수정본 r4 · PDF 개정판 · '+date
    titlepage.append(badge)
    if bid=='vd':
        label=soup.new_tag('p',attrs={'class':'scope-label'})
        label.string='원저 19장 중 제공 선별 10장'
        titlepage.append(label)
    scope=('원저 19장 중 제공된 1·2·3·9–14·19장을 수록했습니다. 제공되지 않은 4–8장과 15–18장은 포함하지 않습니다.' if bid=='vd'
           else '제공된 본문·주석'+('·색인' if bid in ['rc','hv','ar'] else '')+'의 대조 결과와 복원 내용을 반영했습니다.')
    guide=BeautifulSoup(f'''<div class="chapter edition-guide"><h2>수정판 안내</h2>
    <p>이 PDF는 제임슨 서재의 검토·수정본 r4와 제작 시점의 공개 교정을 반영한 개정판입니다. 문법·의미·고유명사·원문 연결·주석 지시의 확정 수정을 적용하고, 헌사와 누락 색인 등 복원 내용을 포함했습니다.</p>
    <p>{scope}</p><p>원서·해석의 판단 보류는 유지했습니다. 모델의 원문 대조 및 보조검토이며 독립 전문가 감수는 아닙니다. 인용·각주·색인에 적힌 원서 쪽수는 이 PDF의 새 쪽번호와 다릅니다. 색인 숫자와 n 표기는 영어 원서의 인쇄 쪽수와 해당 각주를 가리킵니다.</p>
    <p>각 장의 주석과 본문의 주석 호출을 연결했습니다. PDF 책갈피와 목차 링크로 장을 이동할 수 있습니다. 쪽 아래 숫자는 이 개정 PDF의 쪽수입니다.</p>
    <p>제작일: {date}. 이후 공개 교정은 웹 서재에 먼저 반영될 수 있으므로 최신 이력은 아래 주소에서 확인하세요.</p>
    <p class="web-link"><a href="https://gigabgim59-sketch.github.io/mmmm/review/">검토 범위·보고서·교정 이력</a><br/>https://gigabgim59-sketch.github.io/mmmm/review/</p></div>''','html.parser').div
    titlepage.insert_after(guide)
    # Title becomes a heading for accessible outline navigation.
    heading=titlepage.select_one('p.large')
    if heading: heading.name='h1'
    style=soup.new_tag('style')
    style.string=font_css(fontdir)+'''
    *{box-sizing:border-box}
    html{background:white;color:#171717}
    body{font-family:PrintSerif,PrintKorean,serif;font-size:var(--body-size);line-height:1.72;margin:0;padding:0}
    p,li,blockquote{line-height:1.72;orphans:3;widows:3}
    p{margin:0 0 .62em;text-align:justify;text-justify:inter-character;text-indent:1em;overflow-wrap:anywhere;word-break:normal}
    h1,h2,h3,h4{break-after:avoid;page-break-after:avoid;line-height:1.5;word-break:keep-all;overflow-wrap:anywhere}
    h1{font-size:2.3em;margin:0 0 1em;text-align:center}
    h2{font-size:1.55em;margin:0 0 1.4em;text-align:center}
    h3{font-size:1.15em;margin:1.7em 0 .7em;text-align:left}
    h4{font-size:1.05em;margin:1.3em 0 .6em}
    a{color:inherit;text-decoration:none}
    sup.fn{font-size:.68em;line-height:0;vertical-align:super}
    .chapter{break-before:page;page-break-before:always}
    .chapter:first-of-type{break-before:auto;page-break-before:auto}
    .title-page{padding-top:20mm;text-align:center;min-height:var(--title-height);break-after:page}
    .title-page p{text-align:center;text-indent:0;margin:.7em 0}
    .title-page .pc4{font-weight:bold;font-size:1.1em}
    .title-page h1.pc4{font-size:2.1em}
    .title-page .dedication{margin-top:2.3em;font-size:.92em}
    .title-page .edition-label{margin-top:2.5em;font-size:.78em;color:#555}
    .title-page .scope-label{font-size:.88em;font-weight:bold}
    .pc1,.pc4{text-align:center;text-indent:0}
    .part-page{padding-top:32mm;min-height:var(--title-height)}
    .part-page p{text-align:center;text-indent:0}
    .edition-guide p{text-indent:0;margin-bottom:1em}
    .edition-guide .web-link{font-size:.85em;word-break:break-all}
    .toc p.tocline{text-align:left;text-indent:0;break-inside:avoid;border-bottom:1px dotted #aaa;padding-bottom:.55em;margin-bottom:.8em}
    .toc a{font-weight:bold}.tocen{display:block;font-size:.87em;color:#555;margin-top:.15em}
    blockquote{margin:1em 1.3em}
    blockquote p{text-indent:0;font-size:.96em}
    .notes{margin-top:2.4em;font-size:.85em}
    .notes hr{border:0;border-top:.5pt solid #888;width:35%;margin:0 0 1em}
    .notes p.nh{font-weight:bold;text-indent:0;break-after:avoid}
    .notes ol{padding-left:1.8em;margin:0}
    .notes li{margin-bottom:.85em;text-align:justify;overflow-wrap:anywhere}
    figure{max-width:100%;margin:1.7em 0;break-inside:avoid;page-break-inside:avoid;text-align:center}
    figure svg{width:100%;height:auto;max-height:110mm;overflow:visible}
    svg text{font-family:PrintSerif,PrintKorean,serif;fill:#222}
    svg .key{font-weight:bold}
    figure.square svg text{font-size:13px}
    figure.square svg line{stroke:#555;stroke-width:1.2}
    figcaption{font-size:.85em;line-height:1.5;margin-top:.6em}
    details{display:none}
    table{width:100%;border-collapse:collapse;font-size:.88em}
    td,th{padding:.4em;border:1px solid #999}tr{break-inside:avoid}
    .editorial-note{font-size:.92em}
    '''
    soup.head.append(style)
    target=folder/f'{bid}-print.html'
    target.write_text(str(soup),encoding='utf-8')
    (folder/f'{bid}-expected.json').write_text(json.dumps(units,ensure_ascii=False),encoding='utf-8')
    return target, {'book':bid,'title':title,'sourceSha256':digest(source),'units':len(units),'notes':sum(len(c['notes']) for c in data['books'][bid]['chapters']),'figures':len(soup.select('svg'))}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir',type=Path,default=ROOT.parent/'work/pdf-r4')
    parser.add_argument('--font-dir',type=Path,default=Path('C:/Windows/Fonts'))
    parser.add_argument('--books',nargs='+',default=list(BOOKS),choices=BOOKS)
    parser.add_argument('--formats',nargs='+',default=['a4','a5'],choices=['a4','a5'])
    args=parser.parse_args();args.work_dir.mkdir(parents=True,exist_ok=True)
    backup=args.work_dir/'before';backup.mkdir(exist_ok=True)
    date=datetime.now().strftime('%Y-%m-%d')
    report={'revision':'r4-pdf1','date':date,'publicEditsSha256':digest(ROOT/'translation-edits.json'),'books':[],'outputs':[]}
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for bid in args.books:
            title=BOOKS[bid];source,entry=prepare(bid,title,args.work_dir,args.font_dir,date);report['books'].append(entry)
            for fmt in args.formats:
                output=ROOT/'pdf'/f'{bid}-ko-{fmt}.pdf'
                old=backup/output.name
                if output.exists() and not old.exists():shutil.copy2(output,old)
                page=browser.new_page()
                requested=[];page.on('request',lambda r:requested.append(r.url) if r.url.startswith(('http://','https://')) else None)
                page.goto(source.as_uri(),wait_until='load')
                page.emulate_media(media='print')
                a5=fmt=='a5'
                page.add_style_tag(content=f':root{{--body-size:{10.5 if a5 else 11.5}pt;--title-height:{150 if a5 else 220}mm}}')
                page.evaluate('document.fonts.ready')
                page.evaluate('''async()=>{await document.fonts.load('11pt PrintSerif');await document.fonts.load('11pt PrintKorean');await document.fonts.load('bold 11pt PrintKorean');}''')
                assert not requested,requested
                footer=f'''<div style="font-family:'Malgun Gothic',sans-serif;font-size:8px;color:#666;width:100%;padding:0 {16 if a5 else 23}mm;display:flex;justify-content:space-between"><span>{title} · r4 개정판</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>'''
                page.pdf(path=str(output),format=fmt.upper(),print_background=True,display_header_footer=True,header_template='<span></span>',footer_template=footer,margin={'top':('17mm' if a5 else '22mm'),'bottom':('19mm' if a5 else '23mm'),'left':('16mm' if a5 else '23mm'),'right':('16mm' if a5 else '23mm')},outline=True,tagged=True)
                page.close()
                item={'file':str(output.relative_to(ROOT)).replace('\\','/'),'sha256':digest(output),'bytes':output.stat().st_size,'book':bid,'format':fmt}
                report['outputs'].append(item)
                print(json.dumps(item,ensure_ascii=False),flush=True)
        browser.close()
    (args.work_dir/'build.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
