"""노트북 00~08 의 추가 시각화. 모두 이번 실행의 산출물로 그리며 figures/max/ 에 저장한다."""
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import DATA, OUT, ROOT
from src import viz  # noqa: F401  (한글 글꼴 설정)
from src.live import latest_raw, latest_usage_dir

FIG = ROOT / "figures" / "max"
SEARCH = ROOT / "outputs" / "search"
FIG.mkdir(parents=True, exist_ok=True)
# 발표용 표시 이름 (판정 규칙·CSV 값은 그대로)
LABEL = {"태동": "상승 초입", "하락": "정점 이후", "보류": "관찰 중", "판정 보류": "적기 대기"}
lab = lambda x: x.map(lambda v: LABEL.get(v, v)) if hasattr(x, "map") else LABEL.get(x, x)
C = ["#4c78a8", "#f58518", "#54a24b", "#e45756", "#72b7b2", "#b279a2", "#ff9da6", "#9d755d", "#bab0ac", "#eeca3b"]


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=120, bbox_inches="tight")
    plt.show(); plt.close(fig)
    print("저장:", f"figures/max/{name}.png")


def _grid(n, cols=3, w=5.6, h=3.8):
    rows = int(np.ceil(n / cols))
    fig, ax = plt.subplots(rows, cols, figsize=(w * cols, h * rows), squeeze=False)
    for a in ax.ravel()[n:]:
        a.axis("off")
    return fig, ax.ravel()[:n]


def heat(ax, table, title, fmt="{:.2f}", cmap="YlGnBu", annotate=True, fig=None):
    values = table.to_numpy(dtype=float)
    im = ax.imshow(values, aspect="auto", cmap=cmap)
    ax.set_xticks(range(table.shape[1]), table.columns, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(table.shape[0]), table.index, fontsize=8)
    ax.set_title(title)
    if annotate and values.size <= 220:
        mid = (np.nanmax(values) + np.nanmin(values)) / 2
        for (i, j), v in np.ndenumerate(values):
            if np.isfinite(v):
                ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=7, color="white" if v > mid else "black")
    (fig or ax.figure).colorbar(im, ax=ax, shrink=0.8)


def names():
    return pd.read_csv(DATA / "memes.csv", keep_default_na=False).set_index("id")["name"]


# ───────── 00 ─────────
def s00():
    d = pd.read_csv(ROOT / "outputs" / "00_live_discovery.csv")
    new = d.loc[~d.in_catalog.astype(bool)].head(30)
    fig, ax = plt.subplots(1, 3, figsize=(19, 7))
    ax[0].barh(new.tag, new.channels, color=C[0]); ax[0].invert_yaxis(); ax[0].set_title("카탈로그 밖 신규 해시태그 TOP30 (채널 수)")
    ax[1].scatter(d.channels + np.random.default_rng(0).uniform(-.2, .2, len(d)), d.videos, s=14, alpha=.5,
                  c=np.where(d.in_catalog.astype(bool), C[3], C[0]))
    ax[1].set(xlabel="채널 수", ylabel="영상 수", title="해시태그 확산 (빨강=카탈로그 안)")
    d.channels.clip(upper=15).value_counts().sort_index().plot.bar(ax=ax[2], color=C[2], logy=True)
    ax[2].set_title("해시태그의 채널 수 분포 (15+ 묶음)")
    save(fig, "00_discovery")
    folder = latest_usage_dir()
    u = pd.read_csv(folder / "memes.csv"); v = pd.read_csv(folder / "videos.csv"); c = pd.read_csv(folder / "comments.csv")
    fig, ax = _grid(6, 3, 6, 6)
    s = u.sort_values("30일_채널수")
    ax[0].barh(s.밈명, s["30일_채널수"], color=C[0]); ax[0].axvline(3, ls="--", c="k"); ax[0].set_title("최근 30일 사용 채널 수 (3=확정)")
    s = u.sort_values("30일_영상수(제목일치)")
    ax[1].barh(s.밈명, s["30일_영상수(제목일치)"], color=C[1]); ax[1].set_title("최근 30일 영상 수(제목 일치)")
    cc = c.groupby("밈명").size().sort_values()
    ax[2].barh(cc.index, cc.values, color=C[2]); ax[2].set_title(f"밈별 수집 댓글 (총 {len(c):,})")
    views = v.groupby("밈명")["조회수"].sum().sort_values()
    ax[3].barh(views.index, views.values, color=C[4]); ax[3].set_xscale("log"); ax[3].set_title("밈별 영상 조회수 합(로그)")
    ax[4].hist(v.age_days, bins=30, color=C[5]); ax[4].set_title("수집 영상의 업로드 경과일")
    ax[5].scatter(v["조회수"] + 1, v["영상_댓글수"] + 1, s=10, alpha=.4); ax[5].set(xscale="log", yscale="log", xlabel="조회수", ylabel="댓글 수", title="조회수 × 댓글 수")
    save(fig, "00_usage")


