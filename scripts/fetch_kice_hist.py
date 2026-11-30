#!/usr/bin/env python3
"""평가원 수능·모평 파일(현재 버전 + 과거 버전). 과거 버전 개수가 지난번과 같으면 현재 버전만 받는다.
(원래 설명) 과거 버전 파일 전부 → data/raw/hist/{kind}/{원본파일명}"""
import re, sys, time
from pathlib import Path
import requests
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent))
RAW = Path(__file__).parent.parent / "data" / "raw" / "hist"
DS = {"grade": "15080193", "dist": "15080195", "mgrade": "15080188", "mdist": "15080190", "apply": "15098904", "regist": "15098903"}
S = requests.Session(); UA = {"User-Agent": "Mozilla/5.0"}
def hdr(pk): return {"X-Requested-With": "XMLHttpRequest", "Referer": f"https://www.data.go.kr/data/{pk}/fileData.do", "User-Agent": "Mozilla/5.0"}
def download(pk, uddi):
    for sn in ("1", "2", "3"):
        r = S.post("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do", data={"publicDataDetailPk": uddi, "publicDataPk": pk, "atchFileId": "", "fileDetailSn": sn, "publicDataTyCode": "PR0051"}, headers=hdr(pk), timeout=60)
        try: j = r.json()
        except Exception: continue
        if j.get("status") and j.get("atchFileId"): break
    else: return None, ""
    resp = S.get("https://www.data.go.kr/cmm/cmm/fileDownload.do", params={"atchFileId": j["atchFileId"], "fileDetailSn": j["fileDetailSn"]}, headers=UA, timeout=(30, 300)); resp.raise_for_status()
    cd = resp.headers.get("Content-Disposition", "")
    try: fn = cd.encode("latin-1").decode("utf-8")
    except Exception: fn = cd
    m = re.search(r'filename="([^"]+)"', fn)
    return resp.content, (m.group(1) if m else "")
import json
CNT = RAW / "counts.json"
counts = json.loads(CNT.read_text(encoding="utf-8")) if CNT.exists() else {}
for k, pk in DS.items():
    page = S.get(f"https://www.data.go.kr/data/{pk}/fileData.do", headers=UA, timeout=60).text
    cur = re.search(r"uddi:[0-9a-f-]+", page).group(0)
    r = S.post("https://www.data.go.kr/tcs/dss/selectHistAndCsvData.do", data={"publicDataPk": pk, "publicDataDetailPk": cur}, headers=hdr(pk), timeout=60)
    rows = re.findall(r'data-public-pk="(uddi:[^"]+)"\s+data-public-detail-sn="(\d+)"\s*>\s*([^<]+?)\s*</a>\s*</td>\s*<td>(\d{4}-\d{2}-\d{2})</td>', r.text)
    d = RAW / k; d.mkdir(parents=True, exist_ok=True)
    hist_n = len(rows)
    bad = False
    if counts.get(k) == hist_n:
        rows = []          # 과거 버전은 그대로 → 현재 버전만 새로 확인
    rows = [(cur, "0", "현재 버전", "")] + rows   # 현재 버전도 같은 폴더에 원본 파일명으로 저장
    for uddi, sn, name, reg in rows:
        for attempt in range(3):
            try:
                body, fn = download(pk, uddi); break
            except Exception as e:
                body, fn = None, ""; time.sleep(2)
        if not body:
            print("  실패", k, name); bad = True; continue
        out = d / (re.sub(r"[\/:*?\"<>|]", "_", fn) or name + ".bin")
        out.write_bytes(body); print(k, out.name, len(body), flush=True)
        time.sleep(0.3)
    if not bad and hist_n:
        counts[k] = hist_n
CNT.write_text(json.dumps(counts), encoding="utf-8")
