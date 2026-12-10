from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "outputs" / "memeta"
ANCHOR = "날씨"
ANCHOR_BACKUP = "지도"
DAYS = 365
THRESHOLDS = {"rise_level": 0.05, "rise_growth": 0.25, "fall_growth": -0.15,
              "peak_ratio": 0.85, "fall_ratio": 0.55, "anchor_zero_max": 0.05,
              "anchor_cv_max": 0.5, "anchor_drift_max": 0.35, "anchor_error_max": 0.4,
              "target_multiple": 1.5, "tiktok_max_age": 14}

# ── 실시간 재수집 설정 ── 마지막 수집이 이 분(分) 안이면 재사용, 지났으면 노트북 실행 때 새로 수집한다.
# 0 = 노트북을 실행할 때마다 무조건 재수집. 환경변수 MEMETA_FRESH_MINUTES(전체) 또는 MEMETA_FRESH_<소스>(개별)로 덮어쓴다.
FRESH_MINUTES = {"comments": 0, "naver": 0, "usage": 0, "discovery": 0, "titles": 0}  # 0 = 실행마다 재수집(최대 수집)
YT_DAILY_QUOTA = 10000        # YouTube Data API 일일 할당량 (미 태평양시 자정 초기화)
YT_QUOTA_RESERVE = 300        # 남겨 둘 여유분
NAVER_LAG_DAYS = 2            # 네이버 일간 조회는 오늘-2일까지 (run.py 와 동일)
SEARCHES_PER_MEME = 2        # 밈 1개당 YouTube search 호출 수 (호출당 할당량 100)
VIDEOS_PER_MEME = 40          # 밈 1개당 댓글을 읽을 영상 수
COMMENT_PAGES = 2             # 영상 1개당 commentThreads 페이지 수 (페이지당 최대 100건, 1단위)
# ── InnerTube 댓글 크롤 (API 할당량 없음) ──
CRAWL_WORKERS = 6             # 동시 요청 영상 수
CRAWL_SLEEP = 0.5             # 페이지 간 대기(초)
CRAWL_TOP = 800               # 고정 영상 인기순 댓글 상한
CRAWL_NEW = 800               # 고정 하입 영상 최신순 댓글 상한
CRAWL_FOUND = 400             # 자동 발견 영상의 정렬별 댓글 상한
FOUND_PER_QUERY = 12          # 검색어 1개당 새로 담을 영상 수
FOUND_PER_MEME = 6            # 최신 밈 1개당 새로 담을 영상 수
MIN_CRAWL_SUCCESS = 0.8       # InnerTube 크롤 성공률이 이보다 낮으면 스냅샷을 채택하지 않는다