# ───────── 01 ─────────
def s01():
    r = pd.read_csv(latest_raw())
    fig, ax = _grid(6)
    pd.crosstab(r.seg, r.source).plot.bar(stacked=True, ax=ax[0], rot=0); ax[0].set_title(f"세그먼트 × 수집 출처 (총 {len(r):,}건)")
    r.groupby("source").video_id.nunique().plot.bar(ax=ax[1], color=C[1], rot=0); ax[1].set_title("영상 수")
    ax[2].hist(r.groupby("video_id").size(), bins=40, color=C[2]); ax[2].set_title("영상당 댓글 수")
    ax[3].hist(r.text.astype(str).str.len().clip(upper=300), bins=50, color=C[4]); ax[3].set_title("댓글 길이(300자에서 자름)")
    likes = pd.to_numeric(r.likes.astype(str).str.replace(",", "").str.extract(r"(\d+)")[0], errors="coerce").fillna(0)
    ax[4].hist(np.log10(likes + 1), bins=40, color=C[5]); ax[4].set(title="좋아요 수 분포 log10(x+1)", yscale="log")
    unit = r.published.astype(str).str.extract(r"(초|분|시간|일|주|개월|년)")[0].value_counts().reindex(["초", "분", "시간", "일", "주", "개월", "년"]).fillna(0)
    unit.plot.bar(ax=ax[5], color=C[3], rot=0); ax[5].set_title("작성 시점 단위(상대 시간)")
    save(fig, "01_comments")
    tl = pd.read_csv(OUT / "live_timeline.csv", parse_dates=["date"])
    nm = names(); ids = list(tl.id.unique())
    fig, ax = _grid(len(ids), 5, 3.8, 2.4)
    for a, i in zip(ax, ids):
        for aud, color in (("all", C[0]), ("women25_34", C[3])):
            g = tl.loc[tl.id.eq(i) & tl.audience.eq(aud)].set_index("date").S
            a.plot(g.index, g.values, lw=1, color=color, label=aud)
        a.set_title(nm.get(i, i), fontsize=9); a.tick_params(labelsize=6); a.tick_params(axis="x", rotation=30)
    ax[0].legend(fontsize=6)
    save(fig, "01_naver_small_multiples")
    last = tl.loc[tl.date.ge(tl.date.max() - pd.Timedelta(days=89))]
    fig, ax = plt.subplots(1, 2, figsize=(18, 11))
    for a, aud in zip(ax, ["all", "women25_34"]):
        p = last.loc[last.audience.eq(aud)].pivot_table(index="id", columns="date", values="S")
        p = p.div(p.max(axis=1).replace(0, np.nan), axis=0)
        p.index = [nm.get(i, i) for i in p.index]; p.columns = p.columns.strftime("%m-%d")
        im = a.imshow(p.values, aspect="auto", cmap="magma")
        a.set_yticks(range(len(p)), p.index, fontsize=7); a.set_xticks(range(0, p.shape[1], 10), p.columns[::10], fontsize=7)
        a.set_title(f"최근 90일 검색 수준 (밈별 최대=1) · {aud}"); fig.colorbar(im, ax=a, shrink=.6)
    save(fig, "01_naver_heatmap")


# ───────── 02 ─────────
def s02(sensitivity):
    now = pd.read_csv(ROOT / "data" / "clean_now.csv")
    fig, ax = _grid(6)
    ax[0].hist(now.clen, bins=50, color=C[0]); ax[0].set_title(f"전처리 후 유효 글자 수 (n={len(now):,})")
    ax[1].hist(now.hangul_ratio, bins=30, color=C[1]); ax[1].set_title("한글 비율")
    pd.crosstab(now.seg, now.source).plot.bar(stacked=True, ax=ax[2], rot=0); ax[2].set_title("분석 문서: 세그먼트 × 출처")
    now.days_ago.clip(upper=2500).plot.hist(bins=50, ax=ax[3], color=C[2]); ax[3].set_title("추정 작성 경과일")
    month = pd.to_datetime(now.date, format="ISO8601").dt.to_period("Q").value_counts().sort_index()
    month.plot.bar(ax=ax[4], color=C[4]); ax[4].set_title("분기별 문서 수"); ax[4].tick_params(labelsize=6)
    for s, g in now.groupby("seg"):
        ax[5].hist(g.clen.clip(upper=150), bins=40, histtype="step", density=True, label=s)
    ax[5].legend(); ax[5].set_title("세그먼트별 길이 분포")
    save(fig, "02_clean_overview")
    fig, ax = plt.subplots(1, 3, figsize=(17, 4.5))
    for a, h in zip(ax, sorted(sensitivity.hangul.unique())):
        heat(a, sensitivity.loc[sensitivity.hangul.eq(h)].pivot(index="min_len", columns="max_len", values="문서 수"),
             f"남는 문서 수 (한글 비율 ≥ {h})", fmt="{:.0f}", fig=fig)
    save(fig, "02_filter_sensitivity")


