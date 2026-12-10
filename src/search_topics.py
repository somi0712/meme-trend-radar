"""BERTopic 파라미터 대규모 탐색 (임베딩 모델 × UMAP × HDBSCAN).

1단계: 전체 조합을 학습해 DBCV(relative validity)·실루엣·노이즈 비율을 잰다.
2단계: 해석 가능한 범위(토픽 수·노이즈·최대 토픽 비중 제한)의 상위 후보에 c-TF-IDF NPMI 일관성·토픽 다양성을 추가한다.
3단계: 최상위 후보의 UMAP 시드를 바꿔 다시 학습해 안정성(ARI)을 재고, 순위 평균으로 best 를 고른다.
주의: 지표는 모두 비지도 대리 지표다. 사람이 토픽을 읽은 평가가 아니다.
"""
import itertools
import math
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

SEED = 42
GRID = {"n_neighbors": [5, 10, 15, 30, 50], "n_components": [2, 5, 10],
        "min_cluster_size": [25, 40, 60, 100, 160, 250], "min_samples": [1, 5, 10, 25],
        "method": ["eom", "leaf"]}
LIMITS = {"min_topics": 15, "max_topics": 120, "max_outlier": 0.55, "max_share": 0.25}


def reduce(path, nn, nc, seed=SEED):
    from umap import UMAP
    x = np.load(path, mmap_mode="r")
    return UMAP(n_neighbors=nn, n_components=nc, min_dist=0.0, metric="cosine",
                random_state=seed, n_jobs=1).fit_transform(np.asarray(x)).astype("float32")


def cluster(red, mcs, ms, method):
    from hdbscan import HDBSCAN
    model = HDBSCAN(min_cluster_size=mcs, min_samples=ms, cluster_selection_method=method,
                    metric="euclidean", gen_min_span_tree=True, core_dist_n_jobs=1)
    labels = model.fit_predict(red)
    return labels, float(model.relative_validity_)


def _evaluate_reduction(name, path, nn, nc, grid):
    from sklearn.metrics import silhouette_score
    t0 = time.time()
    red = reduce(path, nn, nc)
    umap_sec = time.time() - t0
    rows, labels_kept = [], {}
    for mcs, ms, method in itertools.product(grid["min_cluster_size"], grid["min_samples"], grid["method"]):
        labels, dbcv = cluster(red, mcs, ms, method)
        mask = labels >= 0
        k = int(labels.max() + 1)
        sil = (silhouette_score(red[mask], labels[mask], sample_size=min(4000, int(mask.sum())), random_state=0)
               if k > 1 else np.nan)
        share = float(np.bincount(labels[mask]).max() / len(labels)) if k else 1.0
        key = (name, nn, nc, mcs, ms, method)
        rows.append(dict(zip(["embedding", "n_neighbors", "n_components", "min_cluster_size", "min_samples", "method"], key),
                         n_topics=k, outlier_ratio=float(1 - mask.mean()), max_share=share, dbcv=dbcv,
                         silhouette=float(sil), umap_sec=round(umap_sec, 1)))
        labels_kept[key] = labels.astype("int16")
    return rows, labels_kept


def stage1(embedding_paths, grid=GRID, n_jobs=8):
    jobs = [(name, path, nn, nc) for name, path in embedding_paths.items()
            for nn in grid["n_neighbors"] for nc in grid["n_components"]]
    out = Parallel(n_jobs=n_jobs)(delayed(_evaluate_reduction)(*job, grid) for job in jobs)
    rows = [r for part, _ in out for r in part]
    labels = {k: v for _, part in out for k, v in part.items()}
    return pd.DataFrame(rows), labels


KEY = ["embedding", "n_neighbors", "n_components", "min_cluster_size", "min_samples", "method"]


def feasible(res, limits=LIMITS):
    return (res.n_topics.between(limits["min_topics"], limits["max_topics"])
            & res.outlier_ratio.le(limits["max_outlier"]) & res.max_share.le(limits["max_share"]))


def topic_words(labels, tokens, top=10):
    """c-TF-IDF 상위 단어 (BERTopic 과 같은 reduce_frequent_words 식)."""
    per_topic = [Counter() for _ in range(int(labels.max()) + 1)]
    for label, doc in zip(labels, tokens):
        if label >= 0:
            per_topic[label].update(doc)
    total = Counter()
    for c in per_topic:
        total.update(c)
    avg = sum(total.values()) / max(len(per_topic), 1)
    words = []
    for c in per_topic:
        n = sum(c.values()) or 1
        score = {w: math.sqrt(f / n) * math.log(1 + avg / total[w]) for w, f in c.items() if total[w] >= 2}
        words.append(sorted(score, key=score.get, reverse=True)[:top])
    return words


