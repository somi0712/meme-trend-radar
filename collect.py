"""3~4단계: 선정 밈별 영상 20~30개 선정 → 영상별 댓글 최대 50개 수집. 중간 저장·재개 지원.

사용법
  python3 collect.py --memes C001,C015,C022     # 시험 수집(밈 3개)
  python3 collect.py                             # 선정 밈 전체
  python3 collect.py --memes C001 --max-extra-pages 0   # 추가 검색 없이 기존 후보 영상만 사용

재개: 이미 받은 영상은 collection_state.json 에 기록되어 건너뛴다. 할당량 소진·네트워크 오류로
멈추면 같은 명령을 다시 실행하면 이어서 진행한다(API 응답은 cache/ 에 저장되어 재과금 없음).

산출(UTF-8 BOM CSV): videos.csv, comments.csv, collection_state.json
- 댓글 작성자 정보는 저장하지 않는다. 채널 ID는 영상 단위(공개 채널)로만 저장한다.
- 콘텐츠유형은 제목·채널명 키워드 기반 휴리스틱이며 사람이 검수한 값이 아니다.
"""
import argparse, csv, json, re, sys
from datetime import datetime, timezone
import memeta_yt as yt

NOW = datetime.now(timezone.utc)
AFTER90 = "2026-08-25T00:00:00Z"  # 실행일(2026-11-23) 기준 90일 전. 고정값이라 재실행 때 캐시가 재사용된다.
TARGET_MIN, TARGET_MAX, CH_CAP, COMMENTS_PER_VIDEO = 20, 30, 3, 50

VIDEO_FIELDS = ["cand_id", "밈명", "video_id", "url", "channel_id", "channel", "title", "published", "age_days",
                "최근30일", "조회수", "영상_댓글수", "관련성(제목/설명)", "콘텐츠유형(휴리스틱)", "댓글수집수", "댓글상태"]
COMMENT_FIELDS = ["cand_id", "밈명", "video_id", "comment_id", "text", "likes", "published", "reply_count",
                  "order", "collected_at"]

INSTITUTION = re.compile(r"(KBS|MBC|SBS|JTBC|tvN|TVING|티빙|Mnet|엠넷|Melon|멜론|뉴스|NEWS|연합|YTN|KNN|MBN|채널A|TV조선|"
                         r"EBS|Netflix|넷플릭스|ENM|공식|Official|OFFICIAL|시청|도청|도의회|경찰|소방|병원|대학교|재단|위원회|"
                         r"스튜디오|STUDIO|엔터|ENT|레이블|LABEL|Records|뮤직|MUSIC)")
COMMERCE = re.compile(r"(쇼핑|마켓|라이브커머스|구매|할인|특가|공식몰|광고|협찬|AD\b|리뷰 이벤트|판매|스토어|베이커리|카페|치킨)")
EXPLAIN = re.compile(r"(뜻|의미|유래|알아보|알아봤|설명|총정리|정리|퀴즈|테스트|어원|밈 사전|무슨 말|뭐야|왜 유행|원조)")


def norm(s):
    return re.sub(r"\s+", "", s.lower())


def classify(title, channel):
    if EXPLAIN.search(title):
        return "해설"
    if COMMERCE.search(title) or COMMERCE.search(channel):
        return "브랜드·상업"
    if INSTITUTION.search(channel):
        return "기관·미디어"
    return "일반 이용자(추정)"


def load_csv(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig"))) if path.exists() else []


def append_csv(path, fields, rows):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)


def meme_terms(cand):
    ts = [t.strip() for t in cand["검색어"].split("|") if t.strip()]
    return ts