# ───────── 03 ─────────
def s03_search(res, final):
    params = ["embedding", "n_neighbors", "n_components", "min_cluster_size", "min_samples", "method"]
    for metric in ["dbcv", "outlier_ratio", "n_topics", "silhouette"]:
        fig, ax = _grid(len(params))
        for a, p in zip(ax, params):
            keys = sorted(res[p].unique())
            a.boxplot([res.loc[res[p].eq(k), metric].dropna() for k in keys], tick_labels=keys, showfliers=False)
            a.set_title(f"{p} → {metric}"); a.tick_params(axis="x", rotation=30, labelsize=8)
        save(fig, f"03_search_{metric}")
    embs = list(res.embedding.unique())
    for x, y in [("n_neighbors", "n_components"), ("min_cluster_size", "min_samples")]:
        fig, ax = _grid(len(embs))
        for a, e in zip(ax, embs):
            heat(a, res.loc[res.embedding.eq(e)].pivot_table(index=x, columns=y, values="dbcv", aggfunc="mean"),
                 f"{e}: 평균 DBCV ({x} × {y})", fig=fig)
        save(fig, f"03_heat_{x}")
    fig, ax = plt.subplots(1, 3, figsize=(19, 5.5))
    for e, color in zip(embs, C):
        g = res.loc[res.embedding.eq(e)]
        ax[0].scatter(g.outlier_ratio, g.dbcv, s=8, alpha=.5, label=e, color=color)
        ax[1].scatter(g.n_topics.clip(1), g.silhouette, s=8, alpha=.5, label=e, color=color)
        f = final.loc[final.embedding.eq(e)]
        ax[2].scatter(f.npmi, f.ari, s=60 + 200 * f.score, label=e, color=color, edgecolor="k")
    ax[0].set(xlabel="노이즈 비율", ylabel="DBCV", title=f"전체 {len(res):,}개 설정"); ax[0].legend(fontsize=8)
    ax[1].set(xlabel="토픽 수(로그)", ylabel="실루엣", xscale="log", title="토픽 수 × 실루엣")
    ax[2].set(xlabel="NPMI 일관성", ylabel="시드 안정성 ARI", title="최종 후보 (원 크기=종합 점수)"); ax[2].legend(fontsize=8)
    ax[2].scatter(final.npmi.iloc[0], final.ari.iloc[0], marker="*", s=420, color="gold", edgecolor="k", zorder=5)
    save(fig, "03_search_scatter")
    f = final.set_index(final.apply(lambda r: f"{r.embedding} nn{r.n_neighbors} nc{r.n_components} mcs{r.min_cluster_size} ms{r.min_samples} {r.method}", axis=1))
    cols = ["npmi", "ari", "diversity", "dbcv", "silhouette", "outlier_ratio", "score"]
    fig, ax = plt.subplots(figsize=(12, 0.45 * len(f) + 2))
    norm = (f[cols] - f[cols].min()) / (f[cols].max() - f[cols].min()).replace(0, 1)
    ax.imshow(norm.values, aspect="auto", cmap="RdYlGn")
    ax.set_xticks(range(len(cols)), cols); ax.set_yticks(range(len(f)), f.index, fontsize=8)
    for (i, j), v in np.ndenumerate(f[cols].values):
        ax.text(j, i, f"{v:.3f}", ha="center", va="center", fontsize=8)
    ax.set_title("최종 후보 지표 (색=열 안 상대 크기, 위가 best)")
    save(fig, "03_search_finalists")


def s03_model(df, embeddings):
    from umap import UMAP
    xy = UMAP(n_neighbors=15, n_components=2, min_dist=0.05, metric="cosine", random_state=42, n_jobs=1).fit_transform(embeddings)
    fig, ax = plt.subplots(1, 3, figsize=(21, 7))
    noise = df.topic.values < 0
    ax[0].scatter(*xy[noise].T, s=1, c="#dddddd")
    ax[0].scatter(*xy[~noise].T, s=1.5, c=df.topic.values[~noise] % 20, cmap="tab20")
    sizes = df.topic[df.topic >= 0].value_counts()
    for t in sizes.index[:15]:
        center = np.median(xy[df.topic.values == t], axis=0)
        ax[0].text(*center, str(t), fontsize=10, weight="bold", ha="center")
    ax[0].set_title("문서 지도 (색=토픽, 숫자=상위 15개 토픽)")
    for s, color in zip(["하입", "마케팅", "역풍"], C):
        m = df.seg.values == s
        ax[1].scatter(*xy[m].T, s=1, alpha=.4, color=color, label=s)
    ax[1].legend(markerscale=6); ax[1].set_title("세그먼트 분포")
    sc = ax[2].scatter(*xy.T, s=1, c=df.days_ago.clip(upper=1500), cmap="viridis_r"); fig.colorbar(sc, ax=ax[2], label="경과일")
    ax[2].set_title("작성 시점")
    for a in ax:
        a.axis("off")
    save(fig, "03_document_map")
    fig, ax = plt.subplots(1, 2, figsize=(18, 8))
    top = df.topic[df.topic >= 0].value_counts().head(30)
    labels = df.drop_duplicates("topic").set_index("topic").label
    ax[0].barh([f"{t} {str(labels.get(t, ''))[:24]}" for t in top.index], top.values, color=C[0]); ax[0].invert_yaxis()
    ax[0].set_title("상위 30개 토픽 문서 수"); ax[0].tick_params(labelsize=8)
    sub = df[df.topic.isin(top.index[:20])]
    q = pd.cut(sub.days_ago, [-1, 30, 92, 182, 364, 730, 1e5], labels=["1개월", "3개월", "6개월", "12개월", "2년", "2년+"])
    t = pd.crosstab(sub.topic, q, normalize="index"); t.index = [f"{i} {str(labels.get(i, ''))[:18]}" for i in t.index]
    heat(ax[1], t, "상위 20개 토픽의 작성 시점 구성", fig=fig)
    save(fig, "03_topic_overview")


