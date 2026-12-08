import numpy as np
import pandas as pd

from config import THRESHOLDS


def screen(series):
    if len(series) < 60 or series.S.notna().mean() < 0.8:
        return "일간 관측 부족"
    period = series.loc[series.date.between("2025-10-01", "2026-08-31")]
    if period.S.dropna().empty:
        return "검증 기간 내 데이터 없음"
    peak = period.loc[period.S.idxmax()]
    if peak.S < THRESHOLDS["rise_level"]:
        return "정점 수준 부족"
    if (series.loc[series.date.gt(peak.date), "S"].cummax().max() > peak.S * 1.05
            and series.loc[series.date.gt("2026-08-31"), "S"].max() > peak.S * 1.05):
        return "검증 기간 이후 더 높은 정점"
    later = series.loc[series.date.ge(peak.date + pd.Timedelta(days=14)), "S"]
    if len(later) < 14 or not later.rolling(7).mean().le(peak.S * THRESHOLDS["fall_ratio"]).any():
        return "정점 후 지속 하락 미관측"
    return ""


def retrospective(series):
    result = series.copy()
    peak = result.S.max()
    peak_day = result.loc[result.S.idxmax(), "date"]
    fraction = result.S / peak
    after = result.date.gt(peak_day)
    rebounding = (after & result.prior_low.lt(THRESHOLDS["fall_ratio"]) &
                  result.G.ge(THRESHOLDS["rise_growth"]) & fraction.ge(0.35))
    result["H_star"] = peak
    result["H_ratio"] = fraction
    result["peak_day"] = peak_day
    result["actual"] = np.select(
        [result.S.isna(), rebounding, fraction.ge(THRESHOLDS["peak_ratio"]),
         after & fraction.le(THRESHOLDS["fall_ratio"]), ~after & fraction.ge(0.25)],
        ["보류", "재소비", "정점", "하락", "상승"], default="태동",
    )
    result.loc[result.S.le(0), "actual"] = "보류"
    return result
