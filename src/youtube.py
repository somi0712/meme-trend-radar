from datetime import timedelta
import os

import pandas as pd
import requests
from dotenv import load_dotenv

from config import ROOT
from src.evidence import canonical


def title_matches(title, meme):
    title = canonical(title)
    return any(canonical(term) in title for term in [meme.name, *meme.aliases.split("|")]
               if len(canonical(term)) >= 2)


def collect_titles(memes, end, output, *, discovery_memes=None):
    load_dotenv(ROOT / ".env")
    key = os.getenv("MEMETA_YOUTUBE_API_KEY") or os.getenv("YOUTUBE_API_KEY")
    if not key:
        raise ValueError("MEMETA_YOUTUBE_API_KEY 또는 YOUTUBE_API_KEY를 설정하세요.")

    def get(resource, **params):
        try:
            response = requests.get(f"https://www.googleapis.com/youtube/v3/{resource}",
                                    params={"key": key, "part": "snippet", "maxResults": 50, **params},
                                    timeout=30)
        except requests.RequestException:
            raise ValueError("YouTube 연결 실패") from None
        if not response.ok:
            raise ValueError(f"YouTube {resource} API 오류 HTTP {response.status_code}")
        return response.json()["items"]

    popular = get("videos", chart="mostPopular", regionCode="KR")
    discovery_catalog = memes if discovery_memes is None else discovery_memes
    discovery = []
    for video in popular:
        title = video["snippet"]["title"]
        matches = [meme.id for meme in discovery_catalog.itertuples() if title_matches(title, meme)]
        discovery.append({"date": end.date(), "video_id": video["id"], "title": title,
                          "matched_ids": "|".join(matches)})
    pd.DataFrame(discovery, columns=["date", "video_id", "title", "matched_ids"]).to_csv(
        output / "youtube_discovery.csv", index=False, encoding="utf-8-sig")

    cache = output / "youtube_title_cache.csv"
    columns = ["id", "week_start", "week_end", "query", "sampled", "mentions"]
    stored = pd.read_csv(cache, dtype={"week_start": str, "week_end": str}) if cache.exists() else pd.DataFrame(columns=columns)
    weeks = []
    current = end.date() - timedelta(days=end.dayofweek)
    for offset in range(6, 0, -1):
        start = current - timedelta(weeks=offset)
        stop = start + timedelta(weeks=1)
        weeks.append((str(start), str(stop)))
    rows = []
    for meme in memes.itertuples():
        query = meme.context.split("|")[0] or meme.name
        for start, stop in weeks:
            cached = stored.loc[stored.id.eq(meme.id) & stored.week_start.eq(start) &
                                stored.week_end.eq(stop) & stored["query"].eq(query)]
            if not cached.empty:
                rows.append(cached.iloc[-1].to_dict())
                continue
            # YouTube's before and after filters include the boundary. Keep weeks half-open locally.
            start_time = pd.Timestamp(start, tz="Asia/Seoul").tz_convert("UTC")
            stop_time = pd.Timestamp(stop, tz="Asia/Seoul").tz_convert("UTC")
            items = get("search", type="video", q=query, regionCode="KR", relevanceLanguage="ko",
                        publishedAfter=start_time.isoformat(), publishedBefore=stop_time.isoformat())
            titles = [item["snippet"]["title"] for item in items if
                      start_time <= pd.Timestamp(item["snippet"]["publishedAt"]) < stop_time]
            row = dict(id=meme.id, week_start=start, week_end=stop, query=query,
                       sampled=len(titles), mentions=sum(title_matches(title, meme) for title in titles))
            rows.append(row)
            stored.loc[len(stored)] = row
            stored.to_csv(cache, index=False, encoding="utf-8-sig")
    pd.DataFrame(rows, columns=columns).to_csv(output / "youtube_weekly.csv", index=False, encoding="utf-8-sig")