def s03_lifecycle():
    life = pd.read_csv(ROOT / "outputs" / "meme_word_lifecycle_now.csv")
    base = pd.read_csv(ROOT / "meme_word_lifecycle.csv")
    fig, ax = plt.subplots(1, 3, figsize=(20, 9))
    t = life.set_index("유행어")[["lift_최근", "lift_중기", "lift_과거"]]
    heat(ax[0], t, "오늘: 구간별 lift", fig=fig)
    m = life.merge(base, on="유행어", suffixes=("_오늘", "_10월"))
    y = np.arange(len(m))
    ax[1].barh(y - .2, m["lift_최근_10월"], .4, label="10월"); ax[1].barh(y + .2, m["lift_최근_오늘"], .4, label="오늘")
    ax[1].set_yticks(y, m.유행어, fontsize=8); ax[1].axvline(1, ls="--", c="gray"); ax[1].legend(); ax[1].set_title("최근 lift 변화")
    ax[2].barh(life.유행어, life.n, color=C[2]); ax[2].set_xscale("symlog"); ax[2].set_title("오늘 언급 수")
    ax[2].tick_params(labelsize=8)
    save(fig, "03_lifecycle_compare")


# ───────── 04 ─────────
def s04_search(classic, trans, curves, final):
    fig, ax = plt.subplots(1, 2, figsize=(20, 7))
    heat(ax[0], classic.pivot_table(index="feature", columns="family", values="역풍 F1", aggfunc="max"), "고전 분류기: 특징 × 계열 최고 역풍 F1 (dev CV)", fig=fig)
    heat(ax[1], classic.pivot_table(index="feature", columns="family", values="macro-F1", aggfunc="max"), "최고 macro-F1", fig=fig)
    save(fig, "04_classic_heat")
    fig, ax = _grid(6, 3, 6, 4.5)
    ax[0].scatter(classic["역풍 재현율"], classic["역풍 정밀도"], s=6, alpha=.3, c=classic["역풍 F1"]); ax[0].set(xlabel="재현율", ylabel="정밀도", title=f"고전 {len(classic):,}개 설정")
    th = classic.assign(th=classic.threshold.fillna(0)).groupby("th")[["역풍 정밀도", "역풍 재현율", "역풍 F1"]].mean()
    th.plot(ax=ax[1], marker="o"); ax[1].set_title("임계값 효과 (0=argmax, 평균)")
    keys = classic.family.unique()
    ax[2].boxplot([classic.loc[classic.family.eq(k), "역풍 F1"] for k in keys], tick_labels=keys); ax[2].tick_params(axis="x", rotation=45); ax[2].set_title("계열별 역풍 F1 분포")
    keys = classic.feature.unique()
    ax[3].boxplot([classic.loc[classic.feature.eq(k), "역풍 F1"] for k in keys], tick_labels=keys); ax[3].tick_params(axis="x", rotation=45); ax[3].set_title("특징별 역풍 F1 분포")
    lr = classic.loc[classic.family.eq("LR") & classic.threshold.isna()].copy()
    lr["C"] = lr.model.str.extract(r"C=([\d.]+)")[0].astype(float)
    for f, g in lr.groupby("feature"):
        g.groupby("C")["macro-F1"].max().plot(ax=ax[4], marker="o", ms=3, label=f)
    ax[4].set_xscale("log"); ax[4].legend(fontsize=6); ax[4].set_title("LR 의 C → macro-F1")
    top = classic.head(20)
    ax[5].barh([f"{r.feature} | {r.model} | {r.threshold}" for r in top.itertuples()], top["역풍 F1"], xerr=top.f1_std, color=C[0]); ax[5].invert_yaxis()
    ax[5].tick_params(labelsize=7); ax[5].set_title("고전 TOP20 (오차=반복 CV 표준편차)")
    save(fig, "04_classic_detail")
    fig, ax = plt.subplots(2, 3, figsize=(19, 10)); ax = ax.ravel()
    heat(ax[0], trans.pivot_table(index="model", columns="lr", values="역풍 F1", aggfunc="max"), "미세조정: 모델 × 학습률 최고 F1", fig=fig)
    heat(ax[1], trans.pivot_table(index="model", columns="epoch", values="역풍 F1", aggfunc="max"), "모델 × epoch", fig=fig)
    heat(ax[2], trans.pivot_table(index="model", columns="weighted", values="역풍 F1", aggfunc="max"), "모델 × 클래스 가중치", fig=fig)
    heat(ax[3], trans.assign(th=trans.threshold.fillna(0)).pivot_table(index="model", columns="th", values="역풍 F1", aggfunc="max"), "모델 × 임계값(0=argmax)", fig=fig)
    for a, name in zip(ax[4:5], [None]):
        for (m, lr_), g in curves.groupby(["model", "lr"]):
            mean = np.mean(np.stack(g.loss.to_list()), axis=0)
            a.plot(range(1, len(mean) + 1), mean, label=f"{m} {lr_}", color=C[list(curves.model.unique()).index(m)],
                   ls={1e-5: ":", 3e-5: "-", 5e-5: "--"}.get(lr_, "-"))
        a.set(title="학습 손실 곡선 (fold 평균)", xlabel="epoch"); a.legend(fontsize=5, ncol=2)
    ax[5].scatter(trans["역풍 재현율"], trans["역풍 정밀도"], s=8, alpha=.4, c=trans["역풍 F1"]); ax[5].set(xlabel="재현율", ylabel="정밀도", title=f"미세조정 {len(trans):,}개 평가점")
    save(fig, "04_transformer")
    f = final.set_index("설정")
    fig, ax = plt.subplots(figsize=(14, 0.45 * len(f) + 2))
    y = np.arange(len(f))
    for off, col, color in [(-.27, "탐색 F1", C[8]), (0, "재평가 F1", C[0]), (.27, "test F1", C[3])]:
        ax.barh(y + off, f[col], .27, label=col, color=color)
    ax.set_yticks(y, f.index, fontsize=8); ax.invert_yaxis(); ax.legend(); ax.set_title("최종 후보: 탐색 → 새 시드 재평가 → 고정 test")
    save(fig, "04_finalists")


