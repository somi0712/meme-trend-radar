"""역풍 분류기 탐색: (A) 특징 × 고전 분류기 × 임계값  (B) 한국어 트랜스포머 미세조정.

평가 규약: 정답셋 400건을 dev 320 / test 80 으로 고정 분할한다. 설정 선택은 dev 교차검증(역풍 F1, 동률이면 macro-F1)만
쓰고, test 는 고른 설정을 한 번 확인하는 데만 쓴다. 정답셋 레이블은 AI 가 단 것이고 사람 검수 전이다.
"""
import itertools
import json
import time

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from config import DATA, ROOT
from src import embedders

SEED = 42
LABELS = ["역풍", "호감", "중립"]
SEARCH = ROOT / "outputs" / "search"
BEST_PATH = SEARCH / "best_clf.json"
THRESH = [None, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6]
HF_MODELS = {"klue-roberta-base": "klue/roberta-base", "klue-roberta-large": "klue/roberta-large",
             "KcELECTRA": "beomi/KcELECTRA-base-v2022", "KcBERT": "beomi/kcbert-base",
             "KoELECTRA": "monologg/koelectra-base-v3-discriminator"}


def gold_split():
    gold = pd.read_csv(DATA / "gold_backlash.csv").dropna(subset=["clean", "label"]).reset_index(drop=True)
    dev, test = train_test_split(np.arange(len(gold)), test_size=80, stratify=gold.label, random_state=SEED)
    return gold, np.sort(dev), np.sort(test)


def metrics(y, pred):
    y, pred = np.asarray(y, dtype=object), np.asarray(pred, dtype=object)
    b, bp = y == "역풍", pred == "역풍"
    return {"역풍 정밀도": precision_score(b, bp, zero_division=0), "역풍 재현율": recall_score(b, bp, zero_division=0),
            "역풍 F1": f1_score(b, bp, zero_division=0),
            "macro-F1": f1_score(y, pred, average="macro", labels=LABELS, zero_division=0),
            "정확도": accuracy_score(y, pred)}


def decide(proba, classes, threshold):
    """threshold 가 있으면 역풍 확률이 그 이상일 때 역풍, 아니면 나머지 두 라벨 중 확률이 큰 쪽."""
    classes = np.asarray(classes, dtype=object)
    if threshold is None:
        return classes[proba.argmax(1)]
    b = int(np.flatnonzero(classes == "역풍")[0])
    rest = proba.copy(); rest[:, b] = -1
    return np.where(proba[:, b] >= threshold, "역풍", classes[rest.argmax(1)])


# ───────── (A) 고전 분류기 ─────────
def models():
    from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.svm import SVC
    out = {}
    for C, w in itertools.product([0.03, 0.1, 0.3, 1, 3, 10, 30, 100], [None, "balanced"]):
        out[f"LR C={C} w={w}"] = ("LR", dict(C=C, class_weight=w), lambda C=C, w=w: LogisticRegression(C=C, class_weight=w, max_iter=5000))
    for C, w in itertools.product([0.1, 0.3, 1, 3, 10], [None, "balanced"]):
        out[f"LinearSVM C={C} w={w}"] = ("LinearSVM", dict(C=C, class_weight=w), lambda C=C, w=w: SVC(kernel="linear", C=C, class_weight=w, probability=True, random_state=SEED))
    for C, g in itertools.product([0.3, 1, 3, 10, 30], ["scale", 0.3, 1.0]):
        out[f"RBF-SVM C={C} g={g}"] = ("RBF-SVM", dict(C=C, gamma=g), lambda C=C, g=g: SVC(C=C, gamma=g, class_weight="balanced", probability=True, random_state=SEED))
    for k, w in itertools.product([3, 5, 9, 15, 25], ["uniform", "distance"]):
        out[f"kNN k={k} {w}"] = ("kNN", dict(n_neighbors=k, weights=w), lambda k=k, w=w: KNeighborsClassifier(k, weights=w, metric="cosine"))
    for d, leaf in itertools.product([None, 8], [1, 3]):
        out[f"RF depth={d} leaf={leaf}"] = ("RandomForest", dict(max_depth=d, min_samples_leaf=leaf), lambda d=d, leaf=leaf: RandomForestClassifier(300, max_depth=d, min_samples_leaf=leaf, class_weight="balanced_subsample", random_state=SEED, n_jobs=1))
        out[f"ExtraTrees depth={d} leaf={leaf}"] = ("ExtraTrees", dict(max_depth=d, min_samples_leaf=leaf), lambda d=d, leaf=leaf: ExtraTreesClassifier(300, max_depth=d, min_samples_leaf=leaf, class_weight="balanced", random_state=SEED, n_jobs=1))
    for lr in [0.03, 0.1]:
        out[f"HistGB lr={lr}"] = ("HistGB", dict(learning_rate=lr), lambda lr=lr: HistGradientBoostingClassifier(learning_rate=lr, max_iter=40, max_features=0.15, class_weight="balanced", random_state=SEED))
    for h, a in itertools.product([(64,), (256,), (256, 64)], [1e-3, 0.1, 1.0]):
        out[f"MLP {h} a={a}"] = ("MLP", dict(hidden_layer_sizes=h, alpha=a), lambda h=h, a=a: MLPClassifier(h, alpha=a, max_iter=600, random_state=SEED))
    return out


