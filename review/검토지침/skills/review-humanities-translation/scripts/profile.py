#!/usr/bin/env python3
"""책의 기준표 초안을 만든다 (업무지침 단계 1).

사용:
  python3 profile.py 번역.md --out 기준표_자동.md [--terms 용어대응.tsv]
         [--probe "오성,지성;선험적,초월론적,초월적"] [--level 2]

담는 것:
  1) 문장 종결 분포 (전체·장별, 본문/인용 분리)
  2) 표기 관례 빈도 (원어 병기 형식, 따옴표, 강조) 전체·장별 우세형
  3) 원어 병기 대응표: 원어 → 한국어 역어 분포, 역어 → 원어 분포, 흔들림 후보
  4) 탐침 용어 장별 빈도 (--probe, ';'로 묶음 구분, ','로 변이형 구분)
  5) 미결·편집 표식 빈도
이 결과는 판정이 아니라 사람이(혹은 LLM이) 읽고 기준표를 확정할 재료다.
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import read_lines, classify, chapters, sentences, ending_of  # noqa: E402

FOREIGN_CH = r"A-Za-zÀ-ÖØ-öø-ÿĀ-žΑ-ωἀ-ῼ"
PAIR = re.compile(
    r'([가-힣][가-힣·\-]*)'                 # 한국어 역어(바로 앞 어절)
    r'\s?([\(\[\{〈])\s*\*{0,2}'
    r'([' + FOREIGN_CH + r'][' + FOREIGN_CH + r"\s\-’'·./]{0,48}?)"
    r'\*{0,2}\s*([\)\]\}〉])')
CLOSE = {'(': ')', '[': ']', '{': '}', '〈': '〉'}
NOTATION = {
    '원어 (괄호)': re.compile(r'[가-힣]\s?\(\*?[' + FOREIGN_CH + r']'),
    '원어 [대괄호]': re.compile(r'[가-힣]\s?\[\*?[' + FOREIGN_CH + r']'),
    '원어 {중괄호}': re.compile(r'[가-힣]\s?\{\*?[' + FOREIGN_CH + r']'),
    '원어 〈꺾쇠〉': re.compile(r'[가-힣]\s?〈\*?[' + FOREIGN_CH + r']'),
    '따옴표 ‘’': re.compile(r'‘'),
    '따옴표 “”': re.compile(r'“'),
    '따옴표 곧은 "': re.compile(r'(?<![=\w])"(?=[가-힣])'),
    "따옴표 곧은 '": re.compile(r"(?<![=\w])'(?=[가-힣])"),
    '낫표 「」': re.compile(r'「'),
    '겹낫표 『』': re.compile(r'『'),
    '꺾쇠 〈〉(한글)': re.compile(r'〈(?=[가-힣])'),
    '강조 *기울임*': re.compile(r'(?<!\*)\*(?!\*)[^*\n]{1,40}(?<!\*)\*(?!\*)'),
    '강조 **굵게**': re.compile(r'\*\*[^*\n]{1,60}\*\*'),
    '하이픈 조어(한글-한글)': re.compile(r'[가-힣]-[가-힣]'),
}
MARKERS = {
    '〔?Q〕 미결': re.compile(r'〔\?Q\d+〕'),
    '〔…:Q〕 보류류': re.compile(r'〔[^〕?]*:Q\d+〕'),
    '[전사교정주]': re.compile(r'\[전사교정주'),
    '[편집주]': re.compile(r'\[편집주'),
    '역주/옮긴이': re.compile(r'역주|옮긴이'),
    '각주 참조 [^]': re.compile(r'\[\^[^\]]+\](?!:)'),
    'HTML 태그': re.compile(r'<[a-zA-Z][^>]*>'),
}


def norm_foreign(f):
    f = f.strip().strip('*').strip()
    f = re.sub(r'\s+', ' ', f)
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--out', required=True)
    ap.add_argument('--terms', help='원어 대응 전체 목록 TSV 경로')
    ap.add_argument('--probe', default='')
    ap.add_argument('--level', default='auto', help='장 구분 제목 수준(기본 auto)')
    ap.add_argument('--min-chapter-sents', type=int, default=20)
    a = ap.parse_args()

    lines = read_lines(a.md)
    kinds = classify(lines)
    chs = chapters(lines, a.level)
    W = []

    def w(s=''):
        W.append(s)

    w(f'# 기준표 자동 집계: {os.path.basename(a.md)}')
    w()
    w('> 판정이 아니라 재료다. 이 표를 읽고 기준표(기준표.md)를 확정한다.')
    w()

    # 1) 종결
    body = sentences(lines, kinds, include=('body',))
    quote = sentences(lines, kinds, include=('quote',))
    fn = sentences(lines, kinds, include=('footnote',))

    def dist(ss):
        c = collections.Counter(ending_of(s) for _, s in ss)
        tot = sum(c.values()) or 1
        return c, tot

    w('## 1. 문장 종결 분포')
    w()
    w('| 구역 | 문장 수 | 다 | 습니다 | 요 | 물음 | 기타 |')
    w('|---|---:|---:|---:|---:|---:|---:|')
    for name, ss in (('본문', body), ('인용 블록', quote), ('각주', fn)):
        c, tot = dist(ss)
        w(f'| {name} | {len(ss)} | ' + ' | '.join(f"{c[k]*100//tot}%" for k in ('다', '습니다', '요', '물음', '기타')) + ' |')
    w()
    c, tot = dist(body)
    major = max(('다', '습니다'), key=lambda k: c[k])
    w(f'- 본문 우세 종결: **{major}** 계열')
    w()
    w('### 장별 본문 종결 (우세 종결과 다른 비율이 높은 장에 ◆)')
    w()
    w('| 시작줄 | 장 | 문장 수 | 다 | 습니다 | 요 | 비고 |')
    w('|---:|---|---:|---:|---:|---:|---|')
    for st, en, title in chs:
        ss = [(l, s) for l, s in body if st <= l <= en]
        if len(ss) < a.min_chapter_sents:
            continue
        cc = collections.Counter(ending_of(s) for _, s in ss)
        t = sum(cc.values()) or 1
        other = '습니다' if major == '다' else '다'
        flag = '◆' if cc[other] * 100 // t >= 15 else ''
        w(f'| {st} | {title[:40]} | {len(ss)} | {cc["다"]*100//t}% | {cc["습니다"]*100//t}% | {cc["요"]*100//t}% | {flag} |')
    w()

    # 2) 표기 관례
    w('## 2. 표기 관례')
    w()
    full = '\n'.join(l for l, k in zip(lines, kinds) if k in ('body', 'quote', 'footnote', 'heading'))
    w('| 표기 | 전체 빈도 |')
    w('|---|---:|')
    for name, rx in NOTATION.items():
        n = len(rx.findall(full))
        if n:
            w(f'| {name} | {n} |')
    w()
    w('### 장별 우세 표기 (원어 병기·따옴표)')
    w()
    groups = {
        '원어 병기': [k for k in NOTATION if k.startswith('원어')],
        '따옴표': [k for k in NOTATION if k.startswith('따옴표') or k.startswith('낫표')],
        '강조': [k for k in NOTATION if k.startswith('강조')],
    }
    w('| 시작줄 | 장 | ' + ' | '.join(groups) + ' |')
    w('|---:|---|' + '---|' * len(groups))
    for st, en, title in chs:
        seg = '\n'.join(lines[st - 1:en])
        cells = []
        for g, keys in groups.items():
            cnt = {k: len(NOTATION[k].findall(seg)) for k in keys}
            cnt = {k: v for k, v in cnt.items() if v}
            if not cnt:
                cells.append('—')
            else:
                top = sorted(cnt.items(), key=lambda x: -x[1])
                cells.append(', '.join(f'{k.split(" ", 1)[1]}:{v}' for k, v in top[:3]))
        w(f'| {st} | {title[:30]} | ' + ' | '.join(cells) + ' |')
    w()

    # 3) 원어 병기 대응
    f2k = collections.defaultdict(collections.Counter)
    k2f = collections.defaultdict(collections.Counter)
    where = collections.defaultdict(list)
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k not in ('body', 'quote', 'footnote', 'heading'):
            continue
        for m in PAIR.finditer(ln):
            if CLOSE[m.group(2)] != m.group(4):
                continue
            ko = m.group(1)
            fo = norm_foreign(m.group(3))
            if len(fo) < 2 or fo.isupper() and len(fo) <= 3:
                continue
            key = fo.lower()
            f2k[key][ko] += 1
            k2f[ko][key] += 1
            where[(key, ko)].append(i + 1)
    w('## 3. 원어 병기 대응')
    w()
    w(f'- 추출한 병기 쌍: {sum(sum(c.values()) for c in f2k.values())}개, 원어 {len(f2k)}종')
    w('- 한국어 쪽은 괄호 바로 앞 어절만 잡으므로 조사·복합어 때문에 변이처럼 보이는 것이 섞인다. 사람이 걸러야 한다.')
    w()
    w('### 3.1 흔들림 후보: 한 원어에 여러 역어 (총 3회 이상)')
    w()
    w('| 원어 | 역어 분포 (줄 번호 예) |')
    w('|---|---|')
    shown = 0
    for key, c in sorted(f2k.items(), key=lambda x: -sum(x[1].values())):
        if len(c) < 2 or sum(c.values()) < 3:
            continue
        # 조사만 다른 변이는 묶어서 본다
        stems = collections.Counter()
        for ko, n in c.items():
            stems[re.sub(r'(의|을|를|이|가|은|는|에|와|과|로|으로|이다|인|적)$', '', ko)] += n
        if len(stems) < 2:
            continue
        cells = '; '.join(f'{ko} {n} (L{",".join(map(str, where[(key, ko)][:3]))})' for ko, n in c.most_common(6))
        w(f'| {key} | {cells} |')
        shown += 1
        if shown >= 80:
            w('| … | 80개에서 자름. 전체는 --terms TSV 참조 |')
            break
    w()
    w('### 3.2 한 역어에 여러 원어 (총 3회 이상)')
    w()
    w('| 역어 | 원어 분포 |')
    w('|---|---|')
    shown = 0
    for ko, c in sorted(k2f.items(), key=lambda x: -sum(x[1].values())):
        if len(c) < 2 or sum(c.values()) < 3:
            continue
        w(f'| {ko} | ' + '; '.join(f'{f} {n}' for f, n in c.most_common(6)) + ' |')
        shown += 1
        if shown >= 60:
            break
    w()
    if a.terms:
        with open(a.terms, 'w', encoding='utf-8') as t:
            t.write('원어\t역어\t횟수\t줄번호\n')
            for key, c in sorted(f2k.items()):
                for ko, n in c.most_common():
                    t.write(f'{key}\t{ko}\t{n}\t{",".join(map(str, where[(key, ko)]))}\n')

    # 4) 탐침
    if a.probe:
        w('## 4. 탐침 용어 장별 빈도')
        w()
        for grp in a.probe.split(';'):
            vs = [v.strip() for v in grp.split(',') if v.strip()]
            if not vs:
                continue
            w(f'### {" / ".join(vs)}')
            w()
            w('| 시작줄 | 장 | ' + ' | '.join(vs) + ' |')
            w('|---:|---|' + '---:|' * len(vs))
            tot = collections.Counter()
            for st, en, title in chs:
                seg = '\n'.join(l for l, k in zip(lines[st - 1:en], kinds[st - 1:en]) if k != 'yaml')
                cnt = [seg.count(v) for v in vs]
                for v, n in zip(vs, cnt):
                    tot[v] += n
                if sum(cnt):
                    w(f'| {st} | {title[:30]} | ' + ' | '.join(map(str, cnt)) + ' |')
            w('| | **합계** | ' + ' | '.join(str(tot[v]) for v in vs) + ' |')
            w()

    # 5) 표식
    w('## 5. 미결·편집 표식')
    w()
    w('| 표식 | 빈도 |')
    w('|---|---:|')
    alltext = '\n'.join(lines)
    for name, rx in MARKERS.items():
        n = len(rx.findall(alltext))
        if n:
            w(f'| {name} | {n} |')
    w()
    with open(a.out, 'w', encoding='utf-8') as o:
        o.write('\n'.join(W) + '\n')
    sys.stderr.write(f'기준표 자동 집계 → {a.out}\n')


if __name__ == '__main__':
    main()