def s04_apply(y, preds, now):
    from sklearn.metrics import ConfusionMatrixDisplay
    labels = ["역풍", "호감", "중립"]
    fig, ax = _grid(len(preds), 3, 5, 4.2)
    for a, (name, pred) in zip(ax, preds.items()):
        ConfusionMatrixDisplay.from_predictions(y, pred, labels=labels, ax=a, colorbar=False, cmap="Blues")
        a.set_title(name, fontsize=10)
    save(fig, "04_confusions")
    risk = pd.read_csv(ROOT / "outputs" / "meme_risk_table.csv").sort_values("언급")
    fig, ax = plt.subplots(1, 3, figsize=(20, 9))
    t = risk.set_index("유행어")[["역풍", "호감", "중립"]]
    share = t.div(t.sum(axis=1).replace(0, np.nan), axis=0)
    share.plot.barh(stacked=True, ax=ax[0], color=[C[3], C[2], C[8]]); ax[0].set_title("유행어별 반응 구성")
    pd.crosstab(now.seg, now.backlash, normalize="index").plot.bar(stacked=True, ax=ax[1], rot=0, color=[C[3], C[2], C[8]]); ax[1].set_title("세그먼트별 반응 (적용 분류기)")
    agree = pd.crosstab(now.pred_lr, now.backlash)
    heat(ax[2], agree, "기본 LR(행) vs 적용 분류기(열)", fmt="{:.0f}", fig=fig)
    save(fig, "04_applied")
    t = pd.read_csv(OUT / "timing.csv").dropna(subset=["current_reaction_rate"])
    t = t.loc[t.current_reaction_n.gt(0)].sort_values("current_reaction_rate")
    if len(t):
        n, p = t.current_reaction_n, t.current_reaction_rate
        z = 1.96
        center = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        fig, ax = plt.subplots(figsize=(11, 0.3 * len(t) + 2))
        ax.errorbar(center, range(len(t)), xerr=half, fmt="o", color=C[3], capsize=3)
        ax.plot(p, range(len(t)), "k|", ms=10)
        ax.set_yticks(range(len(t)), [f"{r['name']} (n={int(r.current_reaction_n)})" for _, r in t.iterrows()], fontsize=8)
        ax.axvline(.2, ls="--", c="k"); ax.set_title("최신 밈 역풍 비율과 95% Wilson 구간 (직접 언급 댓글)")
        save(fig, "04_latest_wilson")


