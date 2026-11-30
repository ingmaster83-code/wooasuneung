# -*- coding: utf-8 -*-
"""우아수능 정적 사이트 생성기.
입력: data/exams.json(parse_data.py), data/raw/hist/apply·regist (응시·접수 현황)
출력: _site/ (수능·모평 등급컷, 과목별 추이, 성적 계산기, 응시현황, 성적표 읽기, sitemap)
등급컷 = 평가원이 공개하는 '등급 구분 표준점수'(국어·수학·탐구) / 절대평가 과목(영어·한국사)은 등급 구분 원점수."""
import csv, glob, io, json, re, shutil, sys
from datetime import datetime, timedelta, timezone

from common import *  # noqa

sys.stdout.reconfigure(encoding="utf-8")
TODAY = (datetime.now(timezone.utc) + timedelta(hours=9)).date()
E = json.load(open(ROOT / "data" / "exams.json", encoding="utf-8"))
AREAS = ["국어", "수학", "영어", "한국사", "사회탐구", "과학탐구", "직업탐구", "제2외국어/한문"]
TYPE_ORDER = {"수능": 0, "9월": 1, "6월": 2}
RATIO = [4, 7, 12, 17, 20, 17, 12, 7, 4]


# ── 기본 도우미 ───────────────────────────────────────────────
def fi(n):
    return "{:,}".format(int(n)) if n is not None else "-"


def fp(x, d=2):
    return ("%." + str(d) + "f") % x if x is not None else "-"