def npmi(words, doc_sets, n_docs):
    values = []
    for topic in words:
        pairs = []
        for a, b in itertools.combinations(topic, 2):
            da, db = doc_sets.get(a, set()), doc_sets.get(b, set())
            joint = len(da & db)
            if not joint:
                pairs.append(-1.0)
                continue
            p = joint / n_docs
            pairs.append(math.log(p / (len(da) / n_docs * len(db) / n_docs)) / -math.log(p))
        if pairs:
            values.append(np.mean(pairs))
    return float(np.mean(values)) if values else np.nan


def stage2(res, labels, tokens, per_embedding=10):
    ok = res.loc[feasible(res)].copy()
    ok["prescore"] = (ok.dbcv.rank(pct=True) + ok.silhouette.rank(pct=True) + (-ok.outlier_ratio).rank(pct=True)) / 3
    top = ok.sort_values("prescore", ascending=False).groupby("embedding").head(per_embedding).copy()
    doc_sets = {}
    for i, doc in enumerate(tokens):
        for w in set(doc):
            doc_sets.setdefault(w, set()).add(i)
    coherence, diversity = [], []
    for row in top.itertuples():
        lab = labels[tuple(getattr(row, k) for k in KEY)]
        words = topic_words(lab, tokens)
        flat = [w for t in words for w in t]
        coherence.append(npmi(words, doc_sets, len(tokens)))
        diversity.append(len(set(flat)) / max(len(flat), 1))
    top["npmi"], top["diversity"] = coherence, diversity
    top["score2"] = (top.npmi.rank(pct=True) * 2 + top.diversity.rank(pct=True) + top.dbcv.rank(pct=True)
                     + (-top.outlier_ratio).rank(pct=True)) / 5
    return top.sort_values("score2", ascending=False)


def _seed_labels(path, row, seed):
    red = reduce(path, int(row["n_neighbors"]), int(row["n_components"]), seed)
    return cluster(red, int(row["min_cluster_size"]), int(row["min_samples"]), row["method"])[0]


def stage3(top, labels, embedding_paths, n=14, seeds=(7, 2026, 31), n_jobs=8):
    from sklearn.metrics import adjusted_rand_score
    final = top.head(n).copy().reset_index(drop=True)
    jobs = [(i, s) for i in final.index for s in seeds]
    out = Parallel(n_jobs=n_jobs)(delayed(_seed_labels)(embedding_paths[final.embedding[i]], final.loc[i].to_dict(), s)
                                  for i, s in jobs)
    by = {}
    for (i, _), lab in zip(jobs, out):
        by.setdefault(i, []).append(lab)
    aris = []
    for i in final.index:
        runs = [labels[tuple(final.loc[i, k] for k in KEY)], *by[i]]
        aris.append(float(np.mean([adjusted_rand_score(a, b) for a, b in itertools.combinations(runs, 2)])))
    final["ari"] = aris
    # 최종 점수: 순위 백분위 가중 평균 (일관성 2 · 안정성 2 · 다양성 1 · DBCV 1 · 낮은 노이즈 1)
    final["score"] = (final.npmi.rank(pct=True) * 2 + final.ari.rank(pct=True) * 2 + final.diversity.rank(pct=True)
                      + final.dbcv.rank(pct=True) + (-final.outlier_ratio).rank(pct=True)) / 7
    return final.sort_values("score", ascending=False).reset_index(drop=True)


def save_embeddings(texts, names=None):
    """후보 모델마다 문서를 새로 인코딩해 임시 파일로 저장한다."""
    from src import embedders
    folder = Path(tempfile.mkdtemp(prefix="memeta_emb_"))
    paths, arrays = {}, {}
    for name in names or embedders.EMBEDDERS:
        t0 = time.time()
        arr = embedders.encode(name, texts)
        paths[name] = str(folder / f"{name}.npy")
        np.save(paths[name], arr)
        arrays[name] = arr
        print(f"{name}: {arr.shape} {time.time() - t0:.0f}초")
    return paths, arrays