# ───────── 05 ─────────
def s05(res, summary, ranks):
    fig, ax = _grid(8, 4, 5, 4)
    for a, p in zip(ax, ["embedding", "tokenizer", "k1", "b", "cand_k", "rrf_k", "w_dense", "w_bm25"]):
        g = res.groupby(p)[["Hit@1", "Hit@3", "MRR"]].agg(["mean", "max"])
        g.xs("max", axis=1, level=1).plot(ax=a, marker="o", ls="-")
        g[("MRR", "mean")].plot(ax=a, marker="x", ls="--", color="k", label="MRR 평균")
        a.set_title(f"{p} (실선=최대)"); a.set_xticks(g.index if pd.api.types.is_numeric_dtype(g.index) else range(len(g)), g.index)
        a.tick_params(axis="x", rotation=30, labelsize=7); a.legend(fontsize=6)
    save(fig, "05_params")
    fig, ax = plt.subplots(1, 3, figsize=(20, 5.5))
    heat(ax[0], res.pivot_table(index="embedding", columns="tokenizer", values="MRR", aggfunc="max"), "임베딩 × 토크나이저 최고 MRR", fig=fig)
    heat(ax[1], res.pivot_table(index="rrf_k", columns="cand_k", values="MRR", aggfunc="mean"), "rrf_k × cand_k 평균 MRR", fmt="{:.3f}", fig=fig)
    ax[2].hist(res.MRR, bins=50, color=C[0]); ax[2].set_title(f"{len(res):,}개 설정의 MRR 분포")
    ax[2].axvline(summary["best"]["MRR"], c=C[3], label="best"); ax[2].axvline(summary["loo"]["MRR"], c="k", ls="--", label="LOO"); ax[2].legend()
    save(fig, "05_heat")
    fig, ax = plt.subplots(1, 2, figsize=(18, 8))
    ranks.plot.barh(ax=ax[0], width=.85); ax[0].set_title("질문별 역순위(1/rank)"); ax[0].tick_params(labelsize=7); ax[0].invert_yaxis()
    ranks.mean().plot.bar(ax=ax[1], rot=0, color=C[:ranks.shape[1]]); ax[1].set_title("평균 MRR")
    for i, v in enumerate(ranks.mean()):
        ax[1].text(i, v, f"{v:.3f}", ha="center")
    save(fig, "05_per_question")


# ───────── 06 ─────────
def s06_sensitivity(sens, base_mult=2.0, base_n=10):
    fig, ax = plt.subplots(1, 4, figsize=(22, 4.8))
    for a, v in zip(ax, ["🟢 추천", "🟡 조건부", "🔴 비추천", "⚪ 판단 보류"]):
        heat(a, sens.pivot(index="multiplier", columns="min_mentions", values=v).fillna(0), f"{v.split(' ', 1)[1]} 개수", fmt="{:.0f}", fig=fig)
    save(fig, "06_judge_sensitivity")


def s06_thresholds(grid):
    params = ["rise_growth", "fall_growth", "peak_ratio", "fall_ratio", "rise_level"]
    fig, ax = _grid(len(params) + 1)
    for a, p in zip(ax, params):
        grid.groupby(p)[["calibration_f1", "calibration_acc", "evaluation_f1", "evaluation_acc"]].mean().plot(ax=a, marker="o")
        a.set_title(f"{p} 평균 효과"); a.legend(fontsize=7)
    ax[-1].scatter(grid.calibration_f1, grid.evaluation_f1, s=5, alpha=.3)
    ax[-1].set(xlabel="calibration macro-F1", ylabel="evaluation macro-F1", title=f"{len(grid):,}개 임계값 조합")
    save(fig, "06_threshold_search")


def s06_backtest(scored, matrix, tl):
    fig, ax = plt.subplots(1, 3, figsize=(20, 5.5))
    matrix = matrix.rename(index=LABEL, columns=LABEL)
    scored = scored.assign(actual=lab(scored.actual), predicted=lab(scored.predicted))
    heat(ax[0], matrix, "실제(행) × 예측(열) · 평가 밈 주간", fmt="{:.0f}", fig=fig)
    for i, g in scored.groupby("id"):
        ax[1].plot(g.date, g.H_ratio, label=names().get(i, i))
    ax[1].legend(fontsize=7); ax[1].set_title("평가 밈: 정점 대비 비율"); ax[1].tick_params(axis="x", rotation=30)
    pd.DataFrame({"actual": scored.actual.value_counts(), "predicted": scored.predicted.value_counts()}).plot.bar(ax=ax[2], rot=0)
    ax[2].set_title("단계 분포")
    save(fig, "06_backtest")
    ids = list(tl.id.unique()); nm = names()
    fig, ax = _grid(len(ids), 4, 4.5, 2.6)
    for a, i in zip(ax, ids):
        g = tl.loc[tl.id.eq(i) & tl.audience.eq("all")].sort_values("date")
        a.plot(g.date, g.S, lw=1); a.set_title(nm.get(i, i), fontsize=9); a.tick_params(labelsize=6); a.tick_params(axis="x", rotation=30)
    save(fig, "06_backtest_series")


