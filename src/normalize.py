import numpy as np
import pandas as pd

from config import ANCHOR, ANCHOR_BACKUP, THRESHOLDS


def normalize(ratio, anchor):
    return 100 * ratio / anchor.where(anchor.gt(0))


def anchor_quality(values):
    valid = values[values.gt(0)]
    if valid.empty:
        return {"zero_rate": 1.0, "cv": np.inf, "drift": np.inf}
    first, last = values.iloc[:30].mean(), values.iloc[-30:].mean()
    return {"zero_rate": float(values.le(0).mean()),
            "cv": float(valid.std(ddof=0) / valid.mean()),
            "drift": float(abs(last / first - 1)) if first else np.inf}


def normalize_series(raw):
    keys = ["id", "audience", "channel"]
    rows = []
    for key, group in raw.groupby(keys, sort=False):
        values = group.pivot(index="date", columns="anchor", values="ratio").sort_index()
        anchors = group.pivot(index="date", columns="anchor", values="anchor_ratio").reindex(values.index)
        primary = normalize(values[ANCHOR], anchors[ANCHOR])
        backup = normalize(values[ANCHOR_BACKUP], anchors[ANCHOR_BACKUP])
        # Compare via trailing, scale-adjusted backup. Anchor baseline must only use past days.
        factor = (primary / backup.where(backup.gt(0))).shift().rolling(28, min_periods=7).median()
        adjusted = backup * factor
        compared = (primary - adjusted).abs() / primary.where(primary.gt(0))
        rows.append(pd.DataFrame({
            **dict(zip(keys, key)), "date": values.index, "L": primary.fillna(adjusted).to_numpy(),
            "anchor_error": compared.to_numpy(), "primary_zero": anchors[ANCHOR].le(0).to_numpy(),
        }))
    return pd.concat(rows, ignore_index=True)


def quality(normalized):
    rows = []
    for key, group in normalized.groupby(["id", "audience", "channel"]):
        values = group.L.dropna()
        error = group.anchor_error.median() if group.anchor_error.notna().any() else np.nan
        zero_rate = float(values.eq(0).mean()) if len(values) else 1
        distinct = int(values[values.gt(0)].nunique())
        anchor_zero = float(group.primary_zero.mean())
        ok = zero_rate < 0.9 and distinct >= 5 and anchor_zero <= THRESHOLDS["anchor_zero_max"]
        ok = ok and pd.notna(error) and error <= THRESHOLDS["anchor_error_max"]
        rows.append(dict(zip(["id", "audience", "channel"], key), zero_rate=zero_rate,
                         distinct_positive=distinct, anchor_zero_rate=anchor_zero,
                         cross_anchor_error=error, status="ok" if ok else "점검"))
    return pd.DataFrame(rows)
