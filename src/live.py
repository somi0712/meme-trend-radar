"""실시간 재수집 계층. 노트북 00~08 이 실행될 때마다 `ensure(단계)` 로 최신 데이터를 확보한다.

- 마지막 수집이 FRESH_MINUTES 안이면 재사용하고, 지났으면 그때 새로 수집한다 (0 이면 항상 재수집).
- 소스: comments(유튜브 댓글 크롤) · naver(일간 검색량) · usage(최근 영상 사용 증거, YouTube API)
        · discovery(신규 후보 해시태그) · titles(주간 제목 표본)
- 수집 실패는 기본적으로 경고만 남기고 직전 수집본을 쓴다(MEMETA_STRICT=1 이면 예외). 경고는 banner 에 그대로 보인다.
"""
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
from dotenv import dotenv_values

from config import (COMMENT_PAGES, DATA, FRESH_MINUTES, NAVER_LAG_DAYS, OUT, ROOT, SEARCHES_PER_MEME,
                    VIDEOS_PER_MEME)
from src.evidence import canonical

KST = ZoneInfo("Asia/Seoul")
STATE = ROOT / "outputs" / "live_state.json"
RAW_GLOB = "youtube_meme_comments_raw_????????.csv"
# 노트북 단계별로 필요한 소스 (00 은 후보 탐색, 01~08 은 분석 입력 전체)
STAGE_SOURCES = {"00": ("discovery", "usage")}
STAGE_SOURCES.update({f"0{i}": ("comments", "usage", "naver", "titles") for i in range(1, 9)})
# 이 단계 결과가 앞 단계 산출물보다 오래되면 "다시 실행하세요" 경고 (산출물, 입력)
CHAIN = {"03": [("outputs/meme_word_lifecycle_now.csv", "raw")], "04": [("outputs/meme_risk_table.csv", "raw")],
         "06": [("outputs/meme_risk_table.csv", "raw")], "07": [("outputs/meme_risk_table.csv", "raw")],
         "08": [("outputs/06_meme_verdicts.csv", "raw")]}


def now_kst():
    return datetime.now(KST)


def today_tag():
    return now_kst().strftime("%Y%m%d")


def _env():
    return {**dotenv_values(ROOT / ".env"), **os.environ}


def fresh_minutes(source):
    env = _env()
    value = env.get(f"MEMETA_FRESH_{source.upper()}") or env.get("MEMETA_FRESH_MINUTES")
    return float(value) if value not in (None, "") else float(FRESH_MINUTES[source])


def latest_raw(directory=None):
    """가장 최근 날짜의 댓글 크롤 스냅샷 경로 (없으면 None)."""
    files = sorted((directory or DATA).glob(RAW_GLOB))
    return files[-1] if files else None


def latest_usage_dir(directory=None):
    """memes.csv·comments.csv 가 모두 있는 가장 최근 data/YYYYMMDD 폴더."""
    base = directory or DATA
    dirs = sorted(p for p in base.glob("????????") if p.is_dir() and re.fullmatch(r"\d{8}", p.name)
                  and (p / "memes.csv").exists() and (p / "comments.csv").exists())
    return dirs[-1] if dirs else None


def read_state(path=STATE):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


SESSION = ROOT / "outputs" / "live_session.json"
SESSION_HOURS = 12


def session_id(stage):
    """00 노트북이 새 실행 세션을 열고, 01~08 은 12시간 안의 같은 세션을 이어 쓴다(세션 안에서는 소스당 1회만 수집)."""
    env = os.environ.get("MEMETA_RUN_ID")
    if env:
        return env
    now = now_kst()
    info = read_state(SESSION)
    started = info.get("started")
    if stage == "00" or not started or now - datetime.fromisoformat(started) > timedelta(hours=SESSION_HOURS):
        info = {"id": now.strftime("%Y%m%d-%H%M%S"), "started": now.isoformat(timespec="seconds")}
        write_state(info, SESSION)
    return info["id"]