def s06_verdicts(verdicts, risk, threshold):
    m = verdicts.merge(risk, on="유행어")
    colors = {"🟢 추천": C[2], "🟡 조건부": C[9], "🔴 비추천": C[3], "⚪ 판단 보류": C[8]}
    fig, ax = plt.subplots(1, 2, figsize=(17, 7))
    for v, g in m.groupby("판정"):
        ax[0].scatter(g.lift_최근, g.역풍비율, s=30 + g.언급, color=colors[v], label=v.split(" ", 1)[1], alpha=.8, edgecolor="k")
        for r in g.itertuples():
            ax[0].annotate(r.유행어, (r.lift_최근, r.역풍비율), fontsize=8)
    ax[0].axhline(threshold, ls="--", c="k", lw=.8); ax[0].axvline(1.5, ls=":", c="k", lw=.8)
    ax[0].set(xlabel="최근 lift", ylabel="역풍 비율", title="판정 지도"); ax[0].legend()
    pd.crosstab(m.단계, m.판정).plot.barh(stacked=True, ax=ax[1], color=[colors[c] for c in sorted(m.판정.unique())]); ax[1].set_title("생애 단계 × 판정")
    save(fig, "06_verdict_map")
    t = viz._csv(OUT / "timing.csv")
    t = t.assign(stage=lab(t.stage), badge=lab(t.badge), target_stage=lab(t.target_stage))
    fig, ax = plt.subplots(1, 3, figsize=(20, 5.5))
    heat(ax[0], pd.crosstab(t.stage, t.badge), "최신 밈: 단계 × 배지", fmt="{:.0f}", fig=fig)
    heat(ax[1], pd.crosstab(t.risk, t.badge), "위험 × 배지", fmt="{:.0f}", fig=fig)
    heat(ax[2], pd.crosstab(t.stage, t.target_stage), "전체 단계 × 여성 25~34 단계", fmt="{:.0f}", fig=fig)
    save(fig, "06_latest_badges")


def s_example(table, chosen):
    from src.examples import CHECKS as checks
    t = table.assign(n=table[checks].sum(axis=1)).sort_values(["n", "source_month", "S28"], ascending=False)
    fig, ax = plt.subplots(1, 2, figsize=(17, 11), gridspec_kw={"width_ratios": [2, 1]})
    ax[0].imshow(t[checks].astype(float).values, aspect="auto", cmap="RdYlGn", vmin=-.2, vmax=1.2)
    ax[0].set_xticks(range(len(checks)), checks, rotation=30, ha="right")
    ax[0].set_yticks(range(len(t)), [("★ " if i == chosen else "") + n for i, n in zip(t.id, t["name"])], fontsize=8)
    ax[0].set_title("예시 밈 선정: 안정 기준 통과표 (★=선정)")
    ax[1].barh(range(len(t)), t.S28.fillna(0), color=np.where(t.id == chosen, C[3], C[0]))
    ax[1].set_yticks([]); ax[1].invert_yaxis(); ax[1].set_xscale("symlog", linthresh=.01); ax[1].set_title("최근 28일 평균 검색 수준")
    save(fig, "06_example_selection")


def s_one_meme(meme_id, title):
    tl = pd.read_csv(OUT / "live_timeline.csv", parse_dates=["date"]); tl = tl.loc[tl.id.eq(meme_id)]
    folder = latest_usage_dir()
    memes = pd.read_csv(DATA / "memes.csv", keep_default_na=False).set_index("id")
    src = memes.source_id[meme_id]
    com = pd.read_csv(folder / "comments.csv"); com = com.loc[com.cand_id.eq(src)]
    vid = pd.read_csv(folder / "videos.csv"); vid = vid.loc[vid.cand_id.eq(src)]
    fig, ax = _grid(6, 3, 6, 4)
    for a, col, label in zip(ax[:3], ["S", "G", "Q"], ["검색 수준 S", "성장률 G", "정점 대비 Q"]):
        for aud, g in tl.groupby("audience"):
            a.plot(g.date, g[col].clip(-2, 5) if col == "G" else g[col], label=aud, lw=1)
        a.set_title(f"{title}: {label}"); a.legend(fontsize=7); a.tick_params(axis="x", rotation=30)
    if len(vid):
        pd.to_datetime(vid.published, format="ISO8601").dt.strftime("%m-%d").str[:5].value_counts().sort_index().plot.bar(ax=ax[3], color=C[1]); ax[3].tick_params(labelsize=5)
    ax[3].set_title("수집 영상 업로드일")
    if len(com):
        pd.to_datetime(com.published, format="ISO8601", errors="coerce").dt.strftime("%m-%d").value_counts().sort_index().tail(60).plot.bar(ax=ax[4], color=C[2]); ax[4].tick_params(labelsize=5)
    ax[4].set_title(f"댓글 작성일 (n={len(com)})")
    t = pd.read_csv(OUT / "timing.csv").set_index("id").loc[meme_id]
    n = float(t.get("current_reaction_n", 0) or 0); rate = t.get("current_reaction_rate", np.nan)
    if n and pd.notna(rate):
        ax[5].pie([rate, 1 - rate], labels=["역풍", "역풍 아님"], autopct="%1.0f%%", colors=[C[3], C[8]])
    else:
        ax[5].axis("off")
    ax[5].set_title(f"직접 언급 {n:.0f}건 반응")
    save(fig, "07_example_meme")


