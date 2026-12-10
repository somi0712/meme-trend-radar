"""유튜브 공개 댓글 크롤러 (노트북 1단계와 동일 코드)
사용법: python crawl_youtube_comments.py  → youtube_meme_comments_raw.csv 생성
작성자 ID 등 개인 식별 정보는 저장하지 않음
"""
import os, re, json, time
import pandas as pd
import requests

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
        j = s.post(api, json={"context": ctx, "continuation": token}, timeout=20).json()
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
        time.sleep(0.7)   # 서버 부담을 줄이기 위한 요청 간격
    return out[:max_n]

def crawl_all():
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126 Safari/537.36",
                      "Accept-Language": "ko-KR"})
    s.cookies.set("CONSENT", "YES+cb", domain=".youtube.com")
    rows = []
    for vid, seg, era in VIDEOS:
        # 하입 영상은 인기순+최신순, 마케팅·역풍 영상은 인기순 200건
        plan = [("top", 120), ("new", 120)] if seg == "하입" else [("top", 200)]
        for sort, n in plan:
            try:
                got = crawl_video(s, vid, n, sort)
                for g in got: g.update(seg=seg, video_era=era)
                rows += got; print(vid, seg, sort, len(got))
            except Exception as e:
                print(vid, sort, "실패:", e)
    df = pd.DataFrame(rows).drop_duplicates("comment_id")
    df["crawled_at"] = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M")
    return df


if __name__ == "__main__":
    crawl_all().to_csv("youtube_meme_comments_raw.csv", index=False, encoding="utf-8-sig")
