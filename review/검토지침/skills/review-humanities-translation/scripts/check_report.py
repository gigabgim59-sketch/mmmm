#!/usr/bin/env python3
"""검토 보고서 자체 검증 (업무지침 단계 6).

사용: python3 check_report.py 보고서.md 번역.md [--max-quote 30] [--sample 0.1]

검사
  - 필수 절(0~4) 존재
  - 항목 ID 형식·중복, 유형 코드·심각도·확신도 값
  - 위치 줄 번호가 번역 MD 범위 안인지, 식별 인용이 그 줄(±2줄)에 실제로 있는지
  - 식별 인용 길이(기본 30자 이하)
  - 대체 문안이 섞였는지(금지 표지)
  - 무작위 표본 목록 출력(사람이 다시 열어 볼 항목)
오류가 있으면 종료 코드 1.
"""
import argparse
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import read_lines, strip_markup  # noqa: E402

CODES = {f'S{i}' for i in range(1, 6)} | {f'K{i}' for i in range(1, 8)} | \
        {f'V{i}' for i in range(1, 6)} | {f'O{i}' for i in range(1, 6)} | \
        {'N1', 'N2', 'R1', 'R2'}
ITEM = re.compile(r'^###\s*\[([^\]]+)\]\s*(.*)$')
ID_RX = re.compile(r'^\d{2}-[A-Za-z0-9]+-\d{3}$')
FORBID = re.compile(r'(수정안|대체\s*문안|제안\s*문안|고친\s*문장|교정\s*문안|다음과 같이 바꾸|→\s*[「“"‘])')
# 양식(보고서양식.md) 머리 안내문 자체가 '고친 문장'을 담고 있어 예외로 둔다
TEMPLATE_NOTE = re.compile(r'^>\s.*고친 문장은 담지 않는다')
REQUIRED = ['## 0.', '## 1.', '## 2.', '## 3.', '## 4.']


def norm(s):
    s = strip_markup(s)
    s = re.sub(r'[\s「」『』“”‘’"\'…·,.\-—–]', '', s)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('report')
    ap.add_argument('md')
    ap.add_argument('--max-quote', type=int, default=30)
    ap.add_argument('--sample', type=float, default=0.1)
    a = ap.parse_args()

    rep = read_lines(a.report)
    md = read_lines(a.md)
    md_norm = [norm(x) for x in md]
    book_no = re.match(r'(\d{2})', os.path.basename(a.md))
    book_no = book_no.group(1) if book_no else None
    err, warn = [], []

    text = '\n'.join(rep)
    for r in REQUIRED:
        if r not in text:
            err.append(f'필수 절 없음: {r}')

    items = []
    cur = None
    for i, ln in enumerate(rep, 1):
        m = ITEM.match(ln)
        if m:
            cur = {'id': m.group(1).strip(), 'head': m.group(2), 'line': i, 'fields': {}}
            items.append(cur)
            continue
        if cur is not None:
            f = re.match(r'^\s*-\s*([^:：]+)[:：]\s*(.*)$', ln)
            if f:
                cur['fields'][f.group(1).strip()] = f.group(2).strip()
            elif ln.startswith('## '):
                cur = None
        if FORBID.search(ln) and not TEMPLATE_NOTE.search(ln):
            err.append(f'보고서 L{i}: 대체 문안으로 보이는 표지 → {ln.strip()[:60]}')

    seen = set()
    for it in items:
        tag = f"[{it['id']}](보고서 L{it['line']})"
        if not ID_RX.match(it['id']):
            err.append(f'{tag} ID 형식 오류 (예: 05-C1-014)')
        elif book_no and not it['id'].startswith(book_no + '-'):
            warn.append(f'{tag} ID의 책 번호가 파일 번호 {book_no}와 다름')
        if it['id'] in seen:
            err.append(f'{tag} ID 중복')
        seen.add(it['id'])
        parts = [p.strip() for p in re.split(r'[·|/]', it['head']) if p.strip()]
        code = parts[0] if parts else ''
        if code not in CODES:
            err.append(f'{tag} 유형 코드 "{code}" 없음/오류')
        if not any(p in ('상', '중', '하') for p in parts):
            err.append(f'{tag} 심각도(상/중/하) 없음')
        if not any(p in ('확정', '추정') for p in parts):
            err.append(f'{tag} 확신도(확정/추정) 없음')
        loc = it['fields'].get('위치', '')
        lm = re.findall(r'L(\d+)', loc)
        if not lm:
            err.append(f'{tag} 위치에 줄 번호(L123) 없음')
            continue
        q = it['fields'].get('식별 인용', '')
        qm = re.search(r'「(.+?)」', q)
        if not qm:
            err.append(f'{tag} 식별 인용 「…」 없음')
            continue
        quote = qm.group(1)
        if len(quote) > a.max_quote:
            err.append(f'{tag} 식별 인용 {len(quote)}자 > {a.max_quote}자')
        nq = norm(quote.replace('…', ''))
        pieces = [norm(p) for p in quote.split('…') if norm(p)]
        found = False
        for L in map(int, lm):
            if not 1 <= L <= len(md):
                err.append(f'{tag} L{L}이 번역 MD 범위(1~{len(md)}) 밖')
                continue
            window = ''.join(md_norm[max(0, L - 3):L + 2])
            if (nq and nq in window) or (pieces and all(p in window for p in pieces)):
                found = True
        if not found:
            err.append(f'{tag} 식별 인용이 L{",".join(lm)}(±2줄)에 없음: 「{quote}」')
        if not it['fields'].get('이유'):
            err.append(f'{tag} 이유 없음')
        if '원문 대조' not in it['fields']:
            warn.append(f'{tag} 원문 대조 여부 표시 없음')

    print(f'항목 {len(items)}개 / 오류 {len(err)} / 경고 {len(warn)}')
    for e in err:
        print('오류', e)
    for w in warn:
        print('경고', w)
    if items:
        k = max(1, int(len(items) * a.sample))
        random.seed(len(items))
        print('\n다시 열어 볼 표본:', ', '.join(it['id'] for it in random.sample(items, min(k, len(items)))))
    sys.exit(1 if err else 0)


if __name__ == '__main__':
    main()
