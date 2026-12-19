#!/usr/bin/env python3
"""자동 신호 수집 (업무지침 단계 2). 판정이 아니라 정독할 후보 목록이다.

사용:
  python3 signals.py 번역.md --out 신호.tsv [--summary 신호요약.md]
         [--style auto|다|습니다] [--long 180] [--extra 번역투추가.txt]

신호 코드
  LONG    문장이 임계 길이 초과                     (K5)
  ADN     관형형 어절이 한 문장에 n개 이상          (K2)
  PRON    지시·대명사가 한 문장에 n개 이상           (K3)
  UI      '-의' 어절이 3개 이상 연속               (S3/K2)
  TLX     번역투 표현 목록 일치                     (S3)
  END     본문 우세 종결과 다른 종결                (S2)
  PAREN   한 문장에 원어 괄호 n개 이상              (K7)
  REP     같은 어절이 연달아 반복                  (교정)
  QUOTE   문단 안 인용부호·괄호 짝이 맞지 않음        (K4/N2: 인용 경계)
  SPACE   접속 부사 뒤·마침표 뒤 띄어쓰기 누락        (N2)
  BREAK   문단 경계에서 문장이 끊긴 후보              (K1/O3; --bracket-break로 대괄호 보충·짧은 첫 문장 조각 추가)
  DUP     '…다'가 다음 말에 붙고 같은 서술어가 곧 되풀이 (K1: 쪽 경계 술어 중복)
출력 TSV 열: 줄, 절, 신호, 값, 발췌(앞 60자)
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (read_lines, classify, sentences, ending_of, strip_markup,  # noqa: E402
                    section_index, chapters)

ADN_END = re.compile(
    r'(?:하는|되는|있는|없는|이는|보이는|주는|하던|되던|이던|있던|'
    r'된|한|진|인|적인|라는|다는|이라는|하다는|'
    r'할|될|있을|없을|일)$')
PRON = re.compile(r'(?<![가-힣])(그것|이것|저것|그들|이들|그녀|그의|그는|그가|그를|그에게|이는|그러한 것|이러한 것)')
TLX_DEFAULT = [
    r'에 다름 아니', r'함에 있어', r'에 있어서', r'로부터의', r'으로부터의',
    r'에 의해 [가-힣]+되', r'되어지', r'되어진', r'에 대한 [가-힣]+의',
    r'에의 ', r'에서의 [가-힣]+의 ', r'를 가지고 있', r'을 가지고 있',
    r'하는 것이 가능하', r'할 수 있는 것이다', r'것이다\s*라는', r'그 자체로서의',
    r'와 같은 그러한', r'이었으니', r'였으니', r'하였으니',
    r'의 그것', r'우리의 그것', r'그것의 [가-힣]+',
    r'~?에 관해서의', r'으로서의 [가-힣]+으로서',
    r'라고 하는 것', r'이라고 하는 것',
]
FOREIGN_PAREN = re.compile(r'[\(\[\{〈]\s*\*{0,2}[A-Za-zÀ-ÿΑ-ωἀ-ῼ]')
# 접속 부사 뒤 띄어쓰기 누락, 마침표 뒤 공백 없이 한글
GLUE_SPACE = re.compile(
    r'(?<![가-힣])(?:그리하여|그러므로|따라서|기꺼이|왜냐하면|그리고|그러나|여전히)'
    r'(?!서|도|나|고|므로|면|니|며|한|하|와|의|야|든|는|라|만|이다|이지만|이며|이고|이라|일)[가-힣]{2,}'
    r'|[가-힣]\.(?=[가-힣])')
# 쪽 경계 술어 중복: 「나타난다실존하는 대상으로 나타난다」(13 L1105, L2082). 연결 어미(-다면, -다고, -다기보다 …)는 뺀다
DUP_RX = re.compile(r'((?<![가-힣])[가-힣]+다)(?![면고는가니며든지만랑기]|[가-힣]?[면고는가니며]\s)(?=[가-힣])\S*(?:\s\S+){0,5}?\s\1(?![가-힣])')
GLUED_PREVIEW = re.compile(r'다음[^.?!]{0,40}?[가-힣]다(?=[가-힣])(?!면|고|는|가|며|만|기|시|른|음|운|양|소)')
# 띄어 쓴 꼴: '다음 …였다 우연적 …다.' — 예고형 술어 뒤에 마침표 없이 다음 구가 이어짐(11: 영역본 쪽 표지 [NNN]에서 반복, 9건 중 6건 참)
GLUED_PREVIEW_SP = re.compile(r'다음[^.?!”"]{0,60}?[가-힣]다 (?!것|수|때|등|바|뿐|듯|중|고|는)[가-힣][^.?!]{1,120}?다\.')
QUOTE_SPAN = 300   # 곧은 따옴표 한 쌍 사이가 이보다 길면 인용 경계 후보


def eojeols(s):
    return [e for e in re.split(r'\s+', strip_markup(s)) if e]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--out', required=True)
    ap.add_argument('--summary')
    ap.add_argument('--style', default='auto')
    ap.add_argument('--long', type=int, default=0, help='0이면 계열 기본값(다:180, 습니다:160)')
    ap.add_argument('--adn', type=int, default=5)
    ap.add_argument('--pron', type=int, default=3)
    ap.add_argument('--paren', type=int, default=3)
    ap.add_argument('--extra', help='번역투 정규식을 한 줄에 하나씩 적은 파일(운영 폴더에서 관리)')
    ap.add_argument('--level', default='auto', help='장 구분 제목 수준(기본 auto)')
    ap.add_argument('--bracket-break', action='store_true',
                    help='문단 경계의 여러 어절 대괄호 보충과 짧은 첫 문장 조각도 BREAK 후보로 냄. 대괄호가 편집 관례인 책(01, 05)에선 잡음이 커서 기본은 끔. 책별 프로필이 켜라고 한 책만 씀')
    ap.add_argument('--josa', help='일괄 치환한 역어(쉼표로 구분). 받침과 안 맞는 조사(주관는, 이성주의은 등)를 JOSA로 냄. 번역자 기록에 「A를 B로 통일」이 있을 때 B를 넣는다 (07, 03)')
    ap.add_argument('--toc', help='차례 줄 범위 START-END. 차례 항목 가운데 본문 제목(#)과 글자가 다른 것을 TOC로 냄 (03: §21 e 이후 39개)')
    a = ap.parse_args()

    lines = read_lines(a.md)
    kinds = classify(lines)
    sec = section_index(lines)
    body = sentences(lines, kinds, include=('body',))
    c = collections.Counter(ending_of(s) for _, s in body)
    style = a.style if a.style != 'auto' else ('습니다' if c['습니다'] > c['다'] else '다')
    long_th = a.long or (160 if style == '습니다' else 180)
    other = '다' if style == '습니다' else '습니다'

    tlx = list(TLX_DEFAULT)
    if a.extra and os.path.exists(a.extra):
        for ln in open(a.extra, encoding='utf-8'):
            ln = ln.rstrip('\n')
            if ln and not ln.startswith('#'):
                tlx.append(ln)
    tlx_rx = [(p, re.compile(p)) for p in tlx]

    rows = []

    def add(ln, code, val, s):
        ex = strip_markup(s)[:60].replace('\t', ' ')
        rows.append((ln, sec(ln), code, val, ex))

    for ln, s in body:
        plain = strip_markup(s)
        n = len(plain)
        if n > long_th:
            add(ln, 'LONG', n, s)
        ws = eojeols(s)
        adn = sum(1 for w_ in ws[:-1] if ADN_END.search(re.sub(r'[^가-힣]', '', w_)))
        if adn >= a.adn:
            add(ln, 'ADN', adn, s)
        p = len(PRON.findall(plain))
        if p >= a.pron:
            add(ln, 'PRON', p, s)
        run = best = 0
        for w_ in ws:
            if re.sub(r'[^가-힣]', '', w_).endswith('의') and len(w_) > 1:
                run += 1
                best = max(best, run)
            else:
                run = 0
        if best >= 3:
            add(ln, 'UI', best, s)
        for pat, rx in tlx_rx:
            if rx.search(plain):
                add(ln, 'TLX', pat, s)
        e = ending_of(s)
        if e == other:
            add(ln, 'END', e, s)
        fp = len(FOREIGN_PAREN.findall(s))
        if fp >= a.paren:
            add(ln, 'PAREN', fp, s)
        for i in range(1, len(ws)):
            if ws[i] == ws[i - 1] and re.search(r'[가-힣]', ws[i]) and len(ws[i]) > 1:
                add(ln, 'REP', ws[i], s)
                break

    # 문단(= MD 한 줄) 단위 검사: 인용·괄호 짝, 띄어쓰기 누락
    for i, raw in enumerate(lines):
        if kinds[i] not in ('body', 'footnote'):
            continue
        ln = i + 1
        t = re.sub(r'\[\^[^\]]+\]', '', raw)          # 각주 표지
        t = re.sub(r'`[^`]*`', '', t)                  # 코드
        bad = []
        if t.count('"') % 2:
            bad.append('곧은" 홀수')
        if t.count('“') != t.count('”'):
            bad.append('“” 불균형')
        # 차례·목록 머리의 'a)' '1)'는 짝이 없는 게 정상이다 (01 차례 50여 건 오탐)
        t_p = re.sub(r'^\s*(?:[-*+]\s+)?(?:\*\*)?[0-9A-Za-z가-하α-ω]{1,3}\)', '', t)
        if t_p.count('(') != t_p.count(')'):
            bad.append('() 불균형')
        # 짝수여도 닫는 표가 늦게 붙으면 서술이 인용 안으로 들어간다: 긴 인용 구간을 본다
        qs = [m.start() for m in re.finditer('"', t)]
        for a_, b_ in zip(qs[0::2], qs[1::2]):
            if b_ - a_ > QUOTE_SPAN:
                bad.append(f'인용 {b_ - a_}자@{a_}')
        if bad:
            add(ln, 'QUOTE', '/'.join(bad), raw)
        for m in DUP_RX.finditer(strip_markup(t)):
            add(ln, 'DUP', m.group(1), m.group(0))
        # 예고형('다음 …다')에 본말이 띄어쓰기 없이 붙음: 「다음에 따라 분리된다그 차이들의」 (13 L2280+, L2401, L2405+, L2490+)
        if a.bracket_break and kinds[i] == 'body':
            for m in GLUED_PREVIEW.finditer(strip_markup(t)):
                add(ln, 'DUP', '예고형 붙음', m.group(0))
            for m in GLUED_PREVIEW_SP.finditer(strip_markup(t)):
                add(ln, 'DUP', '예고형 붙음(띄어 씀)', m.group(0)[:80])
        hits = [m.group(0) for m in GLUE_SPACE.finditer(t)]
        if hits:
            add(ln, 'SPACE', ','.join(hits[:5]), t)
        # 문장 안 이중 공백: 원문 쪽 표지 [N]을 지우고 공백만 남긴 흔적 (07: 강의 본문 149곳, 다른 22책 합계 2)
        if kinds[i] == 'body' and not raw.lstrip().startswith('|') and not re.search(r'[─│┌└├┐┘]', raw):
            dbl = [m.start() for m in re.finditer(r'[^\s|]  (?=[^\s|])', raw)]  # raw: 각주 표지를 지운 t에서는 가짜 이중 공백이 생긴다
            if dbl:
                add(ln, 'DBL', len(dbl), raw[max(0, dbl[0] - 15):dbl[0] + 17])

    # 문단 경계에서 끊긴 문장: 앞 본문 문단이 예고형('다음과 같이 …다.')으로 끝나거나,
    # 다음 본문 문단이 여는 괄호로 시작함 (13: 기존판 쪽 경계 HTML 주석에서 반복)
    prev = None
    for i, raw in enumerate(lines):
        if kinds[i] != 'body':
            continue
        t = strip_markup(raw).strip()
        if not t or t.startswith('```') or re.search(r'[─│┌└]', t):
            continue
        if prev is not None:
            pt = prev[1]
            why = None
            if re.search(r'다음과 같[이은][^.?!]{0,30}\.$', pt[-60:]):
                why = '앞 문단 예고형 끝'
            elif t.startswith('(') and not t.startswith('(『'):
                why = '괄호로 시작'
            # 끊긴 문장을 번역자 보충 대괄호로 메운 흔적 (13 L1541·L1545, L1668·L1672)
            # 보충은 띄어 쓴 여러 어절이다: 「정신[마음]」 같은 한 낱말 병기와 [링크](…)는 뺀다
            elif a.bracket_break and re.match(r'[^\[]{0,15}\[[^\]^]*\s[^\]]*\](?!\()', t):
                why = '대괄호 보충으로 시작'
            elif a.bracket_break and re.search(r'\[[^\]^]*\s[^\]]*\](?!\()[^\[\]]{0,40}$', pt):
                why = '앞 문단 끝 대괄호 보충'
            # 영역 쪽 번호에 갈린 낱말의 뒤 조각이 독립 문장으로 남음: 「사물은 실존한다.」「타자[의 편].」 (13 L1978, L2018)
            elif a.bracket_break and re.match(r'[^.?!(\[「`"“]{1,14}[.?!]\s+\S', t):
                why = '짧은 첫 문장(쪽 넘김 조각 후보)'
            if why:
                add(i + 1, 'BREAK', why, raw)
        prev = (i + 1, t)

    # 일괄 치환 뒤 조사 받침 불일치 (07 이성주의은 18곳, 03 주관는 11곳)
    if a.josa:
        for w in [x.strip() for x in a.josa.split(',') if x.strip()]:
            last = ord(w[-1]) - 0xAC00
            if not 0 <= last < 11172:
                continue
            jong = last % 28
            if jong == 0:
                wrong = ['이라는', '이라고', '으로서', '으로써', '으로', '은', '을', '과', '과의', '이']  # 이다·이며는 뒤 글자 때문에 안 걸린다
            else:
                wrong = ['라는', '라고', '로서', '로써', '는', '가', '를', '와', '와의', '야']  # 와의: 24 무전제성와의
                if jong != 8:  # ㄹ 받침은 「로」가 맞다
                    wrong.append('로')
            rx = re.compile(re.escape(w) + '(' + '|'.join(wrong) + r')(?![가-힣])')
            for i, raw in enumerate(lines):
                for m in rx.finditer(raw):
                    add(i + 1, 'JOSA', m.group(0), raw[max(0, m.start() - 15):m.end() + 10])

    # 차례 항목과 본문 제목의 글자 불일치 (03: 차례를 먼저 옮기고 본문 제목만 다듬은 흔적)
    if a.toc:
        t0, t1 = (int(x) for x in a.toc.split('-'))

        def tnorm(x):
            if x.lstrip().startswith('|'):  # 표 차례(07): 첫 칸이 항목
                x = x.strip().strip('|').split('|')[0]
            x = x.replace('　', ' ')
            x = re.sub(r'^[#\s*\-]+|\*+', '', x)
            x = re.sub(r'\s*[—–-]\s*[\dxivlc]+\s*$', '', x)
            return re.sub(r'\s+', ' ', x).strip()
        heads = {tnorm(l) for j, l in enumerate(lines) if j >= t1 and l.startswith('#')}
        for j in range(t0 - 1, min(t1, len(lines))):
            l = lines[j]
            if l.startswith('#') or not re.search(r'[가-힣]', l):
                continue
            t = tnorm(l)
            # 본문 제목에 번호 머리(제1강 등)가 더 붙은 경우는 같은 것으로 본다(07)
            if t and t not in heads and not any(h.endswith(' ' + t) for h in heads):
                add(j + 1, 'TOC', '본문 제목에 없음', l)

    with open(a.out, 'w', encoding='utf-8') as o:
        o.write('줄\t절\t신호\t값\t발췌\n')
        for r in rows:
            o.write('\t'.join(map(str, r)) + '\n')

    codes = ['LONG', 'ADN', 'PRON', 'UI', 'TLX', 'END', 'PAREN', 'REP', 'QUOTE', 'SPACE', 'BREAK', 'DUP', 'DBL', 'JOSA', 'TOC']
    tot = collections.Counter(r[2] for r in rows)
    sys.stderr.write(f'계열 {style}, 본문 문장 {len(body)}, 신호 {len(rows)} {dict(tot)} → {a.out}\n')
    if a.summary:
        chs = chapters(lines, a.level)
        W = [f'# 신호 요약: {os.path.basename(a.md)}', '',
             f'- 본문 계열: {style} / 긴 문장 임계: {long_th}자 / 본문 문장 {len(body)}', '',
             '## 장별 밀도 (본문 1000문장당)', '',
             '| 시작줄 | 장 | 문장 | ' + ' | '.join(codes) + ' |',
             '|---:|---|---:|' + '---:|' * len(codes)]
        for st, en, title in chs:
            ns = sum(1 for l, _ in body if st <= l <= en)
            if ns < 20:
                continue
            cc = collections.Counter(r[2] for r in rows if st <= r[0] <= en)
            W.append(f'| {st} | {title[:30]} | {ns} | ' + ' | '.join(str(cc[k] * 1000 // ns) for k in codes) + ' |')
        W += ['', '## 번역투 표현별 빈도', '', '| 표현 | 빈도 |', '|---|---:|']
        tl = collections.Counter(r[3] for r in rows if r[2] == 'TLX')
        for k, v in tl.most_common():
            W.append(f'| `{k}` | {v} |')
        with open(a.summary, 'w', encoding='utf-8') as o:
            o.write('\n'.join(W) + '\n')


if __name__ == '__main__':
    main()