def tfidf_matrix(train_texts, test_texts, kind):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from scipy.sparse import hstack
    spec = {"char2-4": [("char_wb", (2, 4))], "char1-3": [("char_wb", (1, 3))], "word+char": [("word", (1, 2)), ("char_wb", (2, 4))]}[kind]
    a, b = [], []
    for analyzer, ngram in spec:
        v = TfidfVectorizer(analyzer=analyzer, ngram_range=ngram, sublinear_tf=True, min_df=2)
        a.append(v.fit_transform(train_texts)); b.append(v.transform(test_texts))
    return hstack(a).toarray(), hstack(b).toarray()


def features(texts, names=None):
    """임베딩 특징(모델별) — 매번 새로 인코딩한다."""
    out = {}
    for name in names or embedders.EMBEDDERS:
        out[name] = embedders.encode(name, list(texts))
    out["concat(all)"] = np.hstack([out[n] for n in list(out)]) / np.sqrt(len(out))
    return out


def _matrices(feature, feats, texts, tr, te):
    if feature.startswith("tfidf:"):
        return tfidf_matrix(texts[tr], texts[te], feature[6:])
    return feats[feature][tr], feats[feature][te]


def _cv_one(feature, model_name, x_by_fold, y, folds):
    factory = models()[model_name][2]
    probas = {}
    for f, (tr, va) in enumerate(folds):
        xa, xb = x_by_fold[f]
        m = factory().fit(xa, y[tr])
        probas[f] = (m.predict_proba(xb), m.classes_)
    rows = []
    tunable = model_name.split()[0] in {"LR", "LinearSVM", "RBF-SVM", "MLP", "ExtraTrees", "RF"}
    reps = len(folds) // 5
    for th in THRESH if tunable else [None]:
        scores = []
        for r in range(reps):
            pred = np.empty(len(y), dtype=object)
            for f in range(r * 5, r * 5 + 5):
                pred[folds[f][1]] = decide(*probas[f], th)
            scores.append(metrics(y, pred))
        mean = pd.DataFrame(scores).mean().to_dict()
        rows.append(dict(feature=feature, model=model_name, family=models()[model_name][0], threshold=th, **mean,
                         f1_std=float(np.std([s["역풍 F1"] for s in scores]))))
    return rows


def search_classic(feats, n_jobs=18, repeats=2):
    gold, dev, _ = gold_split()
    texts, y = gold.clean.to_numpy(dtype=object)[dev], gold.label.to_numpy(dtype=object)[dev]
    sub = {k: v[dev] for k, v in feats.items()}
    folds = [s for r in range(repeats) for s in StratifiedKFold(5, shuffle=True, random_state=SEED + r).split(texts, y)]
    rows = []
    for feature in [*sub, "tfidf:char2-4", "tfidf:char1-3", "tfidf:word+char"]:
        t0 = time.time()
        x = [_matrices(feature, sub, texts, tr, te) for tr, te in folds]
        out = Parallel(n_jobs=n_jobs)(delayed(_cv_one)(feature, name, x, y, folds) for name in models())
        rows += [r for part in out for r in part]
        print(f"{feature}: {len(models())}개 모델 × {len(folds)} fold ({time.time() - t0:.0f}초)")
    res = pd.DataFrame(rows)
    return res.sort_values(["역풍 F1", "macro-F1"], ascending=False).reset_index(drop=True)


def classic_predict(cfg, train_texts, train_y, test_texts, feats_cache=None):
    """고전 설정 cfg(feature, model, threshold)를 train 으로 학습해 test 를 예측한다."""
    train_texts, test_texts = np.asarray(train_texts, dtype=object), np.asarray(test_texts, dtype=object)
    feature = cfg["feature"]
    if feature.startswith("tfidf:"):
        xa, xb = tfidf_matrix(train_texts, test_texts, feature[6:])
    else:
        names = list(embedders.EMBEDDERS) if feature == "concat(all)" else [feature]
        everything = list(train_texts) + list(test_texts)
        parts = [embedders.encode(n, everything) for n in names]
        x = np.hstack(parts) / np.sqrt(len(parts))
        xa, xb = x[:len(train_texts)], x[len(train_texts):]
    m = models()[cfg["model"]][2]().fit(xa, np.asarray(train_y, dtype=object))
    th = cfg.get("threshold")
    th = None if th is None or pd.isna(th) else float(th)
    return decide(m.predict_proba(xb), m.classes_, th)