def fs(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def label(k):
    y = E[k]["y"]
    t = E[k]["t"]
    return "%d학년도 수능" % y if t == "수능" else "%d학년도 %s 모의평가" % (y, t)


def short_label(k):
    y = E[k]["y"]
    t = E[k]["t"]
    return "%d 수능" % y if t == "수능" else "%d %s 모평" % (y, t)


def sslug(s):
    return s.replace(" ", "-")


def epath(k):
    return "/exam/%s/" % k if E[k]["t"] == "수능" else "/mock/%s/" % k


def spath(k, s):
    return epath(k) + sslug(s) + "/"


def keys_sorted(filter_fn=None):
    ks = [k for k in E if (filter_fn is None or filter_fn(k))]
    return sorted(ks, key=lambda k: (-E[k]["y"], TYPE_ORDER[E[k]["t"]]))


def subjects_of(k):
    S = E[k]["subjects"]
    return sorted(S, key=lambda s: (AREAS.index(S[s]["area"]), s))


def cut(k, s, g=1):
    for r in E[k]["subjects"][s]["grades"]:
        if r[0] == g:
            return r
    return None


def dist_stats(d):
    """도수분포 → (N, 최고점, 최고점 인원, 평균, 표준편차, 남, 여, [(점수, 남, 여)] 오름차순)"""
    arr = sorted(((float(s), v[0], v[1]) for s, v in d.items()), key=lambda x: x[0])
    N = sum(m + f for _, m, f in arr)
    if not N:
        return None
    mean = sum(s * (m + f) for s, m, f in arr) / N
    sd = (sum((s - mean) ** 2 * (m + f) for s, m, f in arr) / N) ** 0.5
    top = arr[-1]
    return dict(N=N, max=top[0], maxn=top[1] + top[2], mean=mean, sd=sd, men=sum(m for _, m, f in arr), women=sum(f for _, m, f in arr), arr=arr)


def pct_rows(st, limit=40):
    """상위 점수부터: 점수, 인원, 남, 여, 상위 누적(%), 추정 백분위(해당 점수 이하 누적 %)"""
    arr = st["arr"]
    N = st["N"]
    cum_le = {}
    c = 0
    for s, m, f in arr:
        c += m + f
        cum_le[s] = c
    rows = []
    for s, m, f in reversed(arr):
        le = cum_le[s]
        ge = N - (le - (m + f))
        rows.append((s, m + f, m, f, ge * 100.0 / N, le * 100.0 / N))
        if len(rows) >= limit:
            break
    return rows


# ── SVG ──────────────────────────────────────────────────────
def svg_hist(st, cuts, w=720, h=230):
    arr = st["arr"]
    xs = [s for s, _, _ in arr]
    lo, hi = min(xs), max(xs)
    span = max(hi - lo, 1)
    mx = max(m + f for _, m, f in arr)
    pl, pr, pt, pb = 40, 10, 14, 30
    bw = max((w - pl - pr) / (span + 1), 1.2)

    def X(s): return pl + (s - lo) / span * (w - pl - pr - bw) + bw / 2

    bars = "".join('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="var(--primary)" opacity=".75"/>' % (
        X(s) - bw / 2, pt + (h - pt - pb) * (1 - (m + f) / mx), bw * .9, (h - pt - pb) * (m + f) / mx) for s, m, f in arr)
    lines = ""
    for g, sc in cuts:
        if lo <= sc <= hi:
            lines += '<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#DC2626" stroke-dasharray="4 3" stroke-width="1"/><text x="%.1f" y="%d" font-size="10" fill="#DC2626" text-anchor="middle">%d등급</text>' % (
                X(sc), X(sc), pt, h - pb, X(sc), pt + 10 + (g % 2) * 11, g)
    ticks = "".join('<text x="%.1f" y="%d" font-size="10" fill="#6B7280" text-anchor="middle">%d</text>' % (X(s), h - 12, s)
                    for s in range(int(lo) // 10 * 10 + 10, int(hi) + 1, 10 if span > 40 else 5) if lo <= s <= hi)
    return ('<svg class="spark" viewBox="0 0 %d %d" role="img" aria-label="표준점수 분포 그래프"><line x1="%d" x2="%d" y1="%d" y2="%d" stroke="#D1D5DB"/>%s%s%s'
            '<text x="6" y="%d" font-size="10" fill="#6B7280">%s명</text></svg>') % (w, h, pl, w - pr, h - pb, h - pb, bars, lines, ticks, pt + 8, fi(mx))


def svg_lines(series, labels, w=720, h=240, unit=""):
    """series: [(이름, 색, [값 or None, ...])] (labels 길이와 같음)"""
    vals = [v for _, _, vs in series for v in vs if v is not None]
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * .15, 1)
    lo, hi = lo - pad, hi + pad
    pl, pr, pt, pb = 40, 12, 16, 28
    n = len(labels)

    def X(i): return pl + (w - pl - pr) * (i / max(n - 1, 1))
    def Y(v): return pt + (h - pt - pb) * (1 - (v - lo) / (hi - lo))

    out = ""
    for i, lb in enumerate(labels):
        if n <= 16 or i % 2 == 0:
            out += '<text x="%.1f" y="%d" font-size="10" fill="#6B7280" text-anchor="middle">%s</text>' % (X(i), h - 10, lb)
    for t in range(5):
        v = lo + (hi - lo) * t / 4
        out += '<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#F3F4F6"/><text x="4" y="%.1f" font-size="10" fill="#9CA3AF">%d</text>' % (pl, w - pr, Y(v), Y(v), Y(v) + 3, round(v))
    leg = ""
    for si, (name, col, vs) in enumerate(series):
        pts = [(X(i), Y(v), v) for i, v in enumerate(vs) if v is not None]
        if len(pts) > 1:
            out += '<polyline fill="none" stroke="%s" stroke-width="2" points="%s"/>' % (col, " ".join("%.1f,%.1f" % (x, y) for x, y, _ in pts))
        for x, y, v in pts:
            out += '<circle cx="%.1f" cy="%.1f" r="3" fill="%s"><title>%s%s</title></circle>' % (x, y, col, fs(v), unit)
        leg += '<text x="%d" y="%d" font-size="11" fill="%s">● %s</text>' % (pl + si * 150, 12, col, esc(name))
    return '<svg class="spark" viewBox="0 0 %d %d" role="img" aria-label="연도별 추이 그래프">%s%s</svg>' % (w, h, leg, out)


# ── 응시·접수 현황 ───────────────────────────────────────────
def read_csv(pattern):
    fs_ = sorted(glob.glob(str(ROOT / "data" / "raw" / "hist" / pattern)))
    if not fs_:
        return []
    b = open(fs_[-1], "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            t = b.decode(enc)
            break
        except Exception:
            t = ""
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(t))][1:]


def num(s):
    try:
        return int(re.sub(r"[,\s]", "", s))
    except Exception:
        return None


def load_stats():
    ap = {}
    for r in read_csv("apply/*(1994*"):
        if len(r) >= 5 and r[0].isdigit():
            ap[int(r[0])] = dict(date=r[1], apply=num(r[2]), took=num(r[3]), rate=float(r[4]) if re.match(r"^[\d.]+$", r[4]) else None)
    rg = {}
    for r in read_csv("regist/*(1994*"):
        if len(r) >= 12 and r[0].isdigit():
            rg[int(r[0])] = dict(total=num(r[3]), men=num(r[4]), women=num(r[5]), cur=num(r[9]), grad=num(r[10]), etc=num(r[11]))
    return ap, rg


AP, RG = load_stats()


def year_stat_html(y):
    a, g = AP.get(y), RG.get(y)
    if not a and not g:
        return "", ""
    bits = []
    if a:
        bits += [("지원 인원", fi(a["apply"]) + "명"), ("응시 인원", fi(a["took"]) + "명")]
        if a["rate"]:
            bits.append(("응시율", fp(a["rate"], 1) + "%"))
    if g and g["total"] and g["grad"] is not None:
        bits.append(("졸업생 비율", fp(g["grad"] * 100.0 / g["total"], 1) + "%"))
    html_ = '<div class="stat-row">%s</div>' % "".join('<div class="stat"><small>%s</small><b>%s</b></div>' % (a_, b_) for a_, b_ in bits)
    txt = ""
    if a:
        txt = "%d학년도 수능 지원자는 %s명, 응시자는 %s명입니다." % (y, fi(a["apply"]), fi(a["took"]))
        if g and g["total"] and g["grad"] is not None:
            txt += " 접수자 중 졸업생(재수생 등)은 %s명(%s%%)입니다." % (fi(g["grad"]), fp(g["grad"] * 100.0 / g["total"], 1))
    return html_, txt


# ── 표 만들기 ────────────────────────────────────────────────
def grade_table(k, s, cum=True):
    sd = E[k]["subjects"][s]
    unit = "구분 원점수" if sd["abs"] else "구분 표준점수"
    rows, c = "", 0.0
    for g, sc, n, pct in sd["grades"]:
        c += pct or 0
        rows += '<tr><td><b>%d등급</b></td><td class="num">%s점</td><td class="num">%s명</td><td class="num">%s%%</td>%s</tr>' % (
            g, fs(sc), fi(n), fp(pct), '<td class="num">%s%%</td>' % fp(c) if cum else "")
    return '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>등급</th><th class="num">%s</th><th class="num">인원</th><th class="num">비율</th>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        unit, '<th class="num">누적 비율</th>' if cum else "", rows)


def nb(k, s):
    """같은 과목의 이전·다음 시험 링크"""
    same = [x for x in keys_sorted(lambda z: E[z]["t"] == E[k]["t"] and s in E[z]["subjects"])]
    i = same.index(k)
    out = []
    if i + 1 < len(same):
        out.append('<a class="btn" href="%s">← %s</a>' % (q(spath(same[i + 1], s)), short_label(same[i + 1])))
    if i > 0:
        out.append('<a class="btn" href="%s">%s →</a>' % (q(spath(same[i - 1], s)), short_label(same[i - 1])))
    return '<div class="nav-row">%s</div>' % "".join(out) if out else ""


def tbl_sub_cuts(k, area):
    """영역 한 개의 과목별 1~8등급 구분점수 표"""
    subs = [s for s in subjects_of(k) if E[k]["subjects"][s]["area"] == area]
    if not subs:
        return ""
    absu = any(E[k]["subjects"][s]["abs"] for s in subs)
    head = "".join("<th class=\"num\">%d등급</th>" % g for g in range(1, 9))
    body = ""
    for s in subs:
        sd = E[k]["subjects"][s]
        cs = {r[0]: r[1] for r in sd["grades"]}
        st = dist_stats(sd["dist"]) if sd["dist"] else None
        body += '<tr><td><a href="%s">%s</a></td>%s<td class="num">%s</td></tr>' % (
            q(spath(k, s)), esc(s), "".join('<td class="num">%s</td>' % (fs(cs[g]) if g in cs else "-") for g in range(1, 9)),
            fs(st["max"]) if st else "-")
    unit = "원점수 기준(절대평가)" if absu else "표준점수 기준"
    return '<h2 class="group-title">%s 등급컷 <small>%s</small></h2><div class="tbl-wrap"><table class="tbl"><thead><tr><th>과목</th>%s<th class="num">최고점</th></tr></thead><tbody>%s</tbody></table></div>' % (
        esc(area), unit, head, body)


# ── 페이지: 시험(연도) ───────────────────────────────────────
def head_cuts(k):
    """국어·수학(첫 과목) 1등급 구분점수 요약 문장 조각"""
    S = E[k]["subjects"]
    parts = []
    for ar in ("국어", "수학"):
        for s in subjects_of(k):
            if S[s]["area"] == ar:
                c = cut(k, s, 1)
                if c:
                    parts.append((s, c))
    return parts


def build_exam(k):
    d = E[k]
    S = d["subjects"]
    lab = label(k)
    y = d["y"]
    hc = head_cuts(k)
    short = " · ".join("%s %s점" % (s, fs(c[1])) for s, c in hc[:2])
    title = "%s 등급컷 — %s (등급 구분 표준점수)" % (lab, short) if short else "%s 등급컷" % lab
    en = S.get("영어")
    eng_bit = ""
    if en and en["abs"]:
        c = en["grades"][0]
        eng_bit = " 영어 1등급 %s%%(%s점 이상)." % (fp(c[3]), fs(c[1]))
    desc = "%s 등급컷 정리. %s 1등급 구분 표준점수.%s 과목별 1~8등급 구분점수와 표준점수 최고점을 평가원 공식 자료로 확인하세요." % (
        lab, ", ".join("%s %s점(상위 %s%%)" % (s, fs(c[1]), fp(c[3])) for s, c in hc[:3]), eng_bit)
    stat_html, stat_txt = year_stat_html(y) if d["t"] == "수능" else ("", "")
    stats = []
    for s, c in hc[:2]:
        st = dist_stats(S[s]["dist"]) if S[s]["dist"] else None
        stats.append('<div class="stat"><small>%s 1등급컷</small><b>%s점</b></div>' % (esc(s), fs(c[1])))
        if st:
            stats.append('<div class="stat"><small>%s 최고점</small><b>%s점</b></div>' % (esc(s), fs(st["max"])))
    if en and en["abs"]:
        stats.append('<div class="stat"><small>영어 1등급 비율</small><b>%s%%</b></div>' % fp(en["grades"][0][3]))
    body = ['<div class="page-head"><h1>%s 등급컷</h1><p>등급 구분 표준점수·절대평가 구분 원점수 · 평가원 공식 자료</p></div>' % lab,
            '<div class="stat-row">%s</div>' % "".join(stats), ad(),
            '<p class="lead">%s의 과목별 등급컷입니다. 국어·수학·탐구는 평가원이 공개하는 <b>등급 구분 표준점수</b>(이 점수 이상이면 해당 등급)이고, 영어·한국사처럼 절대평가 과목은 <b>등급 구분 원점수</b>입니다. %s</p>' % (
                lab, ("국어 1등급 구분 표준점수는 %s점으로 상위 %s%%(%s명)입니다." % (fs(hc[0][1][1]), fp(hc[0][1][3]), fi(hc[0][1][2]))) if hc else ""),
            stat_html]
    if stat_txt:
        body.append('<p class="lead">%s</p>' % stat_txt)
    for ar in AREAS:
        body.append(tbl_sub_cuts(k, ar))
    body.append('<div class="note-box">원점수 기준 "등급컷"(예: 국어 1등급 원점수 컷)은 평가원이 공식 발표하지 않으며, 입시기관이 가채점 데이터로 내는 추정치입니다. 이 페이지는 평가원이 공개한 등급 구분 점수만 담았습니다.</div>')
    # 같은 학년도의 다른 시험·인접 연도
    sib = [x for x in keys_sorted(lambda z: E[z]["y"] == y and z != k)]
    others = [x for x in keys_sorted(lambda z: E[z]["t"] == d["t"])]
    i = others.index(k)
    nav = []
    if i + 1 < len(others):
        nav.append('<a class="btn" href="%s">← %s</a>' % (q(epath(others[i + 1])), label(others[i + 1])))
    if i > 0:
        nav.append('<a class="btn" href="%s">%s →</a>' % (q(epath(others[i - 1])), label(others[i - 1])))
    body.append('<div class="nav-row">%s</div>' % "".join(nav))
    if sib:
        body.append('<h2 class="group-title">같은 학년도 다른 시험</h2><div class="chips">%s</div>' % "".join('<a class="chip" href="%s">%s</a>' % (q(epath(x)), label(x)) for x in sib))
    faq = []
    if hc:
        s0, c0 = hc[0]
        faq.append(("%s 국어 1등급컷은 몇 점인가요?" % lab if s0.startswith("국어") else "%s 1등급컷은 몇 점인가요?" % lab,
                    "%s %s 1등급 구분 표준점수는 %s점입니다. 이 점수 이상이 1등급이며 응시자의 %s%%(%s명)에 해당합니다." % (lab, s0, fs(c0[1]), fp(c0[3]), fi(c0[2]))))
    if len(hc) > 1:
        s1, c1 = hc[-1]
        faq.append(("%s %s 1등급컷은요?" % (lab, s1), "%s %s 1등급 구분 표준점수는 %s점(상위 %s%%, %s명)입니다." % (lab, s1, fs(c1[1]), fp(c1[3]), fi(c1[2]))))
    faq.append(("등급컷은 어떤 점수 기준인가요?", "국어·수학·탐구는 표준점수 기준의 등급 구분 점수이고, 영어·한국사는 절대평가라 원점수 기준입니다. 평가원이 성적 발표 때 공개하는 공식 자료입니다."))
    crumbs = [("홈", "/"), ("수능 등급컷" if d["t"] == "수능" else "모의평가", "/exam/" if d["t"] == "수능" else "/mock/"), (lab, epath(k))]
    write(epath(k), layout(epath(k), title, desc, "\n".join(body), faq, crumbs), "0.8")


# ── 페이지: 시험×과목 ────────────────────────────────────────
def trend_names():
    out = set()
    for s in {s for k in E for s in E[k]["subjects"]}:
        if sum(1 for k in E if E[k]["t"] == "수능" and s in E[k]["subjects"]) >= 2:
            out.add(s)
    return out


TREND = trend_names()


def build_subject_exam(k, s):
    sd = E[k]["subjects"][s]
    lab = label(k)
    st = dist_stats(sd["dist"]) if sd["dist"] else None
    c1 = cut(k, s, 1)
    c2 = cut(k, s, 2)
    c3 = cut(k, s, 3)
    unit = "원점수" if sd["abs"] else "표준점수"
    if sd["abs"]:
        title = "%s %s 등급컷 — 1등급 %s점 이상(%s%%), 절대평가" % (lab, s, fs(c1[1]), fp(c1[3]))
        desc = "%s %s 등급컷(절대평가 원점수 기준): 1등급 %s점 이상 %s%%(%s명), 2등급 %s점, 3등급 %s점. 등급별 인원과 비율을 평가원 공식 자료로 확인하세요." % (
            lab, s, fs(c1[1]), fp(c1[3]), fi(c1[2]), fs(c2[1]) if c2 else "-", fs(c3[1]) if c3 else "-")
    else:
        top = ("표준점수 최고점 %s점(%s명)" % (fs(st["max"]), fi(st["maxn"]))) if st else ""
        title = "%s %s 등급컷 — 1등급 %s점%s" % (lab, s, fs(c1[1]), (", 최고점 %s점" % fs(st["max"])) if st else "")
        desc = "%s %s 등급 구분 표준점수: 1등급 %s점(상위 %s%%), 2등급 %s점, 3등급 %s점.%s 표준점수 분포와 추정 백분위까지 확인하세요." % (
            lab, s, fs(c1[1]), fp(c1[3]), fs(c2[1]) if c2 else "-", fs(c3[1]) if c3 else "-", (" " + top + ".") if top else "")
    stats = ['<div class="stat"><small>1등급 구분점수</small><b>%s점</b></div>' % fs(c1[1]),
             '<div class="stat"><small>1등급 비율</small><b>%s%%</b></div>' % fp(c1[3]),
             '<div class="stat"><small>1등급 인원</small><b>%s명</b></div>' % fi(c1[2])]
    if st:
        stats += ['<div class="stat"><small>%s 최고점</small><b>%s점</b></div>' % (unit, fs(st["max"])), '<div class="stat"><small>최고점 인원</small><b>%s명</b></div>' % fi(st["maxn"]),
                  '<div class="stat"><small>응시 인원(분포)</small><b>%s명</b></div>' % fi(st["N"])]
    body = ['<div class="page-head"><h1>%s %s 등급컷</h1><p>%s 기준 · 평가원 공식 자료</p></div>' % (lab, esc(s), "등급 구분 원점수(절대평가)" if sd["abs"] else "등급 구분 표준점수"),
            '<div class="stat-row">%s</div>' % "".join(stats), ad()]
    lead = "%s %s의 1등급 %s는 <b>%s점 이상</b>이며 응시자의 %s%%(%s명)입니다." % (lab, esc(s), "구분 원점수" if sd["abs"] else "구분 표준점수", fs(c1[1]), fp(c1[3]), fi(c1[2]))
    if c2 and c3:
        lead += " 2등급은 %s점, 3등급은 %s점 이상입니다." % (fs(c2[1]), fs(c3[1]))
    if st:
        lead += " 표준점수 최고점은 %s점(%s명)이고 평균은 %s점입니다." % (fs(st["max"]), fi(st["maxn"]), fp(st["mean"], 1))
    body.append('<p class="lead">%s</p>' % lead)
    body.append('<h2 class="group-title">%s 등급별 구분점수</h2>' % esc(s))
    body.append(grade_table(k, s))
    if st:
        cuts = [(g, sc) for g, sc, _, _ in sd["grades"]]
        body.append('<h2 class="group-title">표준점수 분포 <small>남녀 합계, 빨간 점선은 등급 경계</small></h2>' + svg_hist(st, cuts))
        rows = pct_rows(st, 40)
        tr = "".join('<tr><td class="num"><b>%s</b></td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s%%</td><td class="num">%s</td></tr>' % (
            fs(s_), fi(n), fi(m), fi(f), fp(top_, 2), fp(le, 1)) for s_, n, m, f, top_, le in rows)
        body.append('<h2 class="group-title">상위 표준점수 도수분포·추정 백분위</h2><div class="tbl-wrap"><table class="tbl"><thead><tr><th class="num">표준점수</th><th class="num">인원</th><th class="num">남</th><th class="num">여</th>'
                    '<th class="num">상위 누적</th><th class="num">추정 백분위</th></tr></thead><tbody>%s</tbody></table></div>' % tr)
        body.append('<div class="note-box">추정 백분위는 공개된 도수분포에서 "해당 표준점수 이하 누적 비율"로 계산한 참고값이며, 평가원 성적표의 백분위와 1점 안팎 차이가 날 수 있습니다. 내 점수는 <a href="/calculator/">성적 계산기</a>에서 확인하세요.</div>')
    else:
        body.append('<div class="note-box">%s은(는) 절대평가 과목이라 표준점수·백분위가 없고, 위 표의 구분 원점수 이상이면 해당 등급입니다.</div>' % esc(s))
    body.append(nb(k, s))
    trend_link = '<a class="btn" href="%s">%s 연도별 등급컷 추이 →</a> ' % (q("/subject/%s/" % sslug(s)), esc(s)) if s in TREND else ""
    body.append('<p style="margin:10px 0">%s<a class="btn" href="%s">%s 전체 과목 등급컷</a></p>' % (trend_link, q(epath(k)), lab))
    faq = [("%s %s 1등급컷은 몇 점인가요?" % (lab, s), "%s %s의 1등급 %s는 %s점입니다. 응시자의 %s%%(%s명)가 1등급입니다." % (lab, s, "구분 원점수" if sd["abs"] else "구분 표준점수", fs(c1[1]), fp(c1[3]), fi(c1[2])))]
    if st:
        faq.append(("%s %s 표준점수 최고점은요?" % (lab, s), "%s %s 표준점수 최고점은 %s점이고 해당 점수를 받은 응시자는 %s명입니다." % (lab, s, fs(st["max"]), fi(st["maxn"]))))
    faq.append(("등급컷과 원점수는 어떻게 다른가요?", "평가원은 표준점수 기준의 등급 구분 점수를 공개하며, 원점수 기준 등급컷은 입시기관의 추정치입니다. 영어·한국사는 절대평가라 원점수가 곧 기준입니다."))
    crumbs = [("홈", "/"), ("수능 등급컷" if E[k]["t"] == "수능" else "모의평가", "/exam/" if E[k]["t"] == "수능" else "/mock/"), (lab, epath(k)), (s, spath(k, s))]
    write(spath(k, s), layout(spath(k, s), title, desc, "\n".join(body), faq, crumbs), "0.7")


# ── 페이지: 과목별 추이 ──────────────────────────────────────
def build_trend(s):
    ks = [k for k in keys_sorted() if s in E[k]["subjects"]]
    suneung = [k for k in ks if E[k]["t"] == "수능"]
    if len(suneung) < 2:
        return False
    ys = sorted({E[k]["y"] for k in ks})
    by = {(E[k]["y"], E[k]["t"]): k for k in ks}
    absu = E[suneung[0]]["subjects"][s]["abs"]
    ser = []
    for t, col in (("수능", "#0F766E"), ("9월", "#2563EB"), ("6월", "#D97706")):
        vs = []
        for y in ys:
            k = by.get((y, t))
            c = cut(k, s, 1) if k else None
            vs.append(c[1] if c else None)
        ser.append(("%s 1등급컷" % ("수능" if t == "수능" else t + " 모평"), col, vs))
    mx = []
    for y in ys:
        k = by.get((y, "수능"))
        st = dist_stats(E[k]["subjects"][s]["dist"]) if k and E[k]["subjects"][s]["dist"] else None
        mx.append(st["max"] if st else None)
    has_max = any(v is not None for v in mx)
    rows = ""
    for y in reversed(ys):
        k = by.get((y, "수능"))
        c1 = cut(k, s, 1) if k else None
        c2 = cut(k, s, 2) if k else None
        km = by.get((y, "9월"))
        k6 = by.get((y, "6월"))
        rows += '<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
            ('<a href="%s">%d학년도</a>' % (q(spath(k, s)), y)) if k else "%d학년도" % y,
            fs(c1[1]) if c1 else "-", fs(c2[1]) if c2 else "-", fs(mx[ys.index(y)]) if mx[ys.index(y)] is not None else "-",
            ('<a href="%s">%s</a>' % (q(spath(km, s)), fs(cut(km, s, 1)[1]))) if km and cut(km, s, 1) else "-",
            ('<a href="%s">%s</a>' % (q(spath(k6, s)), fs(cut(k6, s, 1)[1]))) if k6 and cut(k6, s, 1) else "-")
    vals = [(E[k]["y"], cut(k, s, 1)[1]) for k in suneung if cut(k, s, 1)]
    hi = max(vals, key=lambda x: x[1])
    lo = min(vals, key=lambda x: x[1])
    unit = "원점수" if absu else "표준점수"
    title = "%s 연도별 등급컷 추이 — %d~%d학년도 수능 1등급 구분점수" % (s, ys[0], ys[-1])
    desc = "%s 수능 1등급 구분 %s 연도별 변화. %d학년도 %s점으로 가장 높고 %d학년도 %s점으로 가장 낮았습니다. 6월·9월 모의평가 1등급컷과 표준점수 최고점까지 한눈에 비교하세요." % (
        s, unit, hi[0], fs(hi[1]), lo[0], fs(lo[1]))
    body = ['<div class="page-head"><h1>%s 연도별 등급컷 추이</h1><p>수능·6월·9월 모의평가 1등급 구분점수 · %d~%d학년도</p></div>' % (esc(s), ys[0], ys[-1]), ad(),
            '<p class="lead">%s 수능 1등급 구분 %s는 %d학년도 <b>%s점</b>으로 가장 높았고 %d학년도 <b>%s점</b>으로 가장 낮았습니다. 같은 1등급이라도 시험 난이도에 따라 점수가 크게 달라집니다.</p>' % (
                esc(s), unit, hi[0], fs(hi[1]), lo[0], fs(lo[1])),
            svg_lines(ser + ([("표준점수 최고점", "#DC2626", mx)] if has_max else []), [str(y)[2:] for y in ys], unit="점"),
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>학년도</th><th class="num">수능 1등급</th><th class="num">수능 2등급</th><th class="num">수능 최고점</th><th class="num">9월 모평 1등급</th><th class="num">6월 모평 1등급</th></tr></thead><tbody>%s</tbody></table></div>' % rows,
            '<div class="note-box">표의 점수는 모두 평가원 공식 자료의 등급 구분 %s이며, 학년도마다 시험 난이도·응시 집단이 달라 단순 비교에는 한계가 있습니다.</div>' % unit]
    faq = [("%s 1등급컷은 해마다 얼마나 달라지나요?" % s, "최근 수능 기준 %d학년도 %s점에서 %d학년도 %s점까지 폭이 있습니다. 난이도에 따라 달라지므로 같은 학년도의 모의평가·수능을 함께 보세요." % (hi[0], fs(hi[1]), lo[0], fs(lo[1])))]
    crumbs = [("홈", "/"), ("과목별 추이", "/subject/"), (s, "/subject/%s/" % sslug(s))]
    write("/subject/%s/" % sslug(s), layout("/subject/%s/" % sslug(s), title, desc, "\n".join(body), faq, crumbs), "0.7")
    return True


