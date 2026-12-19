"""번역 검토 스크립트 공용 함수.

번역 MD를 줄 단위로 읽어 본문/제목/각주/표/인용 블록을 구분하고,
문장 단위로 쪼갠다. 모든 위치는 1부터 시작하는 줄 번호로 다룬다.
"""
import re
import sys

# Windows 콘솔(cp949)에서도 한글 출력이 깨지지 않게 한다
for _st in (sys.stdout, sys.stderr):
    try:
        _st.reconfigure(encoding="utf-8")
    except Exception:
        pass

HANGUL = re.compile(r'[가-힣]')
HEADING = re.compile(r'^(#{1,6})\s+(.*)$')
FOOTNOTE_DEF = re.compile(r'^\[\^[^\]]+\]:')
TABLE = re.compile(r'^\s*\|')
HTML_ONLY = re.compile(r'^\s*<[^>]+>\s*$')
# 문장 끝: 한글 종결 뒤 . ? ! (닫는 따옴표·괄호·각주 표지가 붙을 수 있음)
SENT_END = re.compile(r'(?<=[가-힣])[.?!](?:[’”"\')\]」』〕]*)(?:\[\^[^\]]+\])*(?=\s|$)')


def read_lines(path):
    with open(path, encoding='utf-8') as f:
        text = f.read()
    if text.startswith('﻿'):
        text = text[1:]
    return text.split('\n')


def classify(lines):
    """각 줄의 종류를 돌려준다: heading, footnote, table, quote, html, blank, yaml, body"""
    kinds = []
    in_yaml = False
    in_fn = False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if i == 0 and s == '---':
            in_yaml = True
            kinds.append('yaml')
            continue
        if in_yaml:
            kinds.append('yaml')
            if s == '---':
                in_yaml = False
            continue
        if not s:
            kinds.append('blank')
            in_fn = False
            continue
        if HEADING.match(ln):
            kinds.append('heading'); in_fn = False
        elif FOOTNOTE_DEF.match(s):
            kinds.append('footnote'); in_fn = True
        elif in_fn and ln.startswith(('    ', '\t')):
            kinds.append('footnote')
        elif TABLE.match(ln):
            kinds.append('table')
        elif s.startswith('>'):
            kinds.append('quote')
        elif HTML_ONLY.match(s):
            kinds.append('html')
        else:
            kinds.append('body'); in_fn = False
    return kinds


def headings(lines):
    """[(줄번호, 수준, 제목)]"""
    out = []
    kinds = classify(lines)
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k == 'heading':
            m = HEADING.match(ln)
            out.append((i + 1, len(m.group(1)), m.group(2).strip()))
    return out


def section_index(lines, max_level=3):
    """줄 번호 → 가장 가까운 상위 제목 경로 문자열을 구하는 함수를 돌려준다."""
    hs = [h for h in headings(lines) if h[1] <= max_level]
    starts = [h[0] for h in hs]
    import bisect

    def lookup(lineno):
        j = bisect.bisect_right(starts, lineno) - 1
        if j < 0:
            return ''
        path = {}
        for k in range(0, j + 1):
            lv = hs[k][1]
            path[lv] = hs[k][2]
            for deeper in [x for x in path if x > lv]:
                del path[deeper]
        return ' > '.join(path[l] for l in sorted(path))
    return lookup


def chapters(lines, level='auto'):
    """수준 level 이하 제목으로 책을 나눈다. [(시작줄, 끝줄, 제목)]
    level='auto'면 장이 4개 이상 나오는 가장 얕은 수준을 고른다."""
    allh = headings(lines)
    if level == 'auto':
        level = 6
        for lv in range(1, 7):
            if len([h for h in allh if h[1] <= lv]) >= 4:
                level = lv
                break
    hs = [h for h in allh if h[1] <= int(level)]
    out = []
    for n, h in enumerate(hs):
        end = hs[n + 1][0] - 1 if n + 1 < len(hs) else len(lines)
        out.append((h[0], end, h[2]))
    if hs and hs[0][0] > 1:
        out.insert(0, (1, hs[0][0] - 1, '(머리말 앞)'))
    if not hs:
        out = [(1, len(lines), '(전체)')]
    return out


def sentences(lines, kinds=None, include=('body',)):
    """(줄번호, 문장) 목록. 한 줄(=MD 문단) 안에서만 문장을 나눈다."""
    if kinds is None:
        kinds = classify(lines)
    out = []
    for i, (ln, k) in enumerate(zip(lines, kinds)):
        if k not in include:
            continue
        text = ln.strip()
        if k == 'quote':
            text = text.lstrip('> ').strip()
        if k == 'footnote':
            text = FOOTNOTE_DEF.sub('', text).strip()
        if not HANGUL.search(text):
            continue
        pos = 0
        for m in SENT_END.finditer(text):
            seg = text[pos:m.end()].strip()
            if HANGUL.search(seg):
                out.append((i + 1, seg))
            pos = m.end()
        tail = text[pos:].strip()
        if tail and len(HANGUL.findall(tail)) >= 5:
            out.append((i + 1, tail))
    return out


def _hapsyo(s):
    """'-니다/-니까' 앞 음절이 '습'이거나 ㅂ 받침이면 합쇼체다 ('아니다'는 제외)."""
    m = re.search(r'([가-힣])니[다까]$', s)
    if not m:
        return False
    ch = m.group(1)
    if ch in '습읍':
        return True
    return (ord(ch) - 0xAC00) % 28 == 17  # 종성 ㅂ


def ending_of(sent):
    """문장 종결 계열: 다 / 습니다 / 요 / 물음 / 기타"""
    s = re.sub(r'(?:\[\^[^\]]+\])+$', '', sent.strip())
    s = re.sub(r'[’”"\')\]」』〕]+$', '', s)
    s = s.rstrip('.?!')
    s = re.sub(r'(?:\[\^[^\]]+\])+$', '', s)
    if re.search(r'(니다|니까)$', s) and _hapsyo(s):
        return '습니다'
    if re.search(r'요$', s):
        return '요'
    if re.search(r'다$', s):
        return '다'
    if re.search(r'(가|까|냐|나)$', s) and sent.rstrip().endswith('?'):
        return '물음'
    return '기타'


def strip_markup(s):
    s = re.sub(r'\[\^[^\]]+\]', '', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('**', '').replace('*', '')
    return s
