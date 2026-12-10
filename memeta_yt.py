"""YouTube Data API v3 최소 클라이언트 (표준 라이브러리만 사용).

- 키는 환경변수 MEMETA_YOUTUBE_API_KEY 또는 같은 폴더의 .env 에서 읽는다. 값은 출력하지 않는다.
- 응답은 data/20261123/cache/ 에 저장해 같은 요청을 다시 보내지 않는다.
- 할당량 사용량은 data/20261123/quota_log.csv 에 누적한다(검색 100, 그 외 1단위).
"""
import csv, hashlib, json, os, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
V3 = BASE / "data" / os.environ.get("MEMETA_DATA_TAG", "20261123")
CACHE = V3 / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
CACHE_TTL_MIN = None   # None=캐시 영구 사용(기존 11월 스크립트), 숫자=그 분이 지난 캐시는 버리고 재요청


def configure(tag=None, ttl_minutes=None):
    """실시간 수집용: 저장 폴더(data/<tag>)와 캐시 유효 시간을 바꾼다."""
    global V3, CACHE, CACHE_TTL_MIN
    if tag:
        V3 = BASE / "data" / tag
        CACHE = V3 / "cache"
        CACHE.mkdir(parents=True, exist_ok=True)
    CACHE_TTL_MIN = ttl_minutes
COST = {"search": 100}
DAILY_QUOTA = 10000
QUOTA_RESERVE = 300
STALE_USED = 0          # 할당량 소진으로 만료된 캐시를 대신 쓴 횟수(노트북이 보고용으로 읽는다)


def used_today():
    """오늘(미 태평양시 자정 기준) 쓴 할당량 단위 합계. 모든 data/<tag>/quota_log.csv 를 합산한다."""
    from zoneinfo import ZoneInfo
    start = datetime.now(ZoneInfo("America/Los_Angeles")).replace(hour=0, minute=0, second=0, microsecond=0)
    total = 0
    for log in (BASE / "data").glob("*/quota_log.csv"):
        try:
            with log.open(encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if datetime.fromisoformat(row["time_utc"]) >= start:
                        total += int(row["units"])
        except (OSError, ValueError, KeyError):
            continue
    return total


def remaining():
    return DAILY_QUOTA - QUOTA_RESERVE - used_today()


def _key():
    k = os.environ.get("MEMETA_YOUTUBE_API_KEY")
    if not k and (BASE / ".env").exists():
        for line in (BASE / ".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("MEMETA_YOUTUBE_API_KEY="):
                k = line.split("=", 1)[1].strip()
    if not k:
        raise SystemExit("MEMETA_YOUTUBE_API_KEY 가 없습니다 (.env 확인)")
    return k


def call(endpoint, **params):
    """endpoint: search | videos | commentThreads | channels. 캐시 적중이면 할당량을 쓰지 않는다."""
    ident = json.dumps([endpoint, sorted(params.items())], ensure_ascii=False)
    path = CACHE / (hashlib.sha1(ident.encode()).hexdigest() + ".json")
    if path.exists() and (CACHE_TTL_MIN is None or time.time() - path.stat().st_mtime < CACHE_TTL_MIN * 60):
        return json.loads(path.read_text(encoding="utf-8"))
    global STALE_USED
    cost = COST.get(endpoint, 1)
    if remaining() < cost:      # 한도 직전이면 요청을 보내지 않고 만료된 캐시로 대신한다
        if path.exists():
            STALE_USED += 1
            return json.loads(path.read_text(encoding="utf-8"))
        raise SystemExit(f"일일 할당량 여유 부족(남은 {remaining()}단위): 한국 17시 이후 같은 명령으로 이어서 실행")
    q = dict(params, key=_key())
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?" + urllib.parse.urlencode(q)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            reason, msg = "", ""
            try:
                reason = json.loads(body)["error"]["errors"][0]["reason"]
                msg = json.loads(body)["error"]["message"]
            except Exception:
                pass
            if reason in ("quotaExceeded", "dailyLimitExceeded") or "per day" in msg:
                if path.exists():
                    STALE_USED += 1
                    return json.loads(path.read_text(encoding="utf-8"))
                raise SystemExit("일일 할당량 소진(검색은 미 태평양시 자정=한국 17시경 초기화): 이후 같은 명령으로 이어서 실행 (캐시가 있어 재과금 없음)")
            if reason in ("commentsDisabled", "videoNotFound", "forbidden"):
                data = {"items": [], "_error": reason}
                break
            if e.code >= 500 or reason in ("rateLimitExceeded",):
                time.sleep(2 ** attempt * 2)
                continue
            raise SystemExit(f"API 오류 {e.code} {reason}")
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2 ** attempt * 2)
    else:
        raise SystemExit("네트워크 재시도 초과")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    log = V3 / "quota_log.csv"
    new = not log.exists()
    with log.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "endpoint", "units"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), endpoint, COST.get(endpoint, 1)])
    return data
