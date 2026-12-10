import pandas as pd


def features(level):
    s = level.rolling(7, min_periods=7).mean()
    prev = s.shift(3)
    g = (s - prev) / prev.clip(lower=0.001)
    peak = s.cummax()
    return pd.DataFrame({"L": level, "S": s, "G": g, "A": g - g.shift(3),
                         "Q": s / peak.where(peak.gt(0)),
                         "P": s / s.rolling(28, min_periods=7).max().replace(0, float("nan")),
                         "B": s.shift(7).rolling(56, min_periods=14).median(),
                         "prior_low": (s / peak.where(peak.gt(0))).shift(3).rolling(14).min()})
