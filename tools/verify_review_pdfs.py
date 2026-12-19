"""Check PDF snapshots against every reviewed public body/note unit.

Run after build_review_pdfs.py. Layout still requires visual sample review.
"""
from pathlib import Path
from collections import Counter
import argparse, json, re, unicodedata
import pymupdf as fitz
from bs4 import BeautifulSoup
from build_review_pdfs import ROOT, digest

def normalize(text):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).replace('\u00ad','').replace('\u200b','')

def check(work, visual_review=False):
    build=json.loads((work/'build.json').read_text(encoding='utf-8'))
    results=[]
    for item in build['outputs']:
        path=ROOT/item['file'];doc=fitz.open(path)
        expected=json.loads((work/(item['book']+'-expected.json')).read_text(encoding='utf-8'))
        raw=''.join(p.get_text(clip=fitz.Rect(0,0,p.rect.width,p.rect.height-38)) for p in doc)
        text=normalize(raw)
        missing=[]
        for unit in expected:
            soup=BeautifulSoup(unit['html'],'html.parser')
            for hidden in soup.select('details,svg title,svg desc,a.back'):hidden.decompose()
            if soup.svg:
                # Diagram labels are positioned spatially, not in DOM reading order.
                parts=[n.get_text() for n in soup.select('svg text,figcaption')]
                if not parts:parts=[soup.get_text()]
            else:parts=[soup.get_text()]
            for part in parts:
                if normalize(part) not in text:missing.append({'id':unit['id'],'type':unit['type'],'text':part[:120]})
        links=[link for page in doc for link in page.get_links()]
        broken=[link for link in links if link['kind'] in [fitz.LINK_GOTO,fitz.LINK_NAMED] and not 0<=link.get('page',-1)<len(doc)]
        overflow=[];blank=[];fonts=set();figurepages=[]
        for page in doc:
            content=page.get_text(clip=fitz.Rect(0,0,page.rect.width,page.rect.height-38)).strip()
            if not content:blank.append(page.number+1)
            if len(page.get_drawings())>=8:figurepages.append(page.number+1)
            for block in page.get_text('dict')['blocks']:
                for line in block.get('lines',[]):
                    for span in line['spans']:
                        x0,y0,x1,y1=span['bbox']
                        if x0<-.5 or y0<-.5 or x1>page.rect.width+.5 or y1>page.rect.height+.5:
                            overflow.append({'page':page.number+1,'text':span['text'][:60],'bbox':list(span['bbox'])})
            fonts.update(font[0] for font in page.get_fonts())
        unembedded=[];vectorfonts=0
        for xref in fonts:
            _,_,kind,program=doc.extract_font(xref)
            if program:continue
            # Chromium uses self-contained Type3 CharProcs for stroked SVG text.
            # Such fonts have glyph streams rather than a FontFile attachment.
            charprocs=doc.xref_get_key(xref,'CharProcs')
            streams=re.findall(r'(\d+) 0 R',charprocs[1]) if charprocs[0]=='dict' else []
            if kind=='Type3' and streams and all(doc.xref_is_stream(int(x)) for x in streams):vectorfonts+=1
            else:unembedded.append(xref)
        result=dict(item,pages=len(doc),dimensionsPt=list(doc[0].rect)[2:],checkedUnits=len(expected),missingUnits=missing,links=len(links),internalLinks=sum(x['kind'] in [fitz.LINK_GOTO,fitz.LINK_NAMED] for x in links),brokenInternalLinks=len(broken),outlineEntries=len(doc.get_toc()),blankPages=blank,outOfPageSpans=overflow,unembeddedFonts=unembedded,selfContainedType3Fonts=vectorfonts,replacementCharacters=raw.count('\ufffd'),figurePages=figurepages,sha256=digest(path))
        results.append(result)
        print(json.dumps({k:result[k] for k in ['file','pages','checkedUnits','missingUnits','brokenInternalLinks','blankPages','outOfPageSpans','unembeddedFonts','replacementCharacters','figurePages']},ensure_ascii=False),flush=True)
    report={'revision':build['revision'],'date':build['date'],'results':results,'visualReview':'representative title/body/notes/final pages of all8 PDFs and all5 diagrams in A5 inspected; no observed clipping or missing lines' if visual_review else 'pending representative page inspection','checks':'text of all public body/note units, positioned figure labels, page size, links, outlines, embedded font programs or Type3 glyph streams, page bounds, empty pages'}
    (work/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not any(r[k] for r in results for k in ['missingUnits','brokenInternalLinks','blankPages','outOfPageSpans','unembeddedFonts','replacementCharacters']), 'See verification.json'
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir',type=Path,default=ROOT.parent/'work/pdf-r4')
    parser.add_argument('--visual-review-complete',action='store_true',help='Only use after manually inspecting rendered samples')
    args=parser.parse_args()
    check(args.work_dir,args.visual_review_complete)
