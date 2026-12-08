import pandas as pd

from config import THRESHOLDS


def signals(rows, end):
    rows = rows.copy()
    rows["date"] = pd.to_datetime(rows.date, errors="coerce")
    source = rows.source_url.fillna("").str.startswith("https://ads.tiktok.com/")
    recent = rows.loc[source & rows.date.between(end - pd.Timedelta(days=THRESHOLDS["tiktok_max_age"]), end)]
    recent = recent.sort_values("date")
    known = recent.loc[recent.id.fillna("").ne("")].drop_duplicates("id", keep="last")
    return known.set_index("id").state.to_dict(), recent.loc[recent.id.fillna("").eq("")]
