# -*- coding: utf-8 -*-
"""data/raw/hist → data/exams.json
평가원 등급구분·표준점수 도수분포(수능·6월/9월 모평, 2014학년도~)를 과목명 통일 후 하나로 합친다.
exams[키] = {"y":학년도, "t":"수능"|"6월"|"9월", "subjects":{과목:{"area","abs","grades":[[등급,구분점수,인원,비율]],"dist":{표준점수:[남,여]}}}}
키: "2026"(수능) "2026-6"(6월 모평) "2026-9"(9월 모평)."""
import csv, glob, io, json, os, re, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
WS = re.compile(r"\s+")
R12 = re.compile(r"\s*(Ⅰ|Ⅱ)$")
KMA = re.compile(r"^(국어|수학|영어)\s*(A|B|가|나)형?$")
FIXES = [(re.compile(p), r) for p, r in (
    (r"^물리(?!학)", "물리학"), (r"^생명\s*과학", "생명과학"), (r"^지구\s*과학", "지구과학"),
    (r"^한국\s*지리", "한국지리"), (r"^세계\s*지리", "세계지리"), (r"^인간\s*발달", "인간발달"))]


def read_text(p):
    b = Path(p).read_bytes()
    for e in ("utf-8-sig", "cp949"):
        try:
            return b.decode(e)
        except Exception:
            pass
    return b.decode("utf-8", "ignore")


def rows_of(p):
    p = str(p)
    if p.endswith(".xlsx"):
        import openpyxl
        ws = openpyxl.load_workbook(p, data_only=True).active
        return [[("" if c is None else str(c)).strip() for c in r] for r in ws.iter_rows(values_only=True)]
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(read_text(p)))]


def num(s):
    s = re.sub(r"[,\s]", "", s or "")
    try:
        return float(s) if "." in s else int(s)
    except Exception:
        return None


def canon(name):
    """연도별로 달라지는 표기(공백·로마숫자 I/Ⅰ·물리→물리학)를 통일."""
    n = WS.sub(" ", (name or "").replace(" ", " ")).strip()
    n = n.replace("II", "Ⅱ").replace("I", "Ⅰ")
    n = R12.sub(lambda m: m.group(1), n)
    m = KMA.match(n)
    if m:
        n = m.group(1) + " " + m.group(2) + "형"
    for rx, rep in FIXES:
        n = rx.sub(rep, n)
    return n


def exam_key(path):
    n = os.path.basename(path)
    y = re.search(r"(20\d\d)학년도", n)
    if not y:
        return None
    if "모의평가" in n:
        m = re.search(r"(\d)월", n)
        return f"{y.group(1)}-{m.group(1)}" if m else None
    return y.group(1)


def files(kind):
    out = {}
    for p in sorted(glob.glob(str(RAW / "hist" / kind / "*"))):
        k = exam_key(p)
        if k:
            out[k] = p      # 같은 키가 둘이면 파일명이 뒤인 것(수정본 등)
    return out


def area_of(sub, dist_area):
    if sub.startswith("국어"): return "국어"
    if sub.startswith("수학"): return "수학"
    if sub.startswith("영어"): return "영어"
    if sub == "한국사": return "한국사"
    if sub.endswith("어Ⅰ") or sub.startswith("한문") or sub.startswith("기초 "):
        return "제2외국어/한문"
    a = dist_area or ""
    if "사회" in a: return "사회탐구"
    if "과학" in a: return "과학탐구"
    if "직업" in a: return "직업탐구"
    if "제2" in a or "한문" in a: return "제2외국어/한문"
    return ""


def main():
    grade_files = {**files("grade"), **files("mgrade")}
    dist_files = {**files("dist"), **files("mdist")}
    ALL = {}
    for k in sorted(grade_files):
        y = int(k[:4])
        if y < 2014 or k in ("2014-6", "2014-9"):
            continue
        G = {}
        for r in rows_of(grade_files[k])[1:]:
            if len(r) < 5 or not r[0].isdigit():
                continue
            sc = num(r[2])
            if sc is None:
                continue
            G.setdefault(canon(r[1]), []).append([int(r[0]), sc, num(r[3]), num(r[4])])
        D, DA = {}, {}
        if k in dist_files:
            for r in rows_of(dist_files[k])[1:]:
                if len(r) < 5:
                    continue
                sc = num(r[2])
                if sc is None:
                    continue
                s = canon(r[1])
                D.setdefault(s, {})[sc] = [num(r[3]) or 0, num(r[4]) or 0]
                DA[s] = WS.sub(" ", r[0]).strip()
        subs = {}
        for s, g in G.items():
            g = sorted(g)
            if len(g) < 5:
                continue
            absolute = (s == "한국사" and y >= 2017) or (s == "영어" and y >= 2018)
            a = area_of(s, DA.get(s))
            if not a:
                continue
            subs[s] = {"area": a, "abs": absolute, "grades": g,
                       "dist": {} if absolute else {str(sc): v for sc, v in sorted(D.get(s, {}).items())}}
        ALL[k] = {"y": y, "t": "수능" if "-" not in k else k.split("-")[1] + "월", "subjects": subs}
    json.dump(ALL, open(ROOT / "data" / "exams.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    names = set()
    for k in sorted(ALL):
        e = ALL[k]["subjects"]
        names |= set(e)
        miss = [s for s, v in e.items() if not v["abs"] and not v["dist"]]
        print(k, "과목", len(e), "분포없음", miss[:4])
    print("과목명 종류", len(names))


if __name__ == "__main__":
    main()
