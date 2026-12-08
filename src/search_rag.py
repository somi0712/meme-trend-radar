"""검색기 파라미터 전수 탐색. 질문 26개에서 고르는 것이라 선택 편향이 있다 → leave-one-out 값을 함께 낸다."""
import itertools
import json

import numpy as np
import pandas as pd

from src import embedders
from src.retriever import BEST_PATH, DEFAULT, fuse, tokenize

TOKENIZERS = ["bigram", "trigram", "bi+tri", "bi+word", "word", "kiwi"]
K1, B = [0.5, 0.9, 1.2, 1.5, 2.0], [0.0, 0.3, 0.5, 0.75, 1.0]
CAND, RRF = [3, 5, 10, 20, 48], [1, 5, 10, 30, 60, 100]
WEIGHTS = [(1, 0), (0, 1), (4, 1), (2, 1), (1, 1), (1, 2), (1, 4)]      # (dense, bm25)


def search(cards, eval_set, embeddings=None):
    from rank_bm25 import BM25Okapi
    cards = cards.reset_index(drop=True)
    questions = [q for q, _ in eval_set]
    gold = [{int(np.flatnonzero(cards.id.values == c)[0]) for c in ids if c in set(cards.id)} for _, ids in eval_set]
    dense = {}
    for name in embeddings or embedders.EMBEDDERS:
        model = embedders.load(name)
        v = embedders.encode(name, cards.text.tolist(), model)
        q = embedders.encode(name, questions, model)
        dense[name] = [list(np.argsort(-(v @ x), kind="stable")) for x in q]
        embedders.free(model[0])
    sparse = {}
    for tok in TOKENIZERS:
        docs = [tokenize(t, tok) for t in cards.text]
        qs = [tokenize(t, tok) for t in questions]
        for k1, b in itertools.product(K1, B):
            bm = BM25Okapi(docs, k1=k1, b=b)
            sparse[tok, k1, b] = [list(np.argsort(-bm.get_scores(x), kind="stable")) for x in qs]

    rows, ranks, seen = [], [], set()
    for (emb, d), ((tok, k1, b), s), cand, rrf, (wd, ws) in itertools.product(
            dense.items(), sparse.items(), CAND, RRF, WEIGHTS):
        # 한쪽만 쓰는 조합은 다른 쪽 설정·rrf_k 가 결과에 영향이 없으므로 한 번만 센다
        sig = (emb if wd else "-", (tok, k1, b) if ws else "-", cand, rrf if wd and ws else 0, wd, ws)
        if sig in seen:
            continue
        seen.add(sig)
        cfg = dict(embedding=emb, tokenizer=tok, k1=k1, b=b, cand_k=cand, rrf_k=rrf, w_dense=wd, w_bm25=ws)
        r = []
        for i in range(len(questions)):
            got = fuse(d[i], s[i], cfg, 10)
            r.append(next((n + 1 for n, c in enumerate(got) if c in gold[i]), 0))
        ranks.append(r)
        rows.append(cfg)
    ranks = np.array(ranks)
    rr = np.where(ranks > 0, 1 / np.maximum(ranks, 1), 0)
    h1, h3 = (ranks == 1), (ranks > 0) & (ranks <= 3)
    res = pd.DataFrame(rows)
    res["Hit@1"], res["Hit@3"], res["MRR"] = h1.mean(1), h3.mean(1), rr.mean(1)
    # 동률이면 기본값에 가까운 설정을 고른다
    res["off_default"] = sum((res[k] != v).astype(int) for k, v in DEFAULT.items())
    objective = rr + h3          # 질문별 목적값
    res["objective"] = objective.mean(1)
    order = res.sort_values(["objective", "Hit@1", "off_default"], ascending=[False, False, True]).index
    best = res.loc[order[0]]
    # leave-one-out: 질문 하나를 빼고 고른 설정이 그 질문에서 얻는 점수 (선택 편향 점검)
    total = objective.sum(1)
    loo_rr, loo_h3 = [], []
    penalty = res.off_default.to_numpy() * 1e-9
    for i in range(len(questions)):
        pick = int(np.argmax(total - objective[:, i] - penalty))
        loo_rr.append(rr[pick, i]); loo_h3.append(h3[pick, i])
    config = {k: (best[k].item() if hasattr(best[k], "item") else best[k]) for k in DEFAULT}
    summary = {"config": config, "n_configs": len(res), "n_questions": len(questions),
               "best": {m: float(best[m]) for m in ["Hit@1", "Hit@3", "MRR"]},
               "loo": {"MRR": float(np.mean(loo_rr)), "Hit@3": float(np.mean(loo_h3))},
               "tied_best": int((res.objective >= best.objective - 1e-12).sum())}
    BEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    BEST_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return res.loc[order].reset_index(drop=True), summary
