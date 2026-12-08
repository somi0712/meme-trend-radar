"""예시 밈 자동 선택 — 노트북 예시를 하드코딩하지 않고 실행 때마다 '안전한 것 중 가장 최신' 밈을 데이터에서 고른다.

안전 기준(둘 다 사람 검수 전 자동 판정이므로 결과에 '검수 전'을 함께 표시한다)
- v4 카탈로그: IP 가 인물·음원·캐릭터가 아니고, 민감어(비속어·조롱·혐오·이혼 등)가 없고, 맥락·IP 위험이 빨강/노랑이 아니고,
  기존 댓글 역풍 비율이 20% 미만이며, 자동 발견(검수 전) 후보가 아닌 것.
- 기존 30개(맥락 카드): 위험도 '낮음'이고 생애 단계가 지난 유행이 아닌 것.
최신 기준: v4 는 source_month → 최근 사용 영상일 → 30일 채널 수, 기존 30개는 언급 댓글 작성 시점 중앙값(작을수록 최신).
"""
import re

import pandas as pd

from config import DATA, OUT, ROOT

SENSITIVE = re.compile(r"비속어|비하|혐오|종교|이혼|조롱|욕설|민감|사망|참사|정치")
UNSAFE_IP = {"person", "music", "character"}


def _read(path, **kw):
    try:
        return pd.read_csv(path, keep_default_na=False, **kw)
    except (OSError, ValueError):
        return pd.DataFrame()


def safe_latest_v4(n=1):
    """v4 추적군에서 안전 기준을 통과한 가장 최신 밈 n개 (DataFrame, 없으면 빈 표)."""
    memes = _read(DATA / "memes.csv")
    if memes.empty:
        return memes
    timing = _read(OUT / "timing.csv")
    if not timing.empty:
        keep = [c for c in ("id", "risk", "context_risk", "ip_risk", "usage_status", "usage_latest",
                            "current_reaction_rate", "comment_n") if c in timing]
        memes = memes.merge(timing[keep], on="id", how="left")
    for col, default in (("risk", ""), ("usage_status", ""), ("usage_latest", ""), ("current_reaction_rate", "")):
        if col not in memes:
            memes[col] = default
    text = memes["name"].astype(str) + " " + memes.get("context_note", "").astype(str)
    rate = pd.to_numeric(memes["current_reaction_rate"], errors="coerce").fillna(0)
    ok = (~memes["ip"].isin(UNSAFE_IP) & ~text.str.contains(SENSITIVE) & ~memes["risk"].isin(["빨강", "노랑"])
          & rate.lt(0.2) & ~memes["source_status"].astype(str).str.contains("자동발견|탈락|보류")
          & memes["set"].eq("live"))
    if "usage_status" in memes and memes["usage_status"].ne("").any():
        ok &= memes["usage_status"].isin(["확정", "조건부"])
    pool = memes.loc[ok].copy()
    pool["_n30"] = pd.to_numeric(pool.get("comment_n", 0), errors="coerce").fillna(0)
    return pool.sort_values(["source_month", "usage_latest", "_n30"], ascending=False).head(n)


def safe_latest_legacy(life, cards, n=1):
    """기존 30개 중 위험도 '낮음'이고 지난 유행이 아닌 가장 최신 밈의 데이터 키 목록."""
    low = set(cards.loc[(cards.종류 == "밈") & (cards.위험도 == "낮음"), "데이터 키"])
    pool = life[life.유행어.isin(low) & ~life.단계.astype(str).str.contains("지난 유행|언급 부족")]
    risk = _read(ROOT / "outputs" / "meme_risk_table.csv")
    if not risk.empty:   # 안정 기준: 언급 10건 이상, 역풍 비율 20% 미만
        calm = set(risk.loc[(risk.역풍비율.astype(float) < 0.2) & (risk.언급.astype(int) >= 10), "유행어"])
        if not pool[pool.유행어.isin(calm)].empty:
            pool = pool[pool.유행어.isin(calm)]
    if pool.empty:       # 조건을 만족하는 밈이 없으면 위험도 낮음 중 가장 최신으로 완화
        pool = life[life.유행어.isin(low) & ~life.단계.astype(str).str.contains("언급 부족")]
    return pool.sort_values("중앙_경과일").유행어.head(n).tolist()


def describe(frame):
    """선택 결과를 노트북에 보여줄 한 줄 요약."""
    if frame is None or len(frame) == 0:
        return "안전 기준을 통과한 최신 밈이 없어 예시를 생략합니다."
    r = frame.iloc[0]
    return (f"예시 밈: {r['name']} (출처월 {r.get('source_month', '')}, 최근 사용 {r.get('usage_latest', '') or '미확인'}) "
            "· 자동 안전 판정, 사람 검수 전")


# ───────── 예시용 "최신 + 안정" 밈 ─────────
STABLE_PATH = ROOT / "outputs" / "example_meme.json"
MIN_REACTIONS = 10   # 직접 언급 댓글이 이보다 적으면 역풍 비율을 안정 근거로 쓰지 않는다
REQUIRED = ["위험 초록", f"반응 {MIN_REACTIONS}건+"]   # 완화하지 않는 조건
RELAXABLE = ["안전(IP·민감어·위험)", "사용 확정", "역풍<20%", "댓글 100+", "하락 아님", "검색량 유지"]
CHECKS = REQUIRED + RELAXABLE


