"""노트북 공용 시각화 — 산출물 CSV 를 읽어 그림을 만들고 figures/ 에 저장한 뒤 노트북에 표시한다.

각 함수는 필요한 파일이 없으면 안내만 출력하고 넘어간다(노트북이 중간에 멈추지 않게).
"""
import matplotlib

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

from config import DATA, OUT, ROOT

FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)
for _f in ("Malgun Gothic", "Noto Sans CJK JP", "NanumGothic", "AppleGothic"):
    if any(_f == x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = _f
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 100

RISK_COLOR = {"초록": "#2e9e5b", "노랑": "#e6b422", "빨강": "#d64545", "회색": "#9aa0a6"}
STAGE_ORDER = ["태동", "상승", "정점", "하락", "보류"]


def _csv(path, **kw):
    try:
        return pd.read_csv(path, **kw)
    except (OSError, ValueError):
        print(f"(건너뜀) 파일이 없습니다: {path}")
        return pd.DataFrame()


def _save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=130, bbox_inches="tight")
    plt.show()
    plt.close(fig)
    print("저장:", f"figures/{name}.png")


def candidates():
    """00: 후보 밈의 출처월·IP 유형·상태 분포."""
    m = _csv(DATA / "memes.csv", keep_default_na=False)
    if m.empty:
        return
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.2))
    m.source_month.replace("", "미상").value_counts().sort_index().plot.bar(ax=ax[0], color="#4c78a8")
    ax[0].set_title("출처월별 후보 수"); ax[0].set_xlabel("")
    m.ip.replace("", "미상").value_counts().plot.barh(ax=ax[1], color="#f58518")
    ax[1].set_title("IP 유형 (person·music·character 는 안전 예시에서 제외)")
    st = m.source_status.astype(str).str.extract(r"^([^(]+)")[0].str.strip().value_counts()
    st.plot.barh(ax=ax[2], color="#54a24b"); ax[2].set_title("선정 상태")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    _save(fig, "10_candidates_overview")


def collection():
    """01: 댓글 수집량·영상 사용 증거·주간 유튜브 언급량."""
    t = _csv(OUT / "timing.csv")
    w = _csv(OUT / "youtube_weekly.csv")
    if t.empty:
        return
    fig, ax = plt.subplots(1, 3, figsize=(18, 5.5))
    d = t.sort_values("comment_n")
    ax[0].barh(d.name, d.comment_n, color="#4c78a8"); ax[0].set_title("밈별 수집 댓글 수")
    u = t.usage_status.fillna("미확인").value_counts()
    ax[1].pie(u.values, labels=u.index, autopct="%1.0f%%", startangle=90,
              colors=["#54a24b", "#f2cf5b", "#bab0ac", "#e45756", "#79706e"][:len(u)])
    ax[1].set_title("광고 사용 증거 상태(usage_status)")
    if not w.empty:
        names = t.set_index("id").name
        piv = w.pivot_table(index="week_start", columns="id", values="mentions", aggfunc="sum")
        top = piv.sum().sort_values(ascending=False).head(8).index
        for c in top:
            ax[2].plot(piv.index, piv[c], marker="o", ms=3, label=names.get(c, c))
        ax[2].legend(fontsize=7, ncol=2); ax[2].tick_params(axis="x", rotation=45)
        ax[2].set_title("주간 유튜브 언급(상위 8)")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    _save(fig, "11_collection_overview")


def naver(top=8, audience="all", channel="context"):
    """01: 네이버 데이터랩 검색량 시계열(앵커 '날씨' 정규화 후 L)과 목표층 대비."""
    tl = _csv(OUT / "live_timeline.csv", parse_dates=["date"])
    t = _csv(OUT / "timing.csv")
    if tl.empty or t.empty:
        return
    names = t.set_index("id").name
    fig, ax = plt.subplots(1, 2, figsize=(17, 5))
    sub = tl[(tl.audience == audience) & (tl.channel == channel)]
    order = sub.groupby("id").L.sum().sort_values(ascending=False).head(top).index
    for i in order:
        s = sub[sub.id == i].set_index("date").L.rolling(7, min_periods=1).mean()
        ax[0].plot(s.index, s.values, label=names.get(i, i), lw=1.6)
    ax[0].set_title(f"검색 수준 L (7일 평균, 상위 {top}, {audience}/{channel})")
    ax[0].legend(fontsize=7, ncol=2); ax[0].tick_params(axis="x", rotation=30)
    heat = (tl[(tl.channel == channel) & (tl.audience == audience)]
            .assign(m=lambda d: d.date.dt.to_period("M").astype(str))
            .pivot_table(index="id", columns="m", values="L", aggfunc="mean").loc[order])
    heat.index = [names.get(i, i) for i in heat.index]
    im = ax[1].imshow(heat.values, aspect="auto", cmap="YlOrRd")
    ax[1].set_xticks(range(len(heat.columns)), heat.columns, rotation=45, fontsize=7)
    ax[1].set_yticks(range(len(heat.index)), heat.index, fontsize=8)
    ax[1].set_title("월별 평균 검색 수준 히트맵"); fig.colorbar(im, ax=ax[1], shrink=0.8)
    for a in ax[:1]:
        a.spines[["top", "right"]].set_visible(False)
    _save(fig, "12_naver_trend")


