import numpy as np
import pandas as pd

from config import ANCHOR, ANCHOR_BACKUP, DAYS


def build(end):
    rng = np.random.default_rng(42)
    dates = pd.date_range(end - pd.Timedelta(days=DAYS - 1), end)
    t = np.arange(DAYS)
    memes, frames = [], []
    for index in range(50):
        live = index < 30
        meme_id = f"D{index + 1:02}"
        name = f"합성밈 {index + 1:02}"
        memes.append(dict(id=meme_id, name=name, aliases="", set="live" if live else "backtest",
                          split="calibration" if 30 <= index < 37 else "evaluation",
                          context=name, meaning="", general="", industries="카페|뷰티",
                          fit=round(0.55 + index % 5 * 0.1, 2), ip="original" if index % 7 else "music",
                          legacy_key="", source_id="", context_note="합성 자료"))
        peak = 320 + index % 5 * 14 if live else 120 + (index * 7) % 88
        shape = rng.uniform(0.005, 0.012, DAYS) + (0.18 + index % 5 * 0.16) * np.exp(-((t - peak) / 26) ** 2)
        if index % 5 == 1:
            shape += 0.3 * np.exp(-((t - 378) / 18) ** 2)
        for audience, multiplier in (("all", 1), ("women25_34", 1 + index % 4 * 0.25)):
            for anchor, scale in ((ANCHOR, 60), (ANCHOR_BACKUP, 84)):
                frames.append(pd.DataFrame(dict(date=dates, id=meme_id, audience=audience, channel="context",
                                                anchor=anchor, ratio=shape * multiplier * 0.6,
                                                anchor_ratio=scale)))
    return pd.DataFrame(memes), pd.concat(frames, ignore_index=True)
