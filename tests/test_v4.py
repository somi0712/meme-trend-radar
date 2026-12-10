import pandas as pd
from pandas.testing import assert_frame_equal

from src.classifier import classify
from src.demo import build
from src.evaluate import manual_score
from src.normalize import normalize_series
from src.pipeline import timeline
from src.timing import badge


def test_shared_scaling_cancels():
    _, raw = build(pd.Timestamp("2026-10-19"))
    raw = raw.loc[raw.id.eq("D01")]
    scaled = raw.assign(ratio=raw.ratio * 0.32, anchor_ratio=raw.anchor_ratio * 0.32)
    assert_frame_equal(normalize_series(raw), normalize_series(scaled), atol=1e-12)


def test_future_perturbation_preserves_past_features_and_judgments():
    _, raw = build(pd.Timestamp("2026-10-19"))
    raw = raw.loc[raw.id.eq("D01")]
    marker = pd.Timestamp("2026-08-01")
    altered = raw.copy()
    altered.loc[altered.date.gt(marker), "ratio"] *= 100
    first = timeline(raw).query("date <= @marker").reset_index(drop=True)
    second = timeline(altered).query("date <= @marker").reset_index(drop=True)
    assert_frame_equal(first, second)
    assert [classify(row) for row in first.to_dict("records")] == [
        classify(row) for row in second.to_dict("records")]


def test_missing_target_and_tiktok_do_not_create_recommendation():
    assert badge("상승", "보류", False, "미관측", "초록") == "초기 테스트"
    assert badge("상승", "상승", True, "상승", "빨강") == "사용 비추천"
    assert badge("보류", "상승", True, "상승", "초록") == "판정 보류"


def test_kappa_on_complete_raters():
    votes = pd.DataFrame({"rater_1": ["정점", "하락", ""], "rater_2": ["정점", "하락", "태동"],
                          "rater_3": ["정점", "하락", "태동"]})
    assert manual_score(votes) == {"items": 2, "fleiss_kappa": 1.0}


def test_deciding_reason_follows_badge_order():
    from src.timing import deciding_reason

    assert "빨강" in deciding_reason("하락", "빨강", "사용 비추천")
    assert "하락" in deciding_reason("하락", "초록", "사용 비추천")
    assert "채우지 못" in deciding_reason("태동", "노랑", "초기 테스트")
