"""유튜브 공개 댓글 InnerTube 크롤러 (01 노트북에서 옮김 · 노트북과 src.live 가 같이 쓴다)."""
import html, json, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests

from config import (CRAWL_FOUND, CRAWL_NEW, CRAWL_SLEEP, CRAWL_TOP, CRAWL_WORKERS, DATA,
                    FOUND_PER_MEME, FOUND_PER_QUERY, MIN_CRAWL_SUCCESS)


# ── 수집 대상 영상 목록: (video_id, 세그먼트, 영상이 다루는 시기) ──
VIDEOS = [
    # 하입: 연도별 밈 총정리/밈 노래/신조어
    ("V_EO1bhPHeQ","하입","2026"),("MKBvSlhbwGE","하입","2026"),("7-IrHVmcmpo","하입","2026"),
    ("2VJHk6KLhhE","하입","2026"),("BDp3xPRFY3g","하입","2026"),("DogH-RgansQ","하입","2026"),
    ("B9Q50JFwbak","하입","2026"),("EO535uIDQ28","하입","2026"),
    ("1b4TaQ17jpg","하입","2025"),("7mT-YuHwRgA","하입","2025"),("9jaBQO_vf1Y","하입","2025"),
    ("DOAqKGHn4V4","하입","2025"),("drHGUxKEqK8","하입","2025"),("DrXpNUrlNnE","하입","2025"),
    ("KHgKyY2Ia_4","하입","2025"),("_X6sEc9KSKI","하입","2025"),("HoNoccITcQo","하입","2025"),
    ("jyStwL3Br9E","하입","2025"),("cOohR_EFDJ8","하입","2025"),
    ("7pMkcry-bRs","하입","2024"),("zsGPU6PRg4I","하입","2024"),("6AhogCsIebk","하입","2024"),
    ("u5Ke0fsjQK8","하입","2024"),("Um5c9vncz-Q","하입","2024"),("nZSyu2je7-o","하입","2024"),
    ("ldOmpH7QtUk","하입","2023"),("2N-kE_MRJCk","하입","2023"),
    ("thpZloYjF8k","하입","~2022"),("SY2oP1e_pFQ","하입","~2022"),("8Rr0BazxfY0","하입","~2022"),
    # 마케팅: 밈 활용 광고·기업/공공 밈 홍보
    ("r1yxZ2y0bqw","마케팅",""),("F-IRMMFH9-w","마케팅",""),("YV-G-J-CO6w","마케팅",""),
    ("PjQr-FcvG6A","마케팅",""),("oG0PhrLdHSE","마케팅",""),("hEIbkQdhSjE","마케팅",""),
    ("lcb1uUG3DkQ","마케팅",""),("V3cMRTIDKMc","마케팅",""),("X9uDeoI9Z-c","마케팅",""),
    ("xRnKlKTp-YI","마케팅",""),
    # 역풍: 밈·인플루언서 광고 논란
    ("5o70yITZK_M","역풍",""),("kyLSQjZATuA","역풍",""),("Dxj1N0FIPao","역풍",""),
    ("XsARMpItpqg","역풍",""),("kJsSFVUqxno","역풍",""),("qAWu-mK-1rw","역풍",""),
    ("EP4efEcqlKE","역풍",""),("z4c7gyiosbU","역풍",""),("fY_DpuTvBrU","역풍",""),
]

def _find(obj, key):
    # 중첩 JSON에서 key를 모두 찾는 재귀 탐색 (유튜브 응답 구조가 깊어서 필요)
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key: yield v
            yield from _find(v, key)
    elif isinstance(obj, list):
        for v in obj: yield from _find(v, key)

def _post(s, url, body, tries=3):
    for attempt in range(tries):
        try:
            r = s.post(url, json=body, timeout=30)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt * 2)