# ── 허브·계산기·통계·안내 ───────────────────────────────────
def build_hubs():
    ks = keys_sorted(lambda k: E[k]["t"] == "수능")
    rows = ""
    for k in ks:
        hc = head_cuts(k)
        rows += '<tr><td><a href="%s">%s</a></td><td>%s</td></tr>' % (q(epath(k)), label(k), " · ".join("%s %s점" % (esc(s), fs(c[1])) for s, c in hc[:3]))
    body = ['<div class="page-head"><h1>수능 등급컷 (학년도별)</h1><p>국어·수학 1등급 구분 표준점수와 전 과목 등급컷</p></div>', ad(),
            '<p class="lead">평가원이 성적 발표 때 공개한 %d~%d학년도 수능의 과목별 등급 구분 점수입니다. 학년도를 선택하면 전 과목 1~8등급 구분점수와 표준점수 최고점을 볼 수 있습니다.</p>' % (E[ks[-1]]["y"], E[ks[0]]["y"]),
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>학년도</th><th>1등급 구분 표준점수</th></tr></thead><tbody>%s</tbody></table></div>' % rows]
    write("/exam/", layout("/exam/", "수능 등급컷 학년도별 정리 — %d~%d학년도 1등급 구분 표준점수" % (E[ks[-1]]["y"], E[ks[0]]["y"]),
                           "%d~%d학년도 수능 등급컷을 학년도별로 정리했습니다. 국어·수학 1등급 구분 표준점수와 전 과목 등급별 점수, 표준점수 최고점을 확인하세요." % (E[ks[-1]]["y"], E[ks[0]]["y"]),
                           "\n".join(body), None, [("홈", "/"), ("수능 등급컷", "/exam/")]), "0.8")
    mk = keys_sorted(lambda k: E[k]["t"] != "수능")
    rows = ""
    for k in mk:
        hc = head_cuts(k)
        rows += '<tr><td><a href="%s">%s</a></td><td>%s</td></tr>' % (q(epath(k)), label(k), " · ".join("%s %s점" % (esc(s), fs(c[1])) for s, c in hc[:3]))
    body = ['<div class="page-head"><h1>모의평가 등급컷 (6월·9월)</h1><p>평가원 6월·9월 모의평가 등급 구분 표준점수</p></div>', ad(),
            '<p class="lead">6월·9월 모의평가의 공식 등급 구분 점수입니다. 수능 직전 위치를 가늠할 때 같은 학년도 수능 등급컷과 비교해 보세요.</p>',
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>시험</th><th>1등급 구분 표준점수</th></tr></thead><tbody>%s</tbody></table></div>' % rows]
    write("/mock/", layout("/mock/", "6월·9월 모의평가 등급컷 — %d~%d학년도 1등급 구분 표준점수" % (E[mk[-1]]["y"], E[mk[0]]["y"]),
                           "평가원 6월·9월 모의평가 등급컷을 학년도별로 정리했습니다. 국어·수학 1등급 구분 표준점수와 과목별 등급 점수를 확인하세요.", "\n".join(body), None,
                           [("홈", "/"), ("모의평가", "/mock/")]), "0.7")


def build_calc():
    data_dir = OUT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    meta = []
    for k in keys_sorted():
        subs = {}
        for s in subjects_of(k):
            sd = E[k]["subjects"][s]
            subs[s] = {"a": sd["area"], "abs": 1 if sd["abs"] else 0, "g": [[g, sc] for g, sc, _, _ in sd["grades"]],
                       "d": [[int(float(sc)), v[0] + v[1]] for sc, v in sd["dist"].items()]}
        (data_dir / ("%s.json" % k)).write_text(json.dumps(subs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        meta.append([k, label(k)])
    opts = "".join('<option value="%s">%s</option>' % (k, esc(l)) for k, l in meta)
    body = ['<div class="page-head"><h1>수능 표준점수 → 등급·백분위 계산기</h1><p>평가원 공개 도수분포 기준 추정 · 입력 값은 서버로 전송되지 않습니다</p></div>', ad(),
            '<div class="tool-box"><div class="tool-row"><div><label>시험</label><select id="ex">%s</select></div><div><label>과목</label><select id="sb"></select></div>'
            '<div><label id="lbl">표준점수</label><input id="sc" type="number" inputmode="numeric" placeholder="예: 130" style="width:110px"></div>'
            '<div><button class="btn-p" id="go" type="button">계산</button></div></div><div class="tool-out" id="out">시험·과목을 고르고 점수를 입력하세요.</div></div>' % opts,
            '<div class="note-box">추정 백분위는 공개된 도수분포의 "해당 점수 이하 누적 비율"로 계산한 값이라 실제 성적표와 1점 안팎 차이가 날 수 있습니다. 영어·한국사 등 절대평가 과목은 원점수를 입력하면 등급만 알려 줍니다.</div>',
            '<h2 class="group-title">계산 방법</h2><p class="lead">입력한 점수가 해당 시험·과목의 등급 구분 점수 이상인지 비교해 등급을 정하고, 도수분포(남·여 합계)에서 같은 점수 이하 누적 인원을 전체 응시 인원으로 나눠 추정 백분위를 구합니다.</p>',
            '<script>window.__EX=%s;</script><script src="/assets/js/calc.js"></script>' % json.dumps(meta, ensure_ascii=False)]
    faq = [("표준점수로 백분위를 알 수 있나요?", "평가원이 공개한 표준점수 도수분포로 해당 점수 이하 누적 비율을 계산해 추정 백분위를 알려 드립니다. 공식 성적표와 약간 다를 수 있습니다."),
           ("원점수로도 계산되나요?", "원점수-표준점수 변환표는 공개 자료에 없어 표준점수 기준으로만 계산합니다. 영어·한국사는 원점수를 입력하면 등급을 알려 줍니다.")]
    write("/calculator/", layout("/calculator/", "수능 성적 계산기 — 표준점수로 등급·백분위 추정", "수능·모의평가 표준점수를 입력하면 등급과 추정 백분위를 알려 드립니다. 평가원 공개 도수분포와 등급 구분 점수 기준.", "\n".join(body), faq,
                                 [("홈", "/"), ("성적 계산기", "/calculator/")]), "0.9")


def build_stats():
    ys = sorted(set(AP) | set(RG))
    ys = [y for y in ys if y in AP]
    rows = ""
    for y in reversed(ys):
        a, g = AP[y], RG.get(y, {})
        gr = fp(g["grad"] * 100.0 / g["total"], 1) + "%" if g.get("total") and g.get("grad") is not None else "-"
        rows += '<tr><td>%d학년도</td><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (
            y, esc(a["date"] or "-"), fi(a["apply"]), fi(a["took"]), (fp(a["rate"], 1) + "%") if a["rate"] else "-", gr)
    took = [(y, AP[y]["took"]) for y in ys if AP[y]["took"]]
    peak = max(took, key=lambda x: x[1])
    last = took[-1]
    chart = svg_lines([("응시 인원", "#0F766E", [AP[y]["took"] for y in ys]), ("지원 인원", "#2563EB", [AP[y]["apply"] for y in ys])], [str(y)[2:] for y in ys], unit="명")
    body = ['<div class="page-head"><h1>수능 응시 현황 (연도별)</h1><p>1994학년도~%d학년도 지원·응시 인원과 졸업생 비율</p></div>' % ys[-1], ad(),
            '<p class="lead">수능 응시 인원은 %d학년도 <b>%s명</b>으로 가장 많았고 %d학년도는 %s명입니다. 졸업생(재수생 등) 비율은 접수 인원 대비로 계산했습니다.</p>' % (peak[0], fi(peak[1]), last[0], fi(last[1])),
            chart,
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>학년도</th><th>시험일</th><th class="num">지원 인원</th><th class="num">응시 인원</th><th class="num">응시율</th><th class="num">졸업생 비율</th></tr></thead><tbody>%s</tbody></table></div>' % rows,
            '<div class="note-box">출처: 한국교육과정평가원 수능 연도별 응시현황·접수현황(공공데이터포털). 졸업생 비율 = 접수 인원 중 졸업생 ÷ 접수 총계.</div>']
    faq = [("수능 응시 인원은 해마다 어떻게 변했나요?", "%d학년도 %s명으로 가장 많았고, 이후 학령인구 변화로 줄어 %d학년도는 %s명입니다." % (peak[0], fi(peak[1]), last[0], fi(last[1])))]
    write("/stats/", layout("/stats/", "수능 응시 현황 — 연도별 지원·응시 인원, 졸업생 비율", "1994학년도부터 수능 지원·응시 인원과 응시율, 졸업생(재수생) 비율을 연도별로 정리했습니다. 한국교육과정평가원 공식 자료.", "\n".join(body), faq,
                            [("홈", "/"), ("응시현황", "/stats/")]), "0.7")


def build_guide():
    body = ['<div class="page-head"><h1>수능 성적표 읽는 법</h1><p>표준점수·백분위·등급, 그리고 등급컷의 의미</p></div>', ad(),
            '<h2 class="group-title">등급 (상대평가 9등급)</h2><p class="lead">국어·수학·탐구는 응시자 중 상위 4%까지 1등급, 이후 7%·12%·17%·20%·17%·12%·7%·4%가 2~9등급입니다(누적 4·11·23·40·60·77·89·96%). 같은 점수대에 동점자가 많으면 실제 비율은 조금 달라집니다.</p>',
            '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>등급</th>%s</tr></thead><tbody><tr><td>비율</td>%s</tr><tr><td>누적</td>%s</tr></tbody></table></div>' % (
                "".join("<th class=\"num\">%d</th>" % (i + 1) for i in range(9)), "".join('<td class="num">%d%%</td>' % v for v in RATIO),
                "".join('<td class="num">%d%%</td>' % sum(RATIO[:i + 1]) for i in range(9))),
            '<h2 class="group-title">표준점수</h2><p class="lead">표준점수는 원점수가 응시 집단에서 어느 위치인지 보여 주는 점수로, 시험이 어려워 평균이 낮으면 같은 원점수라도 표준점수가 높아집니다. 국어·수학은 평균 100점·표준편차 20점을 기준으로 하고, 탐구는 평균 50점·표준편차 10점 기준입니다. 최고점은 시험마다 달라 난이도를 가늠하는 지표가 됩니다.</p>',
            '<h2 class="group-title">백분위</h2><p class="lead">백분위는 같은 영역 응시자 중 자신보다 낮은 점수를 받은 학생 비율을 나타냅니다. 이 사이트의 <a href="/calculator/">성적 계산기</a>는 공개 도수분포로 추정 백분위를 알려 줍니다.</p>',
            '<h2 class="group-title">등급컷이란</h2><p class="lead">흔히 말하는 "등급컷"은 해당 등급을 받는 최저 점수입니다. 평가원이 공식 발표하는 값은 <b>등급 구분 표준점수</b>(국어·수학·탐구)와 절대평가 과목의 구분 원점수이고, 원점수 등급컷은 입시기관이 가채점 데이터로 내는 추정치입니다.</p>',
            '<h2 class="group-title">절대평가 과목</h2><p class="lead">영어와 한국사는 원점수 기준 절대평가입니다. 영어는 90점 이상 1등급, 80점 이상 2등급처럼 10점 단위로 나뉘고, 한국사는 40점 이상 1등급부터 5점 단위입니다.</p>',
            '<p style="margin:14px 0"><a class="btn" href="/exam/">수능 등급컷 보기</a> <a class="btn" href="/calculator/">성적 계산기</a></p>']
    faq = [("표준점수가 높으면 무조건 유리한가요?", "표준점수는 시험 난이도와 응시 집단에 따라 달라지며 대학마다 반영 방식도 다릅니다. 등급과 백분위, 대학별 환산 방식을 함께 확인하세요."),
           ("영어 1등급은 어떻게 정해지나요?", "영어는 절대평가라 원점수 90점 이상이면 1등급입니다. 비율은 해마다 달라집니다.")]
    write("/guide/", layout("/guide/", "수능 성적표 읽는 법 — 표준점수·백분위·등급과 등급컷의 의미", "수능 9등급 비율, 표준점수와 백분위의 차이, 평가원이 공개하는 등급컷의 의미, 절대평가 과목 기준을 정리했습니다.", "\n".join(body), faq,
                            [("홈", "/"), ("성적표 읽기", "/guide/")]), "0.7")
    write("/about/", layout("/about/", "안내", "우아수능 소개", '<div class="page-head"><h1>안내</h1></div><p class="lead">우아수능은 한국교육과정평가원이 공공데이터포털에 공개한 수능·모의평가 성적 통계(등급 구분 표준점수, 표준점수 도수분포, 응시·접수 현황)를 보기 쉽게 정리한 사이트입니다. 회원가입 없이 이용할 수 있고 계산기 입력값은 서버로 전송되지 않습니다. 입시 결정은 대학과 평가원의 공식 발표를 확인하세요.</p>', None,
                            [("홈", "/"), ("안내", "/about/")]), "0.3")
    write("/privacy/", layout("/privacy/", "개인정보처리방침", "우아수능 개인정보처리방침", '<div class="page-head"><h1>개인정보처리방침</h1></div><p class="lead">우아수능은 회원가입을 받지 않으며 개인정보를 수집하지 않습니다. 계산기에 입력한 점수는 브라우저 안에서만 처리됩니다. 방문 통계(Google Analytics)와 광고(Google AdSense, 쿠팡 파트너스)는 쿠키를 사용할 수 있으며, 브라우저 설정에서 거부할 수 있습니다.</p>', None,
                            [("홈", "/"), ("개인정보처리방침", "/privacy/")]), "0.3")


def build_subject_hub(done):
    by_area = {}
    for s in sorted(done):
        k = next(k for k in keys_sorted() if s in E[k]["subjects"])
        by_area.setdefault(E[k]["subjects"][s]["area"], []).append(s)
    body = ['<div class="page-head"><h1>과목별 등급컷 추이</h1><p>국어·수학·영어·탐구 과목별 연도별 1등급 구분점수</p></div>', ad()]
    for ar in AREAS:
        if ar in by_area:
            body.append('<h2 class="group-title">%s</h2><div class="chips">%s</div>' % (esc(ar), "".join('<a class="chip" href="%s">%s</a>' % (q("/subject/%s/" % sslug(s)), esc(s)) for s in by_area[ar])))
    write("/subject/", layout("/subject/", "과목별 수능 등급컷 추이 — 국어·수학·영어·탐구 연도별 1등급 점수", "국어·수학·영어·한국사·탐구 과목별로 수능과 모의평가 1등급 구분점수가 해마다 어떻게 달라졌는지 한눈에 비교하세요.", "\n".join(body), None,
                              [("홈", "/"), ("과목별 추이", "/subject/")]), "0.7")


def build_home(done):
    ks = keys_sorted(lambda k: E[k]["t"] == "수능")
    k0 = ks[0]
    S = E[k0]["subjects"]
    hc = head_cuts(k0)
    stats = "".join('<div class="stat"><small>%d 수능 %s 1등급컷</small><b>%s점</b></div>' % (E[k0]["y"], esc(s), fs(c[1])) for s, c in hc[:2])
    en = S.get("영어")
    if en and en["abs"]:
        stats += '<div class="stat"><small>영어 1등급 비율</small><b>%s%%</b></div>' % fp(en["grades"][0][3])
    yrs = "".join('<a class="chip" href="%s">%d학년도</a>' % (q(epath(k)), E[k]["y"]) for k in ks)
    mk = keys_sorted(lambda k: E[k]["t"] != "수능")[:8]
    mocks = "".join('<a class="chip" href="%s">%s</a>' % (q(epath(k)), short_label(k)) for k in mk)
    subs = "".join('<a class="chip" href="%s">%s</a>' % (q("/subject/%s/" % sslug(s)), esc(s)) for s in ("국어", "수학", "영어", "한국사", "생활과 윤리", "사회·문화", "물리학Ⅰ", "화학Ⅰ", "생명과학Ⅰ", "지구과학Ⅰ") if s in done)
    cards = ('<div class="card-grid"><a class="card" href="/exam/"><b>수능 등급컷</b><span>학년도별 전 과목 1~8등급 구분점수</span></a>'
             '<a class="card" href="/mock/"><b>모의평가 등급컷</b><span>6월·9월 평가원 모의평가</span></a>'
             '<a class="card" href="/calculator/"><b>성적 계산기</b><span>표준점수로 등급·백분위 추정</span></a>'
             '<a class="card" href="/stats/"><b>응시 현황</b><span>연도별 지원·응시·졸업생 비율</span></a>'
             '<a class="card" href="/subject/"><b>과목별 추이</b><span>연도별 1등급컷 변화 그래프</span></a>'
             '<a class="card" href="/guide/"><b>성적표 읽는 법</b><span>표준점수·백분위·등급 해설</span></a></div>')
    body = ['<div class="hero"><h1>수능 등급컷·표준점수 통계</h1><p>평가원 공식 자료로 보는 %d~%d학년도 수능·모의평가 등급 구분 점수</p></div>' % (E[ks[-1]]["y"], E[k0]["y"]),
            '<div class="stat-row">%s</div>' % stats, ad(),
            '<div class="note-box">2027학년도 수능(2026년 11월 19일 시행)의 확정 등급 구분 점수는 평가원 성적 통지(2026년 12월 11일 예정) 후 공개 자료가 올라오는 대로 반영합니다. 현재 확정 자료는 %d학년도까지입니다.</div>' % E[k0]["y"],
            cards,
            '<h2 class="group-title">학년도별 수능 등급컷</h2><div class="chips">%s</div>' % yrs,
            '<h2 class="group-title">최근 모의평가</h2><div class="chips">%s</div>' % mocks,
            '<h2 class="group-title">과목별 추이</h2><div class="chips">%s</div>' % subs]
    faq = [("수능 등급컷은 평가원이 공식 발표하나요?", "평가원은 성적 발표 때 과목별 등급 구분 표준점수와 표준점수 도수분포를 공개합니다. 원점수 기준 등급컷은 입시기관이 가채점 데이터로 내는 추정치입니다."),
           ("%d학년도 수능 국어 1등급컷은 몇 점인가요?" % E[k0]["y"], "%d학년도 수능 국어 1등급 구분 표준점수는 %s점입니다." % (E[k0]["y"], fs(hc[0][1][1])) if hc else ""),
           ("이 사이트의 자료 출처는 어디인가요?", "한국교육과정평가원이 공공데이터포털에 공개한 수능·모의평가 등급 구분 표준점수, 표준점수 도수분포, 연도별 응시·접수 현황입니다.")]
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": "우아수능", "url": BASE + "/"}]
    write("/", layout("/", "수능 등급컷·표준점수 통계 — %d~%d학년도 평가원 공식 자료 | 우아수능" % (E[ks[-1]]["y"], E[k0]["y"]),
                      "수능·6월·9월 모의평가 등급컷(등급 구분 표준점수), 표준점수 최고점, 도수분포, 응시 현황을 평가원 공식 자료로 정리했습니다. 성적 계산기로 등급·백분위도 추정해 보세요.", "\n".join(body), faq, None, extra_ld=ld, coupang=True), "1.0")


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    n = 0
    for k in keys_sorted():
        build_exam(k)
        for s in subjects_of(k):
            build_subject_exam(k, s)
            n += 1
    names = sorted({s for k in E for s in E[k]["subjects"]})
    done = {s for s in names if build_trend(s)}
    build_subject_hub(done)
    build_hubs()
    build_calc()
    build_stats()
    build_guide()
    build_home(done)
    shutil.copytree(ROOT / "assets", OUT / "assets")
    for nf in ROOT.glob("naver*.html"):
        shutil.copy(nf, OUT / nf.name)
    urls = "".join("<url><loc>%s%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>" % (BASE, q(p), TODAY.isoformat(), pr) for p, pr in WRITTEN)
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>\n' % urls, encoding="utf-8")
    (OUT / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % BASE, encoding="utf-8")
    (OUT / "CNAME").write_text("wooasuneung.wooahouse.com\n", encoding="utf-8")
    (OUT / "404.html").write_text(layout("/404.html", "페이지를 찾을 수 없습니다", "요청한 페이지를 찾을 수 없습니다.", '<div class="page-head"><h1>페이지를 찾을 수 없습니다</h1></div><p class="lead"><a href="/">홈으로 돌아가기</a></p>', None, None, noindex=True), encoding="utf-8")
    print("페이지", len(WRITTEN), "(sitemap) / 시험×과목", n, "/ 추이", len(done))


if __name__ == "__main__":
    build()
