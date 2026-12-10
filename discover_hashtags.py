"""유튜브 최근 21일 영상의 해시태그·제목에서 후보 발굴. 사용: python3 discover_hashtags.py"""
import re, json, collections
from datetime import datetime, timedelta, timezone
import memeta_yt as yt
after = (datetime.now(timezone.utc) - timedelta(days=21)).strftime("%Y-%m-%dT%H:%M:%SZ")
QUERIES = ["챌린지", "요즘 유행하는 밈", "유행어 신조어", "밈 숏츠", "따라하기 유행"]
vids = {}
for q in QUERIES:
    tok = None
    for _ in range(2):
        p = dict(part="snippet", q=q, type="video", regionCode="KR", relevanceLanguage="ko",
                 publishedAfter=after, order="viewCount", maxResults=50)
        if tok: p["pageToken"] = tok
        s = yt.call("search", **p)
        for it in s.get("items", []):
            vids[it["id"]["videoId"]] = it["snippet"]
        tok = s.get("nextPageToken")
        if not tok: break
print("영상", len(vids))
ids = list(vids)
det = {}
for i in range(0, len(ids), 50):
    for it in yt.call("videos", part="snippet,statistics", id=",".join(ids[i:i+50])).get("items", []):
        det[it["id"]] = it
tags = collections.defaultdict(lambda: {"v": 0, "ch": set()})
for vid, it in det.items():
    sn = it["snippet"]
    txt = sn["title"] + " " + sn.get("description", "")[:300]
    for h in set(re.findall(r"#([0-9A-Za-z가-힣_]{2,20})", txt)):
        h = h.lower()
        if h in {"shorts","short","쇼츠","숏츠","챌린지","challenge","fyp","viral","추천","유머","밈","meme","틱톡","reels","릴스","dance","댄스","유튜브","youtube"}: continue
        tags[h]["v"] += 1; tags[h]["ch"].add(sn["channelId"])
rank = sorted(tags.items(), key=lambda kv: (-len(kv[1]["ch"]), -kv[1]["v"]))[:60]
for h, d in rank:
    print(f'#{h}  영상{d["v"]} 채널{len(d["ch"])}')