def crawl_video(s, vid, max_n=120, sort="top"):
    # 1) 영상 페이지 HTML에서 InnerTube 키·컨텍스트·댓글 섹션 토큰 추출
    page = s.get(f"https://www.youtube.com/watch?v={vid}", timeout=20).text
    key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page).group(1)
    ctx = json.loads(re.search(r'"INNERTUBE_CONTEXT":({.*?}),"INNERTUBE', page).group(1))
    m = re.search(r'<title>(.*?) - YouTube</title>', page); title = m.group(1) if m else ""
    token = re.findall(r'"continuationCommand":{"token":"([^"]+)"', page)[0]
    api = f"https://www.youtube.com/youtubei/v1/next?key={key}"
    # 2) 최신순이면 정렬 메뉴에서 '최신순' 토큰으로 교체
    if sort == "new":
        j0 = s.post(api, json={"context": ctx, "continuation": token}, timeout=20).json()
        menus = list(_find(j0, "sortFilterSubMenuRenderer"))
        if menus and len(menus[0]["subMenuItems"]) > 1:
            token = list(_find(menus[0]["subMenuItems"][1], "token"))[0]
    # 3) continuation 토큰으로 페이지를 넘기며 댓글 본문·좋아요·작성 시점만 저장
    out, seen = [], set()
    while token and len(out) < max_n:
        try:
            j = _post(s, api, {"context": ctx, "continuation": token})
        except (requests.RequestException, ValueError):
            if out:          # 중간 페이지 실패: 지금까지 받은 댓글은 살린다
                break
            raise
        for mu in j.get("frameworkUpdates", {}).get("entityBatchUpdate", {}).get("mutations", []):
            p = mu.get("payload", {}).get("commentEntityPayload")
            if not p or p["properties"]["commentId"] in seen: continue
            pr = p["properties"]; seen.add(pr["commentId"])
            out.append({"video_id": vid, "video_title": title, "comment_id": pr["commentId"],
                        "text": pr["content"]["content"], "published": pr.get("publishedTime"),
                        "likes": p.get("toolbar", {}).get("likeCountNotliked", ""),
                        "reply_level": pr.get("replyLevel", 0), "sort": sort})
        nxt = None
        for cir in _find(j.get("onResponseReceivedEndpoints", []), "continuationItemRenderer"):
            toks = list(_find(cir, "token"))
            if toks and "continuationEndpoint" in cir: nxt = toks[0]
        token = nxt if nxt != token else None
        time.sleep(CRAWL_SLEEP)   # 서버 부담을 줄이기 위한 요청 간격
    return out[:max_n]


# ── 자동 발견: InnerTube 검색으로 실행할 때마다 최신 영상을 추가한다 ──
# (세그먼트, 검색어, 제목에 하나는 있어야 하는 낱말)
QUERIES = [("하입", q, ("밈", "유행어", "신조어", "챌린지", "유행")) for q in (
    "2026 밈 모음", "2026 유행어 모음", "요즘 유행하는 밈", "11월 밈 모음", "2026 신조어", "밈 총정리",
    "요즘 챌린지 모음", "릴스 유행 밈", "숏츠 유행 밈", "MZ 유행어", "2025 밈 모음", "추억의 밈 모음")]
QUERIES += [("마케팅", q, ("광고", "마케팅", "홍보", "CF", "콜라보")) for q in (
    "밈 광고 모음", "밈 마케팅", "기업 밈 홍보 영상", "공공기관 밈 홍보", "충주시 홍보 밈", "밈 활용 CF")]
QUERIES += [("역풍", q, ("논란", "불매", "비판", "사과", "역풍")) for q in (
    "광고 논란", "밈 마케팅 논란", "불매 광고 사과", "홍보 영상 논란 사과", "밈 사용 논란")]


def session():
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126 Safari/537.36",
                      "Accept-Language": "ko-KR"})
    s.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
    return s


def _innertube_config(s):
    page = s.get("https://www.youtube.com/results?search_query=%EB%B0%88", timeout=30).text
    key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page).group(1)
    version = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', page).group(1)
    return key, {"client": {"clientName": "WEB", "clientVersion": version, "hl": "ko", "gl": "KR"}}


def search_videos(s, key, ctx, query):
    j = _post(s, f"https://www.youtube.com/youtubei/v1/search?key={key}", {"context": ctx, "query": query})
    for v in _find(j, "videoRenderer"):
        title = "".join(r.get("text", "") for r in v.get("title", {}).get("runs", []))
        if v.get("videoId") and title:
            yield v["videoId"], title


