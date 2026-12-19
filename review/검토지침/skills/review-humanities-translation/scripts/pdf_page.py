#!/usr/bin/env python3
"""원본 PDF 쪽 대조 도구 (업무지침 §6.1).

쪽 이미지 렌더링: PyMuPDF(pip install pymupdf)가 있으면 그것을 쓰고, 없으면 pdftoppm(poppler)을 쓴다.
OCR(ocr/pagemap/reocr): tesseract와 해당 언어 데이터가 필요하다. 없으면 알려 주고 멈춘다.
판정의 근거는 언제나 쪽 이미지다. 이미지는 Claude Code의 Read 도구로 직접 본다.

하위 명령
  render  : 쪽 이미지를 PNG로 만든다. 이미지를 직접 보고 판정할 때 쓴다.
            python3 pdf_page.py render 원본.pdf 208 --out 쪽이미지 [--dpi 200] [--crop 0,0.55,1,1]
  ocr     : 쪽을 다시 OCR해 텍스트를 출력한다(대조용, 판정 근거는 이미지).
            python3 pdf_page.py ocr 원본.pdf 200-205 --lang deu [--dpi 300] [--out 폴더]
  pagemap : PDF 쪽 ↔ 인쇄 쪽수 대응표를 만든다(쪽 머리를 OCR하거나 PDF 텍스트 층에서 읽음).
            python3 pdf_page.py pagemap 원본.pdf --lang deu --out 쪽대응.tsv [--source auto|ocr|text]
  reocr   : 전권 재OCR. 이미 만든 쪽은 건너뛴다(이어하기).
            python3 pdf_page.py reocr 원본.pdf --lang deu --out 재OCR폴더 [--dpi 300]
쪽 지정: 208 / 200-210 / 1,5,9-12
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding='utf-8')
    except Exception:
        pass


def need(tool):
    if not shutil.which(tool):
        sys.exit(f'[멈춤] {tool}이(가) 없습니다. 설치 후 다시 실행하세요 '
                 f'(예: apt install poppler-utils tesseract-ocr tesseract-ocr-deu).')


try:
    import pymupdf as fitz  # PyMuPDF 신버전
except Exception:
    try:
        import fitz  # PyMuPDF 구버전
    except Exception:
        fitz = None


def page_count(pdf):
    if fitz:
        with fitz.open(pdf) as d:
            return d.page_count
    need('pdfinfo')
    out = subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout
    m = re.search(r'Pages:\s+(\d+)', out)
    return int(m.group(1)) if m else 0


def parse_pages(spec, n):
    pages = []
    for part in spec.split(','):
        part = part.strip()
        if '-' in part:
            a, b = part.split('-')
            pages += list(range(int(a), int(b) + 1))
        elif part:
            pages.append(int(part))
    return [p for p in pages if 1 <= p <= n]


def render(pdf, page, dpi, out_png, crop=None, gray=True):
    if fitz:
        with fitz.open(pdf) as d:
            pg = d[page - 1]
            r = pg.rect
            clip = None
            if crop:
                x0, y0, x1, y1 = crop
                clip = fitz.Rect(r.x0 + x0 * r.width, r.y0 + y0 * r.height,
                                 r.x0 + x1 * r.width, r.y0 + y1 * r.height)
            pix = pg.get_pixmap(dpi=dpi, clip=clip,
                                colorspace=fitz.csGRAY if gray else fitz.csRGB)
            pix.save(out_png)
        return out_png
    need('pdftoppm')
    with tempfile.TemporaryDirectory() as td:
        base = os.path.join(td, 'p')
        cmd = ['pdftoppm', '-f', str(page), '-l', str(page), '-r', str(dpi), '-png', '-singlefile']
        if gray:
            cmd.append('-gray')
        if crop:
            x0, y0, x1, y1 = crop
            # 쪽 크기(포인트)를 픽셀로 바꿔 잘라낸다
            info = subprocess.run(['pdfinfo', '-f', str(page), '-l', str(page), pdf],
                                  capture_output=True, text=True).stdout
            m = re.search(r'Page\s+%d size:\s+([\d.]+) x ([\d.]+)' % page, info) or \
                re.search(r'Page size:\s+([\d.]+) x ([\d.]+)', info)
            w, h = float(m.group(1)) * dpi / 72, float(m.group(2)) * dpi / 72
            cmd += ['-x', str(int(x0 * w)), '-y', str(int(y0 * h)),
                    '-W', str(int((x1 - x0) * w)), '-H', str(int((y1 - y0) * h))]
        subprocess.run(cmd + [pdf, base], check=True)
        shutil.move(base + '.png', out_png)
    return out_png


def ocr_png(png, lang):
    need('tesseract')
    r = subprocess.run(['tesseract', png, '-', '-l', lang], capture_output=True, text=True)
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('render', 'ocr'):
        p = sub.add_parser(name)
        p.add_argument('pdf')
        p.add_argument('pages')
        p.add_argument('--dpi', type=int, default=200 if name == 'render' else 300)
        p.add_argument('--out', default='.')
        p.add_argument('--crop', help='x0,y0,x1,y1 (0~1 비율)')
        if name == 'ocr':
            p.add_argument('--lang', default='eng')
    p = sub.add_parser('pagemap')
    p.add_argument('pdf')
    p.add_argument('--lang', default='eng')
    p.add_argument('--out', required=True)
    p.add_argument('--pages')
    p.add_argument('--source', choices=('auto', 'ocr', 'text'), default='auto',
                   help='쪽머리 출처. auto: tesseract가 있으면 ocr, 없으면 PDF 텍스트 층')
    p = sub.add_parser('reocr')
    p.add_argument('pdf')
    p.add_argument('--lang', default='eng')
    p.add_argument('--out', required=True)
    p.add_argument('--dpi', type=int, default=300)
    p.add_argument('--pages')
    a = ap.parse_args()

    n = page_count(a.pdf)
    if not n:
        sys.exit('[멈춤] PDF 쪽 수를 읽지 못했습니다.')
    crop = tuple(float(x) for x in a.crop.split(',')) if getattr(a, 'crop', None) else None

    if a.cmd == 'render':
        os.makedirs(a.out, exist_ok=True)
        for pg in parse_pages(a.pages, n):
            suffix = '_crop' if crop else ''
            path = render(a.pdf, pg, a.dpi, os.path.join(a.out, f'p{pg:04d}{suffix}.png'), crop)
            print(path)

    elif a.cmd == 'ocr':
        for pg in parse_pages(a.pages, n):
            with tempfile.TemporaryDirectory() as td:
                png = render(a.pdf, pg, a.dpi, os.path.join(td, 'x.png'), crop)
                txt = ocr_png(png, a.lang)
            if a.out != '.':
                os.makedirs(a.out, exist_ok=True)
                with open(os.path.join(a.out, f'{pg:03d}.txt'), 'w', encoding='utf-8') as f:
                    f.write(txt)
            print(f'=== PDF {pg} ===\n{txt}')

    elif a.cmd == 'pagemap':
        pages = parse_pages(a.pages, n) if a.pages else range(1, n + 1)
        rows = []
        src = a.source
        if src == 'auto':
            src = 'ocr' if shutil.which('tesseract') else 'text'
        if src == 'text' and not fitz:
            sys.exit('[멈춤] --source text에는 PyMuPDF가 필요합니다(pip install pymupdf).')
        print(f'쪽머리 출처: {src}')
        if src == 'text':
            # PDF에 든 텍스트 층(스캔본에 딸린 기존 OCR)에서 쪽 위쪽 9%를 읽는다
            with fitz.open(a.pdf) as d:
                for pg in pages:
                    r = d[pg - 1].rect
                    clip = fitz.Rect(r.x0, r.y0, r.x1, r.y0 + r.height * 0.09)
                    head = ' '.join(d[pg - 1].get_text(clip=clip).split())
                    nums = re.findall(r'(?<![\d§$])(\d{1,4})(?![\d.])', head)
                    cand = nums[0] if head and re.match(r'\d', head) else (nums[-1] if nums and re.search(r'\d\s*$', head) else '')
                    rows.append((pg, cand, head[:80]))
            if not any(h for _, _, h in rows):
                print('[경고] 이 PDF에는 텍스트 층이 없습니다. tesseract를 설치해 --source ocr로 돌리거나, '
                      '쪽 이미지를 몇 장 보고 쪽 차이를 직접 정하세요.', file=sys.stderr)
        else:
            for pg in pages:
                with tempfile.TemporaryDirectory() as td:
                    png = render(a.pdf, pg, 150, os.path.join(td, 'h.png'), (0, 0, 1, 0.09))
                    head = ' '.join(ocr_png(png, a.lang).split())
                nums = re.findall(r'(?<![\d§$])(\d{1,4})(?![\d.])', head)
                cand = nums[-1] if head and re.search(r'\d\s*$', head) else (nums[0] if nums else '')
                rows.append((pg, cand, head[:80]))
        # 인쇄 쪽수 OCR은 숫자를 잘못 읽기 쉽다. 가장 흔한 (PDF쪽 - 인쇄쪽) 차이로 보정한다.
        import collections
        diffs = collections.Counter(pg - int(c) for pg, c, _ in rows if c.isdigit() and 0 <= pg - int(c) < 60)
        off = diffs.most_common(1)[0][0] if diffs else None
        with open(a.out, 'w', encoding='utf-8') as o:
            o.write('PDF쪽\t인쇄쪽(OCR)\t인쇄쪽(보정)\t일치\t쪽머리\n')
            for pg, c, head in rows:
                fixed = pg - off if off is not None and pg - off > 0 else ''
                ok = '' if not c else ('O' if str(fixed) == c else 'X')
                o.write(f'{pg}\t{c}\t{fixed}\t{ok}\t{head}\n')
        print(f'쪽 대응표 → {a.out} (PDF쪽 - 인쇄쪽 = {off}. X 표시는 쪽 이미지로 확인)')

    elif a.cmd == 'reocr':
        os.makedirs(a.out, exist_ok=True)
        pages = parse_pages(a.pages, n) if a.pages else range(1, n + 1)
        done = 0
        for pg in pages:
            dst = os.path.join(a.out, f'{pg:03d}.txt')
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                continue
            with tempfile.TemporaryDirectory() as td:
                png = render(a.pdf, pg, a.dpi, os.path.join(td, 'x.png'))
                txt = ocr_png(png, a.lang)
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(txt)
            done += 1
            if done % 25 == 0:
                print(f'{pg}/{n}쪽', flush=True)
        print(f'재OCR 완료(이번 실행 {done}쪽) → {a.out}')


if __name__ == '__main__':
    main()