def pool_from_raw(cid, terms):
    raw = []
    for f in {cid, "C054"} if cid == "C007" else {cid}:
        raw += json.loads((yt.V3 / "verify_raw" / f"{f}.json").read_text(encoding="utf-8"))
    nt = [norm(t) for t in terms]
    pool = {}
    for v in raw:
        title_hit = any(t in norm(v["title"]) for t in nt)
        text_hit = title_hit or any(t in norm(v.get("description", "")) for t in nt)
        if text_hit:
            v = dict(v, rel="제목" if title_hit else "설명")
            pool[v["video_id"]] = v
    return pool


def add_comment_counts(pool):
    ids = [i for i, v in pool.items() if "comments_n" not in v]
    for i in range(0, len(ids), 50):
        got = {it["id"]: int(it["statistics"].get("commentCount", 0))
               for it in yt.call("videos", part="statistics", id=",".join(ids[i:i + 50])).get("items", [])}
        for vid in ids[i:i + 50]:
            pool[vid]["comments_n"] = got.get(vid, 0)


def extra_pool(terms, have, pages):
    """기존 후보가 20개 미만일 때 같은 검색어로 다음 페이지를 더 읽는다(검색 1페이지=100단위)."""
    nt = [norm(t) for t in terms]
    out = {}
    q, tok = terms[0], None
    for _ in range(pages):
        p = dict(part="snippet", q=q, type="video", regionCode="KR", relevanceLanguage="ko",
                 publishedAfter=AFTER90, order="relevance", maxResults=50)
        if tok:
            p["pageToken"] = tok
        s = yt.call("search", **p)
        ids = [it["id"]["videoId"] for it in s.get("items", []) if it["id"]["videoId"] not in have]
        for i in range(0, len(ids), 50):
            for it in yt.call("videos", part="snippet,statistics", id=",".join(ids[i:i + 50])).get("items", []):
                sn, st = it["snippet"], it.get("statistics", {})
                title_hit = any(t in norm(sn["title"]) for t in nt)
                text_hit = title_hit or any(t in norm(sn.get("description", "")) for t in nt)
                if not text_hit:
                    continue
                pub = sn["publishedAt"]
                out[it["id"]] = {"video_id": it["id"], "channel_id": sn["channelId"], "channel": sn["channelTitle"],
                                 "title": sn["title"], "published": pub, "views": int(st.get("viewCount", 0)),
                                 "age_days": (NOW - datetime.fromisoformat(pub.replace("Z", "+00:00"))).days,
                                 "comments_n": int(st.get("commentCount", 0)),
                                 "rel": "제목" if title_hit else "설명"}
        tok = s.get("nextPageToken")
        if not tok:
            break
    return out


def pick(pool, already=()):
    """30일 우선 → 제목 일치 우선 → 조회수. 한 채널은 최대 CH_CAP개. 최대 TARGET_MAX개.
    already: 이미 수집한 (video_id, channel_id) 목록. 보충 실행 때 제외하고 남은 수만 고른다."""
    done_ids = {v for v, _ in already}
    order = sorted((v for v in pool.values() if v.get("comments_n", 0) > 0), key=lambda v: (v["age_days"] > 30, v["rel"] != "제목", -v["views"]))
    per, out = {}, []
    for _, ch in already:
        per[ch] = per.get(ch, 0) + 1
    for v in order:
        if v["video_id"] in done_ids or per.get(v["channel_id"], 0) >= CH_CAP:
            continue
        per[v["channel_id"]] = per.get(v["channel_id"], 0) + 1
        out.append(v)
        if len(out) + len(already) >= TARGET_MAX:
            break
    return out