# ───────── 07 · 08 ─────────
def s07(prompt_scores, param_scores):
    metrics = ["판정 일치", "인용률", "형식 준수", "숫자 환각", "예시 누출", "composite", "초"]
    for table, name, key in [(prompt_scores, "07_prompts", "프롬프트"), (param_scores, "07_gen_params", "설정")]:
        g = table.groupby(key)[metrics].mean()
        fig, ax = _grid(len(metrics) + 1, 4, 5, 3.8)
        for a, m, color in zip(ax, metrics, C):
            g[m].plot.bar(ax=a, color=color); a.set_title(m); a.set_xlabel(""); a.tick_params(axis="x", rotation=30, labelsize=8)
        heat(ax[-1], table.pivot_table(index="질문", columns=key, values="composite"), "질문별 종합 점수", fig=fig)
        save(fig, name)


def s07_agent(runs):
    a = pd.DataFrame([{"질문": r["question"][:18], "스스로": len(r["tools_called"]), "보완": len(r["filled"]),
                       "초": r["sec_agent"], "단계": len(r["agent_steps"]), "근거 글자": len(r["evidence"])} for r in runs]).set_index("질문")
    fig, ax = plt.subplots(1, 3, figsize=(20, 6))
    a[["스스로", "보완"]].plot.barh(stacked=True, ax=ax[0]); ax[0].set_title("도구 호출: 에이전트 vs 보완"); ax[0].invert_yaxis()
    a["초"].plot.barh(ax=ax[1], color=C[1]); ax[1].set_title("에이전트 소요 초"); ax[1].invert_yaxis()
    ax[2].scatter(a["근거 글자"], a["초"], c=a["단계"], s=60); ax[2].set(xlabel="근거 글자 수", ylabel="초", title="근거 길이 × 시간 (색=단계 수)")
    save(fig, "07_agent")


def s08():
    cards = {}
    top = pd.read_csv(SEARCH / "topic_finalists.csv"); clf = pd.read_csv(SEARCH / "clf_finalists.csv")
    rag = pd.read_csv(ROOT / "outputs" / "ch8_retrieval_eval.csv", index_col=0)
    prm = pd.read_csv(SEARCH / "llm_param_scores.csv"); pro = pd.read_csv(SEARCH / "llm_prompt_scores.csv")
    thr = pd.read_csv(SEARCH / "threshold_grid.csv") if (SEARCH / "threshold_grid.csv").exists() else pd.DataFrame()
    cards["BERTopic"] = len(pd.read_csv(SEARCH / "topic_stage1.csv"))
    cards["분류(고전)"] = len(pd.read_csv(SEARCH / "clf_classic.csv"))
    cards["분류(미세조정)"] = len(pd.read_csv(SEARCH / "clf_transformers.csv"))
    cards["검색"] = json.loads((SEARCH / "best_rag.json").read_text())["n_configs"]
    cards["타이밍 임계값"] = len(thr)
    cards["LLM 생성(답변)"] = len(prm) + len(pro)
    fig, ax = plt.subplots(2, 3, figsize=(20, 10)); ax = ax.ravel()
    ax[0].bar(cards.keys(), cards.values(), color=C); ax[0].set_yscale("log"); ax[0].tick_params(axis="x", rotation=30); ax[0].set_title("영역별 탐색한 평가점 수(로그)")
    for i, v in enumerate(cards.values()):
        ax[0].text(i, max(v, 1), f"{v:,}", ha="center", va="bottom", fontsize=8)
    top.head(8).plot.bar(y=["npmi", "ari", "diversity"], ax=ax[1]); ax[1].set_title("토픽 후보 (0번=best)")
    clf.set_index("설정")[["재평가 F1", "test F1"]].plot.barh(ax=ax[2]); ax[2].invert_yaxis(); ax[2].tick_params(labelsize=6); ax[2].set_title("분류 최종 후보")
    rag.plot.bar(ax=ax[3], rot=0); ax[3].set_title("검색: 기본 vs 튜닝"); ax[3].legend(fontsize=7)
    pro.groupby("프롬프트").composite.mean().plot.bar(ax=ax[4], color=C[4], rot=0); ax[4].set_title("프롬프트 종합 점수")
    prm.groupby("설정").composite.mean().plot.barh(ax=ax[5], color=C[5]); ax[5].set_title("생성 파라미터 종합 점수"); ax[5].tick_params(labelsize=7)
    save(fig, "08_search_leaderboard")
    s = pd.read_csv(ROOT / "outputs" / "08_integrated_summary.csv")
    v = pd.to_numeric(s["값"], errors="coerce"); ratio = s.loc[v.between(0, 1) & ~s["지표"].str.contains("환각|초")]
    if len(ratio) >= 3:
        ang = np.linspace(0, 2 * np.pi, len(ratio), endpoint=False)
        fig = plt.figure(figsize=(8, 8)); a = fig.add_subplot(polar=True)
        a.plot(np.r_[ang, ang[0]], np.r_[ratio["값"], ratio["값"].iloc[0]], marker="o"); a.fill(ang, ratio["값"], alpha=.25)
        a.set_xticks(ang, [f"{r.영역}\n{r.지표[:20]}" for r in ratio.itertuples()], fontsize=8); a.set_ylim(0, 1); a.set_title("통합 지표 (0~1)")
        save(fig, "08_radar")
