#!/usr/bin/env python3
"""정독용 읽기 도구 (업무지침 단계 3).

Claude Code의 Read 도구는 2,000자가 넘는 줄을 잘라 보여 준다. 번역 MD는 한 문단이 한 줄이라
긴 문단 뒷부분을 놓칠 수 있다. 이 도구는 MD 줄 번호를 그대로 유지한 채 긴 줄을 문장 경계에서
나눠 읽기 파일을 만든다. 나뉜 줄은 'L123+'로 표시되므로 위치는 언제나 원래 줄 번호(L123)다.

사용
  plan : 장 경계에 맞춰 읽기 묶음을 나눈다.
         python3 read_chunks.py plan 번역.md [--size 25000] [--out 읽기계획.tsv]
  show : 묶음 번호나 줄 범위를 읽기 파일로 만든다(또는 화면 출력).
         python3 read_chunks.py show 번역.md --chunk 3 [--size 25000] --out 읽기/03.txt
         python3 read_chunks.py show 번역.md --lines 700-760
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import read_lines, headings, section_index  # noqa: E402

WRAP = 600  # 읽기 파일 한 줄 최대 길이(문장 경계 우선)
# 문장 끝(+닫는 부호·각주 표지) 뒤의 공백에서만 자른다. 부호와 표지는 앞 조각에 남긴다.
# (v1.2까지는 re.split이 닫는 따옴표·각주 표지를 함께 지워 인용이 열린 채로 보였다)
SPLIT = re.compile(r'([.?!。][’”"\')\]」』〕]*(?:\[\^[^\]]+\])*)\s+')


def plan(lines, size):
    hs = [h for h in headings(lines) if h[1] <= 4]
    bounds = sorted({1} | {h[0] for h in hs} | {len(lines) + 1})
    chunks, start, acc = [], 1, 0
    for b0, b1 in zip(bounds, bounds[1:]):
        seg = sum(len(lines[i]) for i in range(b0 - 1, b1 - 1))
        if acc and acc + seg > size:
            chunks.append((start, b0 - 1, acc))
            start, acc = b0, 0
        # 제목 하나 아래 구간이 size보다 크면 문단 경계에서 자른다
        if seg > size:
            for i in range(b0 - 1, b1 - 1):
                acc += len(lines[i])
                if acc >= size and not lines[i].strip() == '':
                    chunks.append((start, i + 1, acc))
                    start, acc = i + 2, 0
        else:
            acc += seg
    if start <= len(lines):
        chunks.append((start, len(lines), acc))
    return [c for c in chunks if c[0] <= c[1]]


def wrap(text):
    if len(text) <= WRAP:
        return [text]
    out, buf = [], ''
    for piece in SPLIT.sub('\\1\x00', text).split('\x00'):
        if buf and len(buf) + len(piece) + 1 > WRAP:
            out.append(buf)
            buf = piece
        else:
            buf = (buf + ' ' + piece).strip()
        while len(buf) > WRAP * 2:  # 문장 경계가 없는 아주 긴 덩어리
            out.append(buf[:WRAP])
            buf = buf[WRAP:]
    if buf:
        out.append(buf)
    return out


def render(lines, a, b, sec):
    W = [f'# 읽기: L{a}–L{b}  ({sec(a)})', '']
    last = None
    for n in range(a, b + 1):
        t = lines[n - 1]
        if not t.strip():
            continue
        s = sec(n)
        if s != last and t.startswith('#'):
            last = s
        parts = wrap(t)
        W.append(f'L{n} | {parts[0]}')
        for p in parts[1:]:
            W.append(f'L{n}+ | {p}')
    return '\n'.join(W) + '\n'


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan')
    p.add_argument('md')
    p.add_argument('--size', type=int, default=25000)
    p.add_argument('--out')
    p = sub.add_parser('show')
    p.add_argument('md')
    p.add_argument('--chunk', type=int)
    p.add_argument('--lines')
    p.add_argument('--size', type=int, default=25000)
    p.add_argument('--out')
    a = ap.parse_args()
    lines = read_lines(a.md)
    sec = section_index(lines)
    if a.cmd == 'plan':
        rows = plan(lines, a.size)
        out = open(a.out, 'w', encoding='utf-8') if a.out else sys.stdout
        out.write('묶음\t시작줄\t끝줄\t글자수\t시작 절\n')
        for i, (s, e, c) in enumerate(rows, 1):
            notes = sum(1 for x in lines[s - 1:e] if re.match(r'\[\^[^\]]+\]:', x))
            tag = f' [각주 정의 {notes}개]' if notes else ''
            out.write(f'{i}\t{s}\t{e}\t{c}\t{sec(s)[:80]}{tag}\n')
        sys.stderr.write(f'{len(rows)}개 묶음 (목표 {a.size}자)\n')
    else:
        if a.chunk:
            rows = plan(lines, a.size)
            s, e, _ = rows[a.chunk - 1]
        elif a.lines:
            s, e = (int(x) for x in a.lines.split('-'))
        else:
            sys.exit('--chunk 또는 --lines가 필요합니다')
        txt = render(lines, s, min(e, len(lines)), sec)
        if a.out:
            os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
            with open(a.out, 'w', encoding='utf-8') as f:
                f.write(txt)
            sys.stderr.write(f'L{s}–L{e} → {a.out} (최장 줄 {max(len(x) for x in txt.split(chr(10)))}자)\n')
        else:
            sys.stdout.write(txt)


if __name__ == '__main__':
    main()
