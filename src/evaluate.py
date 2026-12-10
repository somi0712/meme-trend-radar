import numpy as np
import pandas as pd

from src.classifier import STAGES, classify
from src.retrospective import retrospective, screen


def screen_groups(timeline, historical):
    rows, groups = [], {}
    for meme in historical.itertuples():
        subset = timeline.loc[timeline.id.eq(meme.id) & timeline.audience.eq("all")].copy()
        reason = screen(subset)
        rows.append({"id": meme.id, "name": meme.name, "included": not reason, "reason": reason,
                     "split": meme.split})
        if not reason:
            groups[meme.id] = retrospective(subset)
    return pd.DataFrame(rows, columns=["id", "name", "included", "reason", "split"]), groups


def calibrate(screening, groups):
    ids = screening.loc[screening.included & screening.split.eq("calibration"), "id"]
    levels = [group.loc[group.actual.eq("상승"), "S"] for key, group in groups.items() if key in set(ids)]
    if levels and not (values := pd.concat(levels)).empty:
        return float(values.quantile(0.25))
    return None


def evaluate(screening, groups, rise_level=None):
    evaluation_ids = set(screening.loc[screening.included & screening.split.eq("evaluation"), "id"])
    frames, delays, lead_times = [], [], []
    for key in sorted(evaluation_ids):
        subset = groups[key].copy()
        subset["predicted"] = [classify(row, rise_level)[0] for row in subset.to_dict("records")]
        weekly = subset.loc[subset.date.dt.dayofweek.eq(6)].copy()
        frames.append(weekly)
        actual_peak = subset.peak_day.iloc[0]
        peak_days = weekly.loc[weekly.predicted.eq("정점"), "date"]
        if not peak_days.empty:
            delays.append((peak_days.iloc[(peak_days - actual_peak).abs().argmin()] - actual_peak).days)
        falls = weekly.loc[weekly.actual.eq("하락"), "date"]
        warnings = weekly.loc[weekly.predicted.eq("하락") & weekly.date.ge(actual_peak), "date"]
        if not falls.empty and not warnings.empty:
            lead_times.append((falls.iloc[0] - warnings.iloc[0]).days)
    columns = ["id", "date", "S", "actual", "predicted", "H_star", "H_ratio", "peak_day"]
    scored = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=columns)
    matrix = pd.crosstab(scored.actual, scored.predicted).reindex(index=STAGES, columns=STAGES, fill_value=0)
    recommended = scored.predicted.isin(["상승", "정점", "재소비"])
    metrics = {
        "evaluation_memes": len(evaluation_ids), "weeks": len(scored),
        "accuracy": float(scored.actual.eq(scored.predicted).mean()) if len(scored) else None,
        "peak_delay_days_median": float(np.median(delays)) if delays else None,
        "peak_delay_n": len(delays),
        "fall_warning_lead_days_median": float(np.median(lead_times)) if lead_times else None,
        "fall_warning_n": len(lead_times),
        "late_recommendation_rate": float(scored.loc[recommended, "actual"].eq("하락").mean())
        if recommended.any() else None,
        "recommendation_n": int(recommended.sum()),
    }
    return scored, matrix, metrics


def manual_score(sheet):
    votes = sheet[["rater_1", "rater_2", "rater_3"]].fillna("").apply(lambda col: col.str.strip())
    invalid = set(votes.to_numpy().ravel()) - {*STAGES, ""}
    if invalid:
        raise ValueError(f"허용되지 않는 라벨 {sorted(invalid)}")
    votes = votes.loc[votes.ne("").all(axis=1)]
    if votes.empty:
        return {"items": 0, "fleiss_kappa": None}
    counts = np.column_stack([(votes == stage).sum(axis=1) for stage in STAGES])
    observed = ((counts ** 2).sum(axis=1) - 3).mean() / 6
    expected = ((counts.sum(axis=0) / counts.sum()) ** 2).sum()
    return {"items": len(votes), "fleiss_kappa": float((observed - expected) / (1 - expected))
            if expected < 1 else None}
