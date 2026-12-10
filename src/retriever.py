"""설정 가능한 하이브리드 검색기 (BM25 + 밀집 → 가중 RRF). 05 에서 탐색한 best 설정을 06·07 이 그대로 쓴다."""
import json
import re

import numpy as np

from config import ROOT

BEST_PATH = ROOT / "outputs" / "search" / "best_rag.json"
DEFAULT = {"embedding": "ko-sroberta", "tokenizer": "bigram", "k1": 1.5, "b": 0.75, "cand_k": 10, "rrf_k": 60,
           "w_dense": 1.0, "w_bm25": 1.0}
_KIWI = None


def tokenize(text, kind):
    text = text.lower()
    words = re.findall(r"[0-9a-z]+|[가-힣]+", text)
    if kind == "word":
        return words
    if kind == "kiwi":
        global _KIWI
        if _KIWI is None:
            from kiwipiepy import Kiwi
            _KIWI = Kiwi()
        return [t.form for t in _KIWI.tokenize(text) if t.tag[0] in "NVXSM"]
    sizes = {"bigram": (2,), "trigram": (3,), "bi+word": (2,), "bi+tri": (2, 3)}[kind]
    out = list(words) if kind == "bi+word" else []
    for w in words:
        if re.fullmatch(r"[0-9a-z]+", w):
            out.append(w)
            continue
        for n in sizes:
            out += [w] if len(w) <= n else [w[i:i + n] for i in range(len(w) - n + 1)]
    return out


def best_config():
    try:
        return {**DEFAULT, **json.loads(BEST_PATH.read_text(encoding="utf-8"))["config"]}
    except (OSError, ValueError, KeyError):
        return dict(DEFAULT)


def fuse(dense, sparse, cfg, top_k):
    fused = {}
    for ranks, weight in ((dense, cfg["w_dense"]), (sparse, cfg["w_bm25"])):
        if weight:
            for rank, i in enumerate(ranks[:cfg["cand_k"]]):
                fused[i] = fused.get(i, 0) + weight / (cfg["rrf_k"] + rank + 1)
    return sorted(fused, key=fused.get, reverse=True)[:top_k]


class HybridRetriever:
    def __init__(self, cards, config=None, encoder=None):
        from rank_bm25 import BM25Okapi
        from src import embedders
        self.cfg = config or best_config()
        self.cards = cards.reset_index(drop=True)
        self.encoder = encoder or embedders.load(self.cfg["embedding"], device="cpu")
        self.vec = embedders.encode(self.cfg["embedding"], self.cards.text.tolist(), self.encoder)
        self.bm25 = BM25Okapi([tokenize(t, self.cfg["tokenizer"]) for t in self.cards.text],
                              k1=self.cfg["k1"], b=self.cfg["b"])

    def dense(self, q):
        from src import embedders
        qv = embedders.encode(self.cfg["embedding"], [q], self.encoder)[0]
        return list(np.argsort(-(self.vec @ qv), kind="stable"))

    def sparse(self, q):
        return list(np.argsort(-self.bm25.get_scores(tokenize(q, self.cfg["tokenizer"])), kind="stable"))

    def search(self, q, top_k=3, mode="hybrid"):
        cfg = dict(self.cfg)
        if mode == "dense":
            cfg.update(w_bm25=0, w_dense=1, cand_k=max(top_k, cfg["cand_k"]))
        elif mode == "bm25":
            cfg.update(w_dense=0, w_bm25=1, cand_k=max(top_k, cfg["cand_k"]))
        elif top_k > cfg["cand_k"]:
            cfg["cand_k"] = top_k
        ids = fuse(self.dense(q), self.sparse(q), cfg, top_k)
        return [self.cards.id[i] for i in ids]
