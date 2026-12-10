from datetime import datetime, timedelta, timezone

import pandas as pd

from src import live
from src.evidence import snapshot_date, usage_snapshot


def test_freshness_ttl():
    now = live.now_kst()
    entry = {"ok": True, "fetched_at": (now - timedelta(minutes=10)).isoformat()}
    assert live.is_fresh(entry, 30, now=now)
    assert not live.is_fresh(entry, 5, now=now)
    assert not live.is_fresh(entry, 0, now=now)           # 0 = 항상 재수집
    assert not live.is_fresh({**entry, "ok": False}, 30, now=now)
    assert not live.is_fresh({}, 30, now=now)


def test_refresh_reuses_then_recollects(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(live, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(live, "write_state", lambda s, path=None: (tmp_path / "state.json").write_text(__import__("json").dumps(s)))
    monkeypatch.setattr(live, "read_state", lambda path=None: __import__("json").loads((tmp_path / "state.json").read_text())
                        if (tmp_path / "state.json").exists() else {})
    monkeypatch.setitem(live.COLLECTORS, "comments", lambda: calls.append(1) or {"detail": "x", "path": "p"})
    monkeypatch.setenv("MEMETA_FRESH_COMMENTS", "30")   # config 기본값(0=항상 재수집)과 무관하게 TTL 동작을 검사
    assert live.refresh("comments")["action"] == "새로 수집"
    assert live.refresh("comments")["action"] == "재사용"
    assert live.refresh("comments", force=True)["action"] == "새로 수집"
    monkeypatch.setenv("MEMETA_FRESH_COMMENTS", "0")
    assert live.refresh("comments")["action"] == "새로 수집"
    assert len(calls) == 3


def test_failure_keeps_previous_and_warns(tmp_path, monkeypatch):
    store = {"comments": {"ok": True, "fetched_at": "2000-01-01T00:00:00+09:00", "detail": "old"}}
    monkeypatch.setattr(live, "read_state", lambda path=None: store)
    monkeypatch.setattr(live, "write_state", lambda s, path=None: None)
    monkeypatch.setitem(live.COLLECTORS, "comments", lambda: (_ for _ in ()).throw(RuntimeError("429")))
    entry = live.refresh("comments")
    assert entry["action"] == "실패" and not entry["ok"] and "429" in entry["note"]
    assert entry["detail"] == "old"


def test_hashtag_rank_ignores_generic_and_counts_channels():
    videos = [{"channel_id": "a", "text": "#야르 #shorts"}, {"channel_id": "b", "text": "야르 #야르"},
              {"channel_id": "b", "text": "#다른태그"}]
    ranked = live.hashtag_rank(videos)
    assert ranked.tag.tolist()[0] == "야르" and ranked.channels.iloc[0] == 2 and "shorts" not in ranked.tag.tolist()


def test_usage_table_rule():
    now = datetime(2026, 11, 25, tzinfo=timezone.utc)
    memes = pd.DataFrame([{"id": "M1", "name": "야르", "source_id": "C015"}])
    vids = [{"video_id": f"v{i}", "channel_id": f"c{i}", "title": "야르", "views": i, "match": True,
             "published": "2026-11-20T00:00:00Z"} for i in range(3)]
    table = live.usage_tables({"M1": vids}, memes, now)
    assert table.선정구분.iloc[0] == "확정" and table["30일_채널수"].iloc[0] == 3
    table = live.usage_tables({"M1": vids[:1]}, memes, now)
    assert table.선정구분.iloc[0] == "조건부"


def test_latest_snapshot_discovery():
    assert usage_snapshot().name.isdigit()
    assert snapshot_date() >= pd.Timestamp("2026-11-23")
