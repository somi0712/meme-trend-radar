import json
import os
import time

import pandas as pd
import requests
from dotenv import load_dotenv

from config import ANCHOR, ANCHOR_BACKUP, DATA, DAYS, ROOT

CHANNELS = ("context", "meaning", "general")


WEB = "https://datalab.naver.com"
WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def web_trend(groups, end, *, target=False):
    """API 키 없이 네이버 데이터랩 '검색어트렌드' 웹 화면과 같은 경로로 일간 비율을 받는다(사용자 허용).
    화면의 qcHash → trendResult 흐름이며, 응답 비율은 API 와 같이 요청 안 최댓값=100 기준이다."""
    start = end - pd.Timedelta(days=DAYS - 1)
    query = "__OUML__".join(f"{name}__SZLIG__{','.join(words)}" for name, words in groups.items())
    body = {"qcType": "N", "queryGroups": query, "startDate": start.strftime("%Y%m%d"),
            "endDate": end.strftime("%Y%m%d"), "timeUnit": "date",
            "gender": "f" if target else "", "age": "4,5" if target else "", "device": ""}
    last = None
    for attempt in range(4):
        try:
            s = requests.Session()
            s.headers.update({"User-Agent": WEB_UA, "Accept-Language": "ko-KR,ko;q=0.9",
                              "Referer": WEB + "/keyword/trendSearch.naver"})
            s.get(WEB + "/keyword/trendSearch.naver", timeout=30)
            r = s.post(WEB + "/qcHash.naver", data=body, headers={"X-Requested-With": "XMLHttpRequest"}, timeout=30)
            info = json.loads(r.text)
            if not info.get("success"):
                raise ValueError(f"데이터랩 웹 요청 거부: {info.get('message')}")
            page = s.get(WEB + "/keyword/trendResult.naver", params={"hashKey": info["hashKey"]}, timeout=60).text
            at = page.find('[{"title"')
            if at < 0:
                raise ValueError("데이터랩 결과 페이지에서 시계열을 찾지 못함")
            results, _ = json.JSONDecoder().raw_decode(page[at:])
            time.sleep(0.6)             # 서버 부담을 줄이는 요청 간격
            break
        except (requests.RequestException, ValueError) as error:
            last = error
            time.sleep(2 ** attempt)
    else:
        raise ValueError(f"데이터랩 웹 수집 실패: {last}")
    series = {row["title"]: {v["period"]: v["value"] for v in row["data"]} for row in results}
    if set(series) != set(groups):
        raise ValueError("데이터랩 응답의 주제어가 요청과 다릅니다.")
    dates = pd.date_range(start, end)
    return pd.DataFrame({k: series[k] for k in series}
                        ).reindex(dates.strftime("%Y%m%d")).fillna(0).set_axis(dates)


def search_trend(groups, end, *, target=False):
    load_dotenv(ROOT / ".env")
    key_id, key = (os.getenv(name) for name in ("NAVER_HUB_KEY_ID", "NAVER_HUB_KEY"))
    url = "https://naverapihub.apigw.ntruss.com/search-trend/v1/search"
    if key_id and key:
        headers = {"X-NCP-APIGW-API-KEY-ID": key_id, "X-NCP-APIGW-API-KEY": key}
    else:
        key_id, key = (os.getenv(name) for name in ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"))
        if not (key_id and key):
            return web_trend(groups, end, target=target)
        url = "https://openapi.naver.com/v1/datalab/search"
        headers = {"X-Naver-Client-Id": key_id, "X-Naver-Client-Secret": key}
    start = end - pd.Timedelta(days=DAYS - 1)
    body = {
        "startDate": str(start.date()), "endDate": str(end.date()), "timeUnit": "date",
        "keywordGroups": [{"groupName": name, "keywords": words} for name, words in groups.items()],
    }
    if target:
        body.update(gender="f", ages=["4", "5"])
    r = requests.post(url, headers=headers, json=body, timeout=30)
    r.raise_for_status()
    results = {row["title"]: {v["period"]: v["ratio"] for v in row["data"]}
               for row in r.json()["results"]}
    if set(results) != set(groups):
        raise ValueError("네이버 응답의 키워드 그룹이 요청과 다릅니다.")
    dates = pd.date_range(start, end)
    return pd.DataFrame(results, index=dates.strftime("%Y-%m-%d")).fillna(0).set_axis(dates)


def catalog():
    return pd.read_csv(DATA / "memes.csv", keep_default_na=False)


def collect(memes, end):
    frames = []
    for audience in ("all", "women25_34"):
        for anchor in (ANCHOR, ANCHOR_BACKUP):
            for channel in CHANNELS:
                subset = memes.loc[memes[channel].str.strip().ne("")]
                for chunk in range(0, len(subset), 4):
                    batch = subset.iloc[chunk:chunk + 4]
                    groups = {r.id: r[channel].split("|") for _, r in batch.iterrows()}
                    ratios = search_trend({**groups, "anchor": [anchor]}, end,
                                          target=audience == "women25_34")
                    for meme_id in groups:
                        frames.append(pd.DataFrame({
                            "date": ratios.index, "id": meme_id, "audience": audience,
                            "anchor": anchor, "channel": channel, "ratio": ratios[meme_id].to_numpy(),
                            "anchor_ratio": ratios["anchor"].to_numpy(),
                        }))
    if not frames:
        raise ValueError("수집할 키워드가 없습니다.")
    return pd.concat(frames, ignore_index=True)