def stability_table():
    """추적 밈마다 안정 기준 통과 여부를 계산한 표 (이번에 수집한 timing.csv·live_timeline.csv 기준)."""
    from config import THRESHOLDS
    memes = _read(DATA / "memes.csv")
    timing = _read(OUT / "timing.csv")
    timeline = _read(OUT / "live_timeline.csv")
    if memes.empty or timing.empty:
        return pd.DataFrame()
    t = memes.loc[memes["set"].eq("live")].merge(
        timing[["id", "stage", "badge", "risk", "usage_status", "usage_latest", "comment_n",
                "current_reaction_n", "current_reaction_rate"]], on="id", how="left")
    recent, trend = {}, {}
    if not timeline.empty:
        timeline["S"] = pd.to_numeric(timeline.S, errors="coerce")
        for meme_id, g in timeline.loc[timeline.audience.eq("all")].groupby("id"):
            s = g.sort_values("date").S.tail(28)
            prev, last = s.iloc[:-7].mean(), s.iloc[-7:].mean()
            recent[meme_id] = s.mean()
            trend[meme_id] = last / prev if prev > 0 else float("nan")
    t["S28"] = t.id.map(recent)
    t["최근7일/이전21일"] = t.id.map(trend)
    text = t["name"].astype(str) + " " + t.get("context_note", "").astype(str)
    rate = pd.to_numeric(t.current_reaction_rate, errors="coerce").fillna(0)
    comments = pd.to_numeric(t.comment_n, errors="coerce").fillna(0)
    t["안전(IP·민감어·위험)"] = (~t.ip.isin(UNSAFE_IP) & ~text.str.contains(SENSITIVE) & ~t.risk.isin(["빨강", "노랑"])
                           & ~t.source_status.astype(str).str.contains("자동발견|탈락|보류"))
    t["위험 초록"] = t.risk.eq("초록")
    t[REQUIRED[1]] = pd.to_numeric(t.current_reaction_n, errors="coerce").fillna(0).ge(MIN_REACTIONS)
    t["사용 확정"] = t.usage_status.eq("확정")
    t["댓글 100+"] = comments.ge(100)
    t["역풍<20%"] = rate.lt(0.2)
    t["검색량 유지"] = t.S28.ge(THRESHOLDS["rise_level"])
    t["하락 아님"] = ~t.stage.isin(["하락", "보류"]) & t["최근7일/이전21일"].ge(0.85)
    return t


def pick_stable(table):
    """초록·반응 데이터 조건은 지키고, 나머지는 뒤쪽부터 완화한다. 남은 후보는 통과 기준이 많은 것 → 최신 → 검색량 순."""
    t = table.loc[table[REQUIRED].all(axis=1)]
    if t.empty:
        return None, t
    for n in range(len(RELAXABLE), -1, -1):
        pool = t.loc[t[RELAXABLE[:n]].all(axis=1)]
        if len(pool):
            break
    pool = pool.assign(n_passed=pool[RELAXABLE].sum(axis=1))
    return pool.sort_values(["n_passed", "source_month", "S28", "comment_n"], ascending=False).iloc[0], pool


def latest_stable(save=True):
    """예시 밈을 고른다. 초록이면서 반응 데이터가 있는 밈이 없으면 None (완화하지 않는다)."""
    t = stability_table()
    if t.empty:
        return None
    r, pool = pick_stable(t)
    if r is None:
        if save:
            STABLE_PATH.unlink(missing_ok=True)
        return None
    info = {"id": r.id, "name": r["name"], "source_month": r.source_month, "usage_latest": r.usage_latest,
            "stage": r.stage, "badge": r.badge, "risk": r.risk, "comment_n": float(r.comment_n or 0),
            "S28": None if pd.isna(r.S28) else float(r.S28),
            "reaction_n": float(r.current_reaction_n), "reaction_rate": float(r.current_reaction_rate),
            "passed": [c for c in CHECKS if r[c]], "relaxed": [c for c in RELAXABLE if not r[c]],
            "candidates": pool["name"].tolist()}
    if save:
        import json
        STABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STABLE_PATH.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return info


def describe_stable(info):
    if not info:
        return f"위험 초록이면서 직접 언급 댓글이 {MIN_REACTIONS}건 이상인 밈이 없어 예시를 생략합니다."
    text = (f"예시 밈(최신·안정): {info['name']} · 출처월 {info['source_month']} · 단계 {info['stage']} · 배지 {info['badge']} "
            f"· 위험 {info['risk']} · 댓글 {info['comment_n']:.0f}건 · 직접 언급 {info['reaction_n']:.0f}건 중 역풍 예측 "
            f"{info['reaction_rate']:.1%} · 통과 기준 {', '.join(info['passed'])}")
    if info["relaxed"]:
        text += f" · ⚠ 통과하지 못한 기준: {', '.join(info['relaxed'])}"
    return text + " · 자동 판정, 사람 검수 전"