# ───────── (B) 트랜스포머 미세조정 ─────────
def train_transformer(model_id, tr_texts, tr_y, eval_sets, *, lr, weighted, epochs=8, record=(2, 3, 5, 8), bs=16,
                      seed=SEED, max_len=128):
    """학습하면서 record 에 적은 epoch 마다 eval_sets 의 확률을 기록해 {epoch: [proba,...]} 로 돌려준다."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup
    torch.manual_seed(seed); np.random.seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id, num_labels=3, dtype=torch.float32).to(dev)
    y = torch.tensor([LABELS.index(v) for v in tr_y])
    w = None
    if weighted:
        counts = np.bincount(y.numpy(), minlength=3)
        w = torch.tensor(len(y) / (3 * counts), dtype=torch.float32, device=dev)
    enc = tok(list(tr_texts), truncation=True, max_length=max_len, padding=True, return_tensors="pt")
    ev = [tok(list(t), truncation=True, max_length=max_len, padding=True, return_tensors="pt") for t in eval_sets]
    steps = epochs * int(np.ceil(len(y) / bs))
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    sch = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
    gen = torch.Generator().manual_seed(seed)
    out, curve = {}, []
    for epoch in range(1, min(epochs, max(record)) + 1):     # 스케줄은 epochs 기준, 기록이 끝나면 중단
        model.train(); total = 0.0
        for idx in torch.randperm(len(y), generator=gen).split(bs):
            batch = {k: v[idx].to(dev) for k, v in enc.items()}
            with torch.autocast(dev, dtype=torch.bfloat16, enabled=dev == "cuda"):
                logits = model(**batch).logits
            loss = torch.nn.functional.cross_entropy(logits.float(), y[idx].to(dev), weight=w)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sch.step(); opt.zero_grad()
            total += loss.item() * len(idx)
        curve.append(total / len(y))
        if epoch in record:
            model.eval(); probs = []
            with torch.no_grad():
                for e in ev:
                    p = [torch.softmax(model(**{k: v[i:i + 128].to(dev) for k, v in e.items()}).logits.float(), -1).cpu()
                         for i in range(0, len(e["input_ids"]), 128)]
                    probs.append(torch.cat(p).numpy())
            out[epoch] = probs
    del model, opt
    embedders.free()
    return out, curve


def search_transformers(lrs=(1e-5, 3e-5, 5e-5), weights=(False, True), epochs=8, record=(2, 3, 5, 8), model_names=None):
    gold, dev, _ = gold_split()
    texts, y = gold.clean.to_numpy(dtype=object)[dev], gold.label.to_numpy(dtype=object)[dev]
    folds = list(StratifiedKFold(5, shuffle=True, random_state=SEED).split(texts, y))
    rows, curves = [], []
    for name in model_names or HF_MODELS:
        for lr, weighted in itertools.product(lrs, weights):
            t0 = time.time()
            oof = {e: np.zeros((len(y), 3)) for e in record}
            try:
                for tr, va in folds:
                    out, curve = train_transformer(HF_MODELS[name], texts[tr], y[tr], [texts[va]], lr=lr, weighted=weighted,
                                                   epochs=epochs, record=record)
                    for e in record:
                        oof[e][va] = out[e][0]
                    curves.append(dict(model=name, lr=lr, weighted=weighted, loss=curve))
            except Exception as error:         # 한 모델 실패(다운로드·메모리)는 기록하고 계속
                print(f"⚠ {name} lr={lr}: {type(error).__name__}: {str(error)[:200]}")
                continue
            for e, th in itertools.product(record, THRESH):
                rows.append(dict(model=name, lr=lr, weighted=weighted, epoch=e, threshold=th,
                                 **metrics(y, decide(oof[e], LABELS, th))))
            best = max((r for r in rows if r["model"] == name and r["lr"] == lr and r["weighted"] == weighted),
                       key=lambda r: (r["역풍 F1"], r["macro-F1"]))
            print(f"{name} lr={lr} weighted={weighted}: 최고 역풍 F1 {best['역풍 F1']:.3f} "
                  f"(epoch {best['epoch']}, th {best['threshold']}) {time.time() - t0:.0f}초")
    res = pd.DataFrame(rows).sort_values(["역풍 F1", "macro-F1"], ascending=False).reset_index(drop=True)
    return res, pd.DataFrame(curves)


def transformer_predict(cfg, train_texts, train_y, test_texts, seeds=(42, 7, 2026), schedule=8):
    """시드 3개 확률 평균(앙상블). 탐색과 같은 학습률 스케줄(schedule epoch)에서 cfg 의 epoch 까지 학습한다."""
    probs = 0
    th = cfg.get("threshold")
    th = None if th is None or pd.isna(th) else float(th)
    for s in seeds:
        out, _ = train_transformer(HF_MODELS[cfg["model"]], train_texts, train_y, [test_texts], lr=float(cfg["lr"]),
                                   weighted=bool(cfg["weighted"]), epochs=schedule, record=(int(cfg["epoch"]),), seed=s)
        probs = probs + out[int(cfg["epoch"])][0]
    return decide(probs / len(seeds), LABELS, th)


# ───────── best 설정 저장·적용 ─────────
def predict(cfg, train_texts, train_y, test_texts):
    fn = transformer_predict if cfg["type"] == "transformer" else classic_predict
    return fn(cfg, train_texts, train_y, test_texts)


def best_config():
    try:
        return json.loads(BEST_PATH.read_text(encoding="utf-8"))["config"]
    except (OSError, ValueError, KeyError):
        return None


def save_best(config, report):
    SEARCH.mkdir(parents=True, exist_ok=True)
    clean = {k: (None if isinstance(v, float) and np.isnan(v) else (v.item() if hasattr(v, "item") else v))
             for k, v in config.items()}
    BEST_PATH.write_text(json.dumps({"config": clean, **report}, ensure_ascii=False, indent=2, default=float), encoding="utf-8")


def describe(cfg):
    if cfg["type"] == "transformer":
        return f"{cfg['model']} 미세조정 (lr={cfg['lr']}, epoch={cfg['epoch']}, weighted={cfg['weighted']}, th={cfg.get('threshold')})"
    return f"{cfg['feature']} + {cfg['model']} (th={cfg.get('threshold')})"


# ───────── 최종 후보 재평가 ─────────
def finalists_from(classic, trans, n=5):
    """계열(모델)마다 최고 1개씩, 상위 n개를 후보로. 기존 방식(ko-sroberta + LR C=1)도 비교 기준으로 넣는다."""
    out = [dict(type="classic", feature="ko-sroberta", model="LR C=1 w=balanced", threshold=None, search_f1=float(
        classic.loc[classic.feature.eq("ko-sroberta") & classic.model.eq("LR C=1 w=balanced") & classic.threshold.isna(), "역풍 F1"].iloc[0]))]
    for r in classic.drop_duplicates("family").head(n).itertuples():
        out.append(dict(type="classic", feature=r.feature, model=r.model,
                        threshold=None if pd.isna(r.threshold) else float(r.threshold),
                        search_f1=float(classic.loc[r.Index, "역풍 F1"])))
    for i, row in trans.drop_duplicates("model").head(n).iterrows():
        out.append(dict(type="transformer", model=row.model, lr=float(row.lr), weighted=bool(row.weighted), epoch=int(row.epoch),
                        threshold=None if pd.isna(row.threshold) else float(row.threshold), search_f1=float(row["역풍 F1"])))
    return out


def oof_predict(cfg, texts, y, seed, repeats=1):
    """cfg 를 5-fold 교차검증한 지표(반복 평균)와 마지막 반복의 예측."""
    texts, y = np.asarray(texts, dtype=object), np.asarray(y, dtype=object)
    scores, pred = [], None
    for r in range(repeats):
        folds = list(StratifiedKFold(5, shuffle=True, random_state=seed + r).split(texts, y))
        pred = np.empty(len(y), dtype=object)
        if cfg["type"] == "classic":
            if cfg["feature"].startswith("tfidf:"):
                for tr, va in folds:
                    pred[va] = classic_predict(cfg, texts[tr], y[tr], texts[va])
            else:
                names = list(embedders.EMBEDDERS) if cfg["feature"] == "concat(all)" else [cfg["feature"]]
                x = np.hstack([embedders.encode(n, list(texts)) for n in names]) / np.sqrt(len(names))
                th = cfg.get("threshold")
                for tr, va in folds:
                    m = models()[cfg["model"]][2]().fit(x[tr], y[tr])
                    pred[va] = decide(m.predict_proba(x[va]), m.classes_, th)
        else:
            for tr, va in folds:
                pred[va] = transformer_predict(cfg, texts[tr], y[tr], texts[va], seeds=(seed + r,))
        scores.append(metrics(y, pred))
    return pd.DataFrame(scores).mean().to_dict(), pred
