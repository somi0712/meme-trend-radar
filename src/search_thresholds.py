"""v4 타이밍 단계 규칙의 임계값 탐색. 사후 정답(H*)은 기본 임계값으로 고정하고, 분류 규칙의 임계값만 바꾼다."""
import itertools

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from config import THRESHOLDS
from src.classifier import classify

GRID = {"rise_growth": [0.08, 0.12, 0.18, 0.25, 0.35, 0.5], "fall_growth": [-0.05, -0.1, -0.15, -0.25, -0.4],
        "peak_ratio": [0.7, 0.75, 0.8, 0.85, 0.9], "fall_ratio": [0.35, 0.45, 0.55, 0.65, 0.75],
        "rise_level": [0.01, 0.05, 0.1, 0.2]}


def search(screening, groups):
    splits = {}
    for split in ("calibration", "evaluation"):
        ids = screening.loc[screening.included & screening.split.eq(split), "id"]
        frames = [groups[i].loc[groups[i].date.dt.dayofweek.eq(6)] for i in ids]
        splits[split] = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    saved = dict(THRESHOLDS)
    rows = []
    try:
        records = {k: v.to_dict("records") for k, v in splits.items()}
        for values in itertools.product(*GRID.values()):
            THRESHOLDS.update(zip(GRID, values))
            row = dict(zip(GRID, values))
            for split, frame in splits.items():
                if frame.empty:
                    row[f"{split}_f1"] = row[f"{split}_acc"] = np.nan
                    continue
                pred = [classify(r)[0] for r in records[split]]
                row[f"{split}_f1"] = f1_score(frame.actual, pred, average="macro", labels=sorted(set(frame.actual)), zero_division=0)
                row[f"{split}_acc"] = accuracy_score(frame.actual, pred)
            rows.append(row)
    finally:
        THRESHOLDS.clear()
        THRESHOLDS.update(saved)
    res = pd.DataFrame(rows)
    res["off_default"] = sum((res[k] != saved[k]).astype(int) for k in GRID)
    res = res.sort_values(["calibration_f1", "calibration_acc", "off_default"], ascending=[False, False, True]).reset_index(drop=True)
    default = res.loc[res.off_default.eq(0)].iloc[0]
    counts = {k: (0 if v.empty else v.id.nunique()) for k, v in splits.items()}
    return res, default, counts
