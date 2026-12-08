import numpy as np

from config import THRESHOLDS

STAGES = ("태동", "상승", "정점", "하락", "재소비", "보류")


def classify(row, rise_level=None):
    t = THRESHOLDS
    floor = t["rise_level"] if rise_level is None else rise_level
    s, g, q = row["S"], row["G"], row["Q"]
    if not np.isfinite([s, g, q, row["B"]]).all() or s <= 0 or row.get("quality_hold", False):
        return "보류", "후행 시계열 또는 앵커 근거 부족"
    if row["prior_low"] < t["fall_ratio"] and g >= t["rise_growth"] and s >= floor and q >= 0.35 and row["A"] > 0:
        return "재소비", "이전 정점 이후 낮아진 수준에서 다시 상승"
    if (q <= t["fall_ratio"] and g <= 0) or (g <= t["fall_growth"] and row["P"] < t["peak_ratio"]):
        return "하락", "이전 정점 대비 낮고 최근 모멘텀이 감소"
    if q >= t["peak_ratio"] and abs(g) < t["rise_growth"] and s >= floor:
        return "정점", "현재 수준이 관측 정점에 가깝고 증가세가 완만"
    if s >= max(floor, row["B"]) and g >= t["rise_growth"]:
        return "상승", "최소 검색 수준과 3일 증가율 기준 충족"
    return "태동", "검색 신호가 있으나 뚜렷한 상승·정점 기준에 미달"