def discover_videos(log=print):
    """고정 목록 밖의 최신 영상: 세그먼트 검색어 + 카탈로그 최신 밈 이름. (video_id, seg, 검색어, 정렬계획)"""
    s = session()
    key, ctx = _innertube_config(s)
    seen = {v for v, _, _ in VIDEOS}
    found = []

    def take(seg, query, words, limit, tag):
        n = 0
        try:
            results = list(search_videos(s, key, ctx, query))
        except (requests.RequestException, ValueError) as error:
            log("검색 실패:", query, error)
            return
        for vid, title in results:
            compact = title.replace(" ", "").lower()
            if vid in seen or not any(w.replace(" ", "").lower() in compact for w in words):
                continue
            seen.add(vid)
            found.append((vid, seg, tag))
            n += 1
            if n >= limit:
                break
        time.sleep(CRAWL_SLEEP)

    for seg, query, words in QUERIES:
        take(seg, query, words, FOUND_PER_QUERY, query)
    memes = pd.read_csv(DATA / "memes.csv", keep_default_na=False)
    for meme in memes.loc[memes["set"].eq("live")].itertuples():
        words = tuple(w for w in [meme.name, *meme.aliases.split("|"), *meme.context.split("|")] if len(w) >= 2)
        term = (meme.context.split("|")[0] or meme.name)
        take("하입", f"{term} 밈", words, FOUND_PER_MEME, f"밈:{meme.name}")
    return found


def crawl_all(log=lambda *a: None, discover=True):
    """고정 영상 + 자동 발견 영상의 댓글을 다시 크롤한다. 고정 영상 성공률이 낮으면 RuntimeError (차단·네트워크 불량).

    source 열: curated(과제#2 부터 쓰는 고정 영상 → 10월과 비교하는 생애 단계 계산용) / discovered(이번에 검색으로 추가)."""
    jobs = []
    for vid, seg, era in VIDEOS:
        plan = [("top", CRAWL_TOP), ("new", CRAWL_NEW)] if seg == "하입" else [("top", CRAWL_TOP)]
        jobs += [dict(vid=vid, seg=seg, era=era, sort=sort, n=n, source="curated", query="") for sort, n in plan]
    if discover:
        try:
            found = discover_videos()
        except Exception as error:       # 검색이 막혀도 고정 영상 수집은 계속한다
            print("⚠ 새 영상 검색 실패:", error)
            found = []
        for vid, seg, query in found:
            sorts = ["top", "new"] if seg == "하입" else ["top"]
            jobs += [dict(vid=vid, seg=seg, era="", sort=sort, n=CRAWL_FOUND, source="discovered", query=query)
                     for sort in sorts]

    def work(job):
        got = crawl_video(session(), job["vid"], job["n"], job["sort"])
        for g in got:
            g.update(seg=job["seg"], video_era=job["era"], source=job["source"], query=job["query"])
        return got

    rows, ok, planned, failed = [], 0, 0, 0
    with ThreadPoolExecutor(CRAWL_WORKERS) as pool:
        futures = {pool.submit(work, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            curated = job["source"] == "curated"
            planned += curated
            try:
                got = future.result()
                rows += got
                ok += curated and bool(got)
                log(job["vid"], job["seg"], job["sort"], len(got))
            except Exception as e:
                failed += 1
                log(job["vid"], job["sort"], "실패:", e)
    if not rows or ok / max(planned, 1) < MIN_CRAWL_SUCCESS:
        raise RuntimeError(f"크롤 성공 {ok}/{planned} — 유튜브 차단(429) 또는 네트워크 문제로 보여 스냅샷을 채택하지 않는다")
    print(f"크롤 작업 {len(jobs)}개 (고정 영상 성공 {ok}/{planned}, 전체 실패 {failed} — 댓글 닫힌 영상 포함)")
    df = pd.DataFrame(rows)
    # 같은 댓글이 인기순·최신순에 모두 있으면 하나만 (고정 영상 우선)
    df = df.sort_values(["source", "video_id", "sort", "comment_id"], ascending=[True, True, False, True])
    df = df.drop_duplicates("comment_id").reset_index(drop=True)
    df["crawled_at"] = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M")
    return df
