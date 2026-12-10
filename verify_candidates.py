"""1단계: 후보별 최근 90일 영상 검색 → 업로드일·채널로 30일/90일 구간 집계.

사용법: python3 verify_candidates.py [cand_id ...]   (생략하면 전체)
산출: data/20261123/verify_raw/<cand_id>.json (영상 목록), data/20261123/verify_summary.csv

여기서 센 '영상 수·채널 수'는 제목·설명에 밈 이름이 들어 있는 영상 기준의 1차 지표다.
'실제로 쓴 사례인지'(소개·설명이 아닌지)는 영상 제목을 읽어 별도로 판정한다.
"""
import csv, json, re, sys
from datetime import datetime, timedelta, timezone
import memeta_yt as yt

NOW = datetime.now(timezone.utc)


def terms(row):
    if row.get("검색어"):
        return [t.strip() for t in row["검색어"].split("|") if t.strip()]
    raw = row["밈명"] + "/" + row["별칭·변형"]
    out = []
    for t in re.split(r"[/(),]", raw):
        t = t.strip()
        if len(t) >= 2:
            out.append(t)
    return list(dict.fromkeys(out))


def norm(s):
    return re.sub(r"\s+", "", s.lower())


def run(row):
    cid = row["cand_id"]
    ts = terms(row)
    after = (NOW - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = {}
    for t in ts[:2]:  # 이름 + 첫 별칭까지만 검색(할당량)
        s = yt.call("search", part="snippet", q=t, type="video", regionCode="KR",
                    relevanceLanguage="ko", publishedAfter=after, order="relevance", maxResults=50)
        for it in s.get("items", []):
            ids[it["id"]["videoId"]] = t
    vids = []
    idl = list(ids)
    for i in range(0, len(idl), 50):
        d = yt.call("videos", part="snippet,statistics", id=",".join(idl[i:i + 50]))
        for it in d.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            vids.append({"video_id": it["id"], "channel_id": sn["channelId"], "channel": sn["channelTitle"],
                         "title": sn["title"], "published": sn["publishedAt"],
                         "description": sn.get("description", "")[:300],
                         "views": int(st.get("viewCount", 0)), "query": ids[it["id"]]})
    nt = [norm(t) for t in ts]
    for v in vids:
        text = norm(v["title"] + " " + v["description"])
        v["term_in_text"] = any(t in text for t in nt)
        v["term_in_title"] = any(t in norm(v["title"]) for t in nt)
        v["age_days"] = (NOW - datetime.fromisoformat(v["published"].replace("Z", "+00:00"))).days
    (yt.V3 / "verify_raw").mkdir(exist_ok=True)
    (yt.V3 / "verify_raw" / f"{cid}.json").write_text(json.dumps(vids, ensure_ascii=False, indent=1), encoding="utf-8")
    def agg(days, key):
        sel = [v for v in vids if v["age_days"] <= days and v[key]]
        return len(sel), len({v["channel_id"] for v in sel})
    r = {"cand_id": cid, "밈명": row["밈명"], "검색어": "|".join(ts[:2]), "검색된영상": len(vids)}
    for days in (30, 90):
        for key, lab in (("term_in_title", "제목"), ("term_in_text", "제목·설명")):
            n, c = agg(days, key)
            r[f"{days}일_{lab}_영상"] = n
            r[f"{days}일_{lab}_채널"] = c
    return r


if __name__ == "__main__":
    want = set(sys.argv[1:])
    rows = list(csv.DictReader(open(yt.V3 / "meme_candidates.csv", encoding="utf-8-sig")))
    out = [run(r) for r in rows if not want or r["cand_id"] in want]
    with open(yt.V3 / "verify_summary.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    for r in out:
        print(r["cand_id"], r["밈명"], "| 30일 제목:", r["30일_제목_영상"], "/", r["30일_제목_채널"], "ch",
              "| 90일 제목:", r["90일_제목_영상"], "/", r["90일_제목_채널"], "ch")