def fetch_comments(vid):
    d = yt.call("commentThreads", part="snippet", videoId=vid, maxResults=COMMENTS_PER_VIDEO,
                order="relevance", textFormat="plainText")
    err = d.get("_error", "")
    rows = []
    for it in d.get("items", []):
        sn = it["snippet"]["topLevelComment"]["snippet"]
        rows.append({"comment_id": it["id"], "text": sn.get("textOriginal") or sn.get("textDisplay", ""),
                     "likes": sn.get("likeCount", 0), "published": sn.get("publishedAt", ""),
                     "reply_count": it["snippet"].get("totalReplyCount", 0), "order": "relevance"})
    return rows, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--memes", default="")
    ap.add_argument("--max-extra-pages", type=int, default=2)
    ap.add_argument("--topup", action="store_true", help="영상이 20개 미만이라 표시된 밈을 추가 검색으로 보충")
    a = ap.parse_args()
    sel = {r["cand_id"]: r for r in load_csv(yt.V3 / "memes.csv")}
    cands = {r["cand_id"]: r for r in load_csv(yt.V3 / "meme_candidates.csv")}
    ids = [c for c in a.memes.split(",") if c] or list(sel)
    spath = yt.V3 / "collection_state.json"
    state = json.loads(spath.read_text(encoding="utf-8")) if spath.exists() else {"memes": {}}
    done_vid = {r["video_id"] + "|" + r["cand_id"] for r in load_csv(yt.V3 / "videos.csv")}
    seen_cid = {(r["cand_id"], r["comment_id"]) for r in load_csv(yt.V3 / "comments.csv")}
    stop = None
    for cid in ids:
        m = state["memes"].setdefault(cid, {})
        if m.get("done") and not (a.topup and m.get("needs_topup")):
            continue
        name, terms = sel[cid]["밈명"], meme_terms(cands[cid])
        try:
            pool = pool_from_raw(cid, terms)
            add_comment_counts(pool)
            usable = lambda: sum(v.get("comments_n", 0) > 0 for v in pool.values())
            m["pool_initial"], m["usable_initial"] = len(pool), usable()
            if usable() < TARGET_MIN and a.max_extra_pages > 0:
                pool.update(extra_pool(terms, set(pool), a.max_extra_pages))
            already = [(r["video_id"], r["channel_id"]) for r in load_csv(yt.V3 / "videos.csv") if r["cand_id"] == cid]
            chosen = pick(pool, already)
            m.update(pool_total=len(pool), usable_total=usable(), selected=len(chosen) + len(already),
                     needs_topup=(len(chosen) + len(already)) < TARGET_MIN)
            for v in chosen:
                key = v["video_id"] + "|" + cid
                if key in done_vid:
                    continue
                rows, err = fetch_comments(v["video_id"])
                rows = [r for r in rows if (cid, r["comment_id"]) not in seen_cid]
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                append_csv(yt.V3 / "comments.csv", COMMENT_FIELDS,
                           [dict(r, cand_id=cid, 밈명=name, video_id=v["video_id"], collected_at=now) for r in rows])
                seen_cid.update((cid, r["comment_id"]) for r in rows)
                append_csv(yt.V3 / "videos.csv", VIDEO_FIELDS, [{
                    "cand_id": cid, "밈명": name, "video_id": v["video_id"],
                    "url": "https://www.youtube.com/watch?v=" + v["video_id"], "channel_id": v["channel_id"],
                    "channel": v["channel"], "title": v["title"], "published": v["published"],
                    "age_days": v["age_days"], "최근30일": "Y" if v["age_days"] <= 30 else "N", "조회수": v["views"],
                    "영상_댓글수": v.get("comments_n", ""),
                    "관련성(제목/설명)": v["rel"], "콘텐츠유형(휴리스틱)": classify(v["title"], v["channel"]),
                    "댓글수집수": len(rows), "댓글상태": err or ("ok" if rows else "댓글 없음")}])
                done_vid.add(key)
            m["done"] = True
        except SystemExit as e:  # 할당량 소진·네트워크 재시도 초과: 지금까지를 저장하고 중단
            stop = f"{cid} {name}: {e}"
            m["interrupted"] = str(e)
            break
        finally:
            spath.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    if stop:
        print("중단:", stop, "\n같은 명령을 다시 실행하면 이어서 진행합니다.")
        sys.exit(2)
    print("완료:", ids)


main()