def stage_risk():
    """03·06: 생애주기 단계 × 위험 신호등, 신호 S–성장 G 산점도."""
    t = _csv(OUT / "timing.csv")
    if t.empty:
        return
    fig, ax = plt.subplots(1, 3, figsize=(18, 5.2))
    ct = pd.crosstab(t.stage, t.risk).reindex(index=[s for s in STAGE_ORDER if s in set(t.stage)],
                                              columns=[c for c in RISK_COLOR if c in set(t.risk)]).fillna(0)
    ct.plot.bar(stacked=True, ax=ax[0], color=[RISK_COLOR[c] for c in ct.columns], rot=0)
    ax[0].set_title("단계별 위험 신호등"); ax[0].set_xlabel("")
    for r in t.itertuples():
        ax[1].scatter(r.S, r.G, s=40 + 0.15 * (r.comment_n or 0), color=RISK_COLOR.get(r.risk, "#999"), alpha=.8,
                      edgecolor="k", lw=.4)
        if r.S > t.S.quantile(.7) or abs(r.G) > t.G.abs().quantile(.85):
            ax[1].annotate(r.name, (r.S, r.G), fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax[1].axhline(0, color="#888", lw=.6); ax[1].set_xlabel("신호 수준 S"); ax[1].set_ylabel("성장률 G")
    ax[1].set_title("검색 수준 vs 성장 (점 크기=댓글 수, 색=위험)")
    t.badge.fillna("없음").value_counts().plot.barh(ax=ax[2], color="#72b7b2"); ax[2].set_title("판정 배지")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    _save(fig, "13_stage_risk")


def reactions():
    """04: 현재 댓글 반응(역풍 후보) 비율."""
    t = _csv(OUT / "timing.csv")
    if t.empty or "current_reaction_rate" not in t:
        return
    d = t.dropna(subset=["current_reaction_rate"]).sort_values("current_reaction_rate")
    if d.empty:
        return
    fig, ax = plt.subplots(1, 2, figsize=(15, 6))
    ax[0].barh(d.name, d.current_reaction_rate, color=[RISK_COLOR.get(r, "#999") for r in d.risk])
    ax[0].axvline(0.2, color="k", ls="--", lw=.8); ax[0].text(0.205, 0, "안전 예시 기준 20%", fontsize=8)
    ax[0].set_title("밈별 현재 역풍 반응 비율")
    ax[1].scatter(d.comment_n, d.current_reaction_rate, c=[RISK_COLOR.get(r, "#999") for r in d.risk], edgecolor="k")
    ax[1].set_xlabel("수집 댓글 수"); ax[1].set_ylabel("역풍 반응 비율"); ax[1].set_title("표본 크기와 역풍 비율")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    _save(fig, "14_reactions")


def verdicts():
    """06: 기존 30개 유행어 판정 분포."""
    v = _csv(ROOT / "outputs" / "06_meme_verdicts.csv")
    if v.empty:
        return
    fig, ax = plt.subplots(1, 1, figsize=(6, 4))
    c = v.판정.value_counts()
    ax.bar(c.index, c.values, color="#4c78a8"); ax.set_title("유행어 판정 분포")
    for i, n in enumerate(c.values):
        ax.text(i, n + .1, str(n), ha="center")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, "15_verdicts")


def summary():
    """08: 통합 평가 지표."""
    s = _csv(ROOT / "outputs" / "08_integrated_summary.csv")
    if s.empty:
        return
    s = s.assign(v=pd.to_numeric(s["값"], errors="coerce")).dropna(subset=["v"])
    fig, ax = plt.subplots(figsize=(9, 0.5 * len(s) + 1.5))
    ax.barh(s["영역"] + " · " + s["지표"], s.v, color="#4c78a8"); ax.invert_yaxis()
    ax.set_title("통합 평가 요약")
    for i, x in enumerate(s.v):
        ax.text(x, i, f" {x:.3g}", va="center", fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, "16_integrated_summary")
