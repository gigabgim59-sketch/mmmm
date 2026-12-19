#!/usr/bin/env python3
"""번역 MD의 제목 트리와 줄 번호 대응표를 만든다.

사용: python3 md_structure.py 번역.md [--out 구조.tsv]
출력: 줄번호, 수준, 제목, 절 범위(끝줄), 본문 글자 수
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import read_lines, headings, classify, HANGUL  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--out')
    a = ap.parse_args()
    lines = read_lines(a.md)
    kinds = classify(lines)
    hs = headings(lines)
    rows = []
    for n, (ln, lv, title) in enumerate(hs):
        end = len(lines)
        for m in hs[n + 1:]:
            if m[1] <= lv:
                end = m[0] - 1
                break
        nxt = hs[n + 1][0] - 1 if n + 1 < len(hs) else len(lines)
        own = sum(len(HANGUL.findall(lines[i])) for i in range(ln, nxt) if kinds[i] == 'body')
        rows.append((ln, lv, title, end, own))
    out = open(a.out, 'w', encoding='utf-8') if a.out else sys.stdout
    out.write('줄\t수준\t제목\t끝줄\t직속본문한글수\n')
    for r in rows:
        out.write('\t'.join(map(str, r)) + '\n')
    cnt = {}
    for k in kinds:
        cnt[k] = cnt.get(k, 0) + 1
    sys.stderr.write(f'줄 {len(lines)} / 제목 {len(hs)} / 줄 종류 {cnt}\n')


if __name__ == '__main__':
    main()