def is_fresh(entry, minutes, *, now=None, session=None):
    if not entry or not entry.get("ok") or not entry.get("fetched_at"):
        return False
    if session and entry.get("session") == session:
        return True
    age = (now or now_kst()) - datetime.fromisoformat(entry["fetched_at"])
    return age < timedelta(minutes=minutes)


def _atomic_csv(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    frame.to_csv(temp, index=False, encoding="utf-8-sig")
    temp.replace(path)


# ───────────── 소스별 수집기: 성공하면 dict(detail=..., path=...) 를 돌려주고, 못 하면 예외 ─────────────
class Skipped(Exception):
    """키가 없는 등 설정 문제라 이번 실행에서 수집하지 않는다 (오류가 아니라 안내)."""


def collect_comments():
    from src.ytcomments import crawl_all
    frame = crawl_all()
    path = DATA / f"youtube_meme_comments_raw_{today_tag()}.csv"
    _atomic_csv(frame, path)
    return {"detail": f"댓글 {len(frame):,}건 · 영상 {frame.video_id.nunique()}개", "path": str(path)}


def collect_naver():
    # API 키가 있으면 공식 API, 없으면 네이버 데이터랩 웹 화면 경로(src.collect.web_trend)를 쓴다
    from run import run
    run("daily")
    rows = len(pd.read_csv(OUT / "live_raw.csv"))
    return {"detail": f"일간 검색량 {rows:,}행", "path": str(OUT / "live_raw.csv")}


def collect_titles():
    if not (_env().get("MEMETA_YOUTUBE_API_KEY") or _env().get("YOUTUBE_API_KEY")):
        raise Skipped("YouTube API 키가 없어 주간 제목 표본을 수집하지 않음")
    from run import run
    run("youtube")
    return {"detail": "주간 제목 표본 갱신", "path": str(OUT / "youtube_weekly.csv")}


def _yt():
    if not _env().get("MEMETA_YOUTUBE_API_KEY"):
        raise Skipped("MEMETA_YOUTUBE_API_KEY 가 .env 에 없어 YouTube API 수집을 하지 않음")
    import memeta_yt as yt
    yt.configure(tag=today_tag(), ttl_minutes=fresh_minutes("usage"))
    return yt


def _age_days(published, now):
    return (now - datetime.fromisoformat(published.replace("Z", "+00:00"))).days


def usage_tables(videos_by_meme, memes, now):
    """검색된 영상 → 밈별 사용 증거 표(memes.csv 형식). 30일 안 서로 다른 채널 3곳 이상이면 '확정'."""
    rows = []
    for meme in memes.itertuples():
        found = videos_by_meme.get(meme.id, [])
        title = [v for v in found if v["match"]]
        recent = [v for v in title if _age_days(v["published"], now) <= 30]
        seen, evidence = set(), []
        for video in sorted(recent, key=lambda v: -v["views"]):
            if video["channel_id"] not in seen:
                seen.add(video["channel_id"])
                evidence.append(video)
        kind = "확정" if len(seen) >= 3 else "조건부" if recent or len({v["channel_id"] for v in title}) >= 3 else "미확인"
        rows.append({
            "cand_id": meme.source_id, "밈명": meme.name, "선정구분": kind,
            "최근30일_사용확인": "Y" if recent else "N", "최근90일_사용확인": "Y" if title else "N",
            "30일_영상수(제목일치)": len(recent), "30일_채널수": len(seen),
            "90일_채널수": len({v["channel_id"] for v in title}),
            "증거_영상URL(상위 5개 채널)": " ".join("https://www.youtube.com/watch?v=" + v["video_id"] for v in evidence[:5]),
            "증거_제목": " || ".join(v["title"][:40] for v in evidence[:5]),
            "90일내_최초업로드": min((v["published"][:10] for v in title), default=""),
            "90일내_최근업로드": max((v["published"][:10] for v in title), default=""),
            "유행상태": "현재 사용 확인 / 추세 판단 보류" if recent else "최근 30일 사용 미확인",
            "비고": "자동 수집(제목 일치) — 소개·뜻풀이 영상이 섞였을 수 있어 사람 검수 전 값"})
    return pd.DataFrame(rows)


def collect_usage():
    from src.youtube import title_matches
    yt = _yt()
    catalog = pd.read_csv(DATA / "memes.csv", keep_default_na=False)
    memes = catalog.loc[catalog.source_id.ne("")]
    now = datetime.now(timezone.utc)
    after = (now - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    videos_by_meme, comment_rows, video_rows, errors = {}, [], [], []
    try:
        for meme in memes.itertuples():
            terms = [t for t in [*meme.context.split("|"), meme.name] if len(canonical(t)) >= 2]
            ids = {}
            for term in list(dict.fromkeys(terms))[:SEARCHES_PER_MEME]:
                found = yt.call("search", part="snippet", q=term, type="video", regionCode="KR",
                                relevanceLanguage="ko", publishedAfter=after, order="relevance", maxResults=50)
                ids.update({it["id"]["videoId"]: term for it in found.get("items", []) if "videoId" in it.get("id", {})})
            videos = []
            for start in range(0, len(ids), 50):
                batch = list(ids)[start:start + 50]
                for item in yt.call("videos", part="snippet,statistics", id=",".join(batch)).get("items", []):
                    snippet, stats = item["snippet"], item.get("statistics", {})
                    videos.append({"video_id": item["id"], "channel_id": snippet["channelId"],
                                   "channel": snippet["channelTitle"], "title": snippet["title"],
                                   "published": snippet["publishedAt"], "views": int(stats.get("viewCount", 0)),
                                   "comments_n": int(stats.get("commentCount", 0)),
                                   "match": title_matches(snippet["title"], meme)})
            videos_by_meme[meme.id] = videos
            per_channel, chosen = defaultdict(int), []
            for video in sorted((v for v in videos if v["match"] and v["comments_n"] > 0),
                                key=lambda v: (_age_days(v["published"], now) > 30, -v["views"])):
                if per_channel[video["channel_id"]] < 3 and len(chosen) < VIDEOS_PER_MEME:
                    per_channel[video["channel_id"]] += 1
                    chosen.append(video)
            for video in chosen:
                data, got, token = {}, [], None
                for _ in range(COMMENT_PAGES):
                    params = dict(part="snippet", videoId=video["video_id"], maxResults=100,
                                  order="relevance", textFormat="plainText")
                    if token:
                        params["pageToken"] = token
                    data = yt.call("commentThreads", **params)
                    got += data.get("items", [])
                    token = data.get("nextPageToken")
                    if not token:
                        break
                stamp = now.isoformat(timespec="seconds")
                for item in got:
                    top = item["snippet"]["topLevelComment"]["snippet"]
                    comment_rows.append({"cand_id": meme.source_id, "밈명": meme.name, "video_id": video["video_id"],
                                         "comment_id": item["id"], "text": top.get("textOriginal") or top.get("textDisplay", ""),
                                         "likes": top.get("likeCount", 0), "published": top.get("publishedAt", ""),
                                         "reply_count": item["snippet"].get("totalReplyCount", 0),
                                         "order": "relevance", "collected_at": stamp})
                video_rows.append({"cand_id": meme.source_id, "밈명": meme.name, "video_id": video["video_id"],
                                   "url": "https://www.youtube.com/watch?v=" + video["video_id"],
                                   "channel_id": video["channel_id"], "channel": video["channel"], "title": video["title"],
                                   "published": video["published"], "age_days": _age_days(video["published"], now),
                                   "조회수": video["views"], "영상_댓글수": video["comments_n"],
                                   "댓글수집수": len(got), "댓글상태": data.get("_error") or ("ok" if got else "댓글 없음")})
    except SystemExit as stop:               # 할당량 소진·네트워크 재시도 초과: 지금까지 모은 만큼만 저장한다
        errors.append(str(stop))
    if not videos_by_meme:
        raise RuntimeError(errors[0] if errors else "수집된 영상이 없다")
    folder = DATA / today_tag()
    partial = memes.loc[memes.id.isin(videos_by_meme)]
    _atomic_csv(usage_tables(videos_by_meme, partial, now), folder / "memes.csv")
    _atomic_csv(pd.DataFrame(video_rows), folder / "videos.csv")
    _atomic_csv(pd.DataFrame(comment_rows), folder / "comments.csv")
    if errors:
        raise RuntimeError(f"밈 {len(videos_by_meme)}/{len(memes)}개까지만 수집하고 중단: {errors[0]}")
    return {"detail": f"밈 {len(partial)}개 · 영상 {len(video_rows)}개 · 댓글 {len(comment_rows):,}건", "path": str(folder)}


DISCOVERY_QUERIES = ["챌린지", "요즘 유행하는 밈", "유행어 신조어", "밈 숏츠", "따라하기 유행"]
GENERIC_TAGS = {"shorts", "short", "쇼츠", "숏츠", "챌린지", "challenge", "fyp", "viral", "추천", "유머", "밈", "meme",
                "틱톡", "reels", "릴스", "dance", "댄스", "유튜브", "youtube"}


def hashtag_rank(videos):
    """영상(제목·설명) → 해시태그별 영상 수·채널 수. 일반 태그는 제외."""
    tags = defaultdict(lambda: {"videos": 0, "channels": set()})
    for video in videos:
        for tag in set(re.findall(r"#([0-9A-Za-z가-힣_]{2,20})", video["text"])):
            tag = tag.lower()
            if tag not in GENERIC_TAGS:
                tags[tag]["videos"] += 1
                tags[tag]["channels"].add(video["channel_id"])
    rows = [{"tag": tag, "videos": v["videos"], "channels": len(v["channels"])} for tag, v in tags.items()]
    return pd.DataFrame(rows, columns=["tag", "videos", "channels"]).sort_values(
        ["channels", "videos"], ascending=False, ignore_index=True)


def collect_discovery():
    yt = _yt()
    after = (datetime.now(timezone.utc) - timedelta(days=21)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = {}
    for query in DISCOVERY_QUERIES:
        token = None
        for _ in range(2):
            params = dict(part="snippet", q=query, type="video", regionCode="KR", relevanceLanguage="ko",
                          publishedAfter=after, order="viewCount", maxResults=50)
            if token:
                params["pageToken"] = token
            page = yt.call("search", **params)
            found.update({it["id"]["videoId"]: it["snippet"] for it in page.get("items", []) if "videoId" in it.get("id", {})})
            token = page.get("nextPageToken")
            if not token:
                break
    ids, videos = list(found), []
    for start in range(0, len(ids), 50):
        for item in yt.call("videos", part="snippet,statistics", id=",".join(ids[start:start + 50])).get("items", []):
            snippet = item["snippet"]
            videos.append({"channel_id": snippet["channelId"],
                           "text": snippet["title"] + " " + snippet.get("description", "")[:300]})
    # 인기 차트(mostPopular)는 호출당 1단위라 검색(100단위)보다 훨씬 싸다 → 카테고리별로 더 넓게 훑는다
    chart_n = 0
    for category in ("0", "10", "20", "22", "23", "24"):      # 전체·음악·게임·인물·코미디·엔터
        token = None
        for _ in range(2):
            params = dict(part="snippet", chart="mostPopular", regionCode="KR", maxResults=50)
            if category != "0":
                params["videoCategoryId"] = category
            if token:
                params["pageToken"] = token
            page = yt.call("videos", **params)
            for item in page.get("items", []):
                snippet = item["snippet"]
                if item["id"] not in found:
                    videos.append({"channel_id": snippet["channelId"],
                                   "text": snippet["title"] + " " + snippet.get("description", "")[:300]})
                    chart_n += 1
            token = page.get("nextPageToken")
            if not token:
                break
    ranked = hashtag_rank(videos)
    catalog = pd.read_csv(DATA / "memes.csv", keep_default_na=False)
    known = {canonical(t) for row in catalog.itertuples() for t in [row.name, *row.aliases.split("|"), *row.context.split("|")] if t}
    ranked["in_catalog"] = ranked.tag.map(lambda t: any(canonical(t) in k or k in canonical(t) for k in known if len(k) >= 2))
    ranked.insert(0, "date", today_tag())
    path = OUT.parent / "00_live_discovery.csv"
    _atomic_csv(ranked, path)
    return {"detail": f"영상 {len(videos)}개(인기 차트 {chart_n}개 포함) · 해시태그 {len(ranked)}개 (카탈로그 밖 {int((~ranked.in_catalog).sum())}개)",
            "path": str(path)}


COLLECTORS = {"comments": collect_comments, "naver": collect_naver, "usage": collect_usage,
              "discovery": collect_discovery, "titles": collect_titles}


def refresh(source, *, force=False, state=None, session=None):
    """소스 하나를 필요하면 수집하고 상태 항목을 돌려준다."""
    state = state if state is not None else read_state()
    entry = state.get(source, {})
    if not force and is_fresh(entry, fresh_minutes(source), session=session):
        return {**entry, "action": "재사용"}
    started = now_kst()
    try:
        result = COLLECTORS[source]()
        entry = {"ok": True, "fetched_at": now_kst().isoformat(timespec="seconds"), "session": session, **result, "action": "새로 수집",
                 "sec": round((now_kst() - started).total_seconds())}
    except Skipped as why:
        entry = {**entry, "ok": False, "skipped": True, "note": str(why), "action": "건너뜀"}
    except Exception as error:               # 수집 실패 — 직전 수집본은 그대로 두고 경고만 남긴다
        if os.environ.get("MEMETA_STRICT") == "1":
            raise
        entry = {**entry, "ok": False, "skipped": False, "note": f"{type(error).__name__}: {error}", "action": "실패"}
    state[source] = entry
    write_state(state)
    return entry


def stale_upstream(stage, raw_path):
    """03 이후 단계 산출물이 최신 수집본보다 오래됐으면 그 파일 목록."""
    stale = []
    for artifact, _ in CHAIN.get(stage, []):
        path = ROOT / artifact
        if raw_path and (not path.exists() or path.stat().st_mtime < os.stat(raw_path).st_mtime):
            stale.append(artifact)
    return stale


def ensure(stage, *, force=False):
    """노트북 첫 셀에서 호출. 단계가 필요로 하는 소스를 최신으로 맞추고 현재 상태를 돌려준다."""
    stage = str(stage).zfill(2)
    state = read_state()
    entries, sid = {}, session_id(stage)
    for source in STAGE_SOURCES.get(stage, ()):
        entries[source] = refresh(source, force=force, state=state, session=sid)
    raw = latest_raw()
    usage = latest_usage_dir()
    report = pd.DataFrame([{"소스": s, "상태": e.get("action"), "수집 시각": e.get("fetched_at", ""),
                            "내용": e.get("detail") or e.get("note", "")} for s, e in entries.items()])
    return SimpleNamespace(stage=stage, tag=today_tag(), date=now_kst().strftime("%Y-%m-%d"),
                           raw_path=raw, raw_date=raw.stem[-8:] if raw else "",
                           usage_dir=usage, report=report, entries=entries,
                           stale_outputs=stale_upstream(stage, raw), problems=[
                               f"{s}: {e.get('note')}" for s, e in entries.items() if not e.get("ok")])


def banner(live):
    from IPython.display import display
    print(f"[{live.stage}] 실시간 수집 점검 · 기준일 {live.date} · 댓글 스냅샷 {live.raw_date or '없음'}"
          f" · 사용 증거 폴더 {live.usage_dir.name if live.usage_dir else '없음'}")
    if not live.report.empty:
        display(live.report)
    for problem in live.problems:
        print("⚠", problem)
    if live.stale_outputs:
        print("⚠ 최신 수집본보다 오래된 산출물 → 앞 노트북(02~04)을 먼저 다시 실행하세요:", ", ".join(live.stale_outputs))
