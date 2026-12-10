from types import SimpleNamespace

import pandas as pd

from config import DATA, NAVER_LAG_DAYS, THRESHOLDS
from src import instagram, tiktok
from src.classifier import classify
from src.evidence import evidence, evidence_tables
from src.features import features
from src.normalize import normalize_series
from src.ranking import top5
from src.risk import assess
from src.timing import badge

CHANNEL_ORDER = {"context": 0, "meaning": 1, "general": 2}


def save(frame, path):
    frame.to_csv(path, index=False, encoding="utf-8-sig")


def timeline(raw):
    normalized = normalize_series(raw)
    frames = []
    for (meme_id, audience), group in normalized.groupby(["id", "audience"]):
        # Use the same channel for the full series, including historical prediction dates.
        channel = min(group.channel.unique(), key=CHANNEL_ORDER.get)
        series = group.loc[group.channel.eq(channel)].set_index("date").sort_index()
        indicators = features(series.L)
        indicators["quality_hold"] = (
            series.primary_zero.rolling(28, min_periods=7).mean().gt(THRESHOLDS["anchor_zero_max"]) |
            series.anchor_error.rolling(28, min_periods=7).median().gt(THRESHOLDS["anchor_error_max"])
        )
        frames.append(indicators.assign(id=meme_id, audience=audience, channel=channel).reset_index())
    if not frames:
        return pd.DataFrame(columns=["id", "audience", "date", "S", "G"])
    return pd.concat(frames, ignore_index=True)


def signals(memes, history, end, path, *, demo=False, rise_level=None):
    if demo:
        states = {key: "상승" for key in memes.id.iloc[::2]}
        discovery = pd.DataFrame(columns=["date", "id", "tag", "state", "source_url"])
        insta = pd.DataFrame(columns=["date", "id", "tag", "kind", "note", "source_url"])
        tables = None
        confirmed = {}
    else:
        states, discovery = tiktok.signals(pd.read_csv(DATA / "tiktok_manual.csv"), end)
        insta = instagram.evidence(pd.read_csv(DATA / "instagram_manual.csv"))
        insta = insta.loc[pd.to_datetime(insta.date, errors="coerce").le(end)]
        tables = evidence_tables()
        overrides = pd.read_csv(DATA / "risk_overrides.csv").fillna("")
        overrides = overrides.loc[overrides.status.eq("확정") &
                                  pd.to_datetime(overrides.date, errors="coerce").le(
                                      end + pd.Timedelta(days=NAVER_LAG_DAYS))].sort_values("date")
        confirmed = {row.id: row for row in overrides.itertuples()
                     if row.context in {"빨강", "노랑", "초록", "회색"}
                     and row.ip in {"빨강", "노랑", "초록", "회색"} and row.reason}
    latest = history.loc[history.date.eq(end)].set_index(["id", "audience"])
    rows = []
    for meme in memes.itertuples():
        base = latest.loc[(meme.id, "all")] if (meme.id, "all") in latest.index else None
        target = latest.loc[(meme.id, "women25_34")] if (meme.id, "women25_34") in latest.index else None
        stage, reason = classify(base, rise_level) if base is not None else ("보류", "기준일 데이터 없음")
        target_stage = classify(target, rise_level)[0] if target is not None else "보류"
        multiple = (base is not None and target is not None and base.S > 0
                    and target.B > 0 and base.B > 0
                    and (target.S / target.B) / (base.S / base.B) >= THRESHOLDS["target_multiple"])
        facts = evidence(meme, tables, end) if tables else dict(card=None, backlash_n=0, backlash_rate=None,
                   usage_status="", usage_latest="", usage_urls="", comment_n=0, legacy_stage="",
                   current_reaction_n=0, current_reaction_rate=None)
        override = confirmed.get(meme.id)
        if demo and int(meme.id[1:]) % 6 != 0:
            override = SimpleNamespace(context="초록", ip="초록" if meme.ip == "original" else "노랑",
                                       reason="합성 검수 기록")
        context, ip, risk, risk_reason = assess(meme._asdict(), facts, override)
        card = facts.pop("card")
        tt = states.get(meme.id, "미관측")
        rows.append(dict(id=meme.id, name=meme.name, date=str(end.date()), demo=demo,
                         stage=stage, reason=reason, S=base.S if base is not None else None,
                         G=base.G if base is not None else None, target_stage=target_stage,
                         tiktok=tt, context_risk=context, ip_risk=ip, risk=risk, risk_reason=risk_reason,
                         card_id=card[0] if card else "", badge=badge(stage, target_stage, multiple, tt, risk),
                         industries=meme.industries, fit=meme.fit, **facts))
    result = pd.DataFrame(rows)
    save(discovery, path / "tiktok_discovery.csv")
    save(insta, path / "instagram_evidence.csv")
    save(result, path / "timing.csv")
    save(result[["id", "name", "date", "context_risk", "ip_risk", "risk", "risk_reason"]],
         path / "risk.csv")
    save(top5(result), path / "top5.csv")
    return result
