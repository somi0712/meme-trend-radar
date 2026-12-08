"""Apply the course's embedding + balanced LR model to explicit meme mentions."""

import argparse
import re
from pathlib import Path

import pandas as pd

from config import DATA
from src.evidence import canonical, usage_snapshot


def clean(text):
    text = re.sub(r"https?://\S+|@\S+", " ", str(text))
    return " ".join(text.split())


def classify_snapshot(path=None, *, device=None, offline=False, use_best=False):
    folder = usage_snapshot()
    path = path or folder
    from sentence_transformers import SentenceTransformer
    from sklearn.linear_model import LogisticRegression

    model_id = "jhgan/ko-sroberta-multitask"
    model = SentenceTransformer(model_id, device=device, local_files_only=offline)
    gold = pd.read_csv(DATA / "gold_backlash.csv").dropna(subset=["clean", "label"])
    catalog = pd.read_csv(DATA / "memes.csv", keep_default_na=False)
    snapshot = folder / "comments.csv"
    comments = pd.read_csv(snapshot).drop_duplicates(["cand_id", "comment_id"]).dropna(subset=["text"])
    comments["clean"] = comments.text.map(clean)
    comments["canonical"] = comments.clean.map(canonical)
    mentions = []
    for meme in catalog.loc[catalog.source_id.ne("")].itertuples():
        subset = comments.loc[comments.cand_id.eq(meme.source_id)]
        terms = {canonical(term) for term in [meme.name, *meme.aliases.split("|")]
                 if len(canonical(term)) >= 2 and not term.isascii()}
        mask = subset.canonical.map(lambda text: any(term in text for term in terms)).astype(bool)
        mentions.append(subset.loc[mask].assign(id=meme.id))
    mentions = pd.concat(mentions, ignore_index=True)
    labels = ["역풍", "호감", "중립"]
    method = "ko-SRoBERTa + balanced LR"
    best = None
    if use_best:                      # 04 의 탐색에서 고른 설정으로 다시 학습해 적용한다 (생성 모델은 제외)
        from src import search_clf
        best = search_clf.best_config()
        if best and best["type"] == "exaone":
            best = None
    if not mentions.empty:
        if best:
            method = search_clf.describe(best)
            mentions["label"] = search_clf.predict(best, gold.clean, gold.label, mentions.clean.tolist())
        else:
            classifier = LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42)
            classifier.fit(model.encode(gold.clean.tolist(), show_progress_bar=False), gold.label)
            mentions["label"] = classifier.predict(model.encode(mentions.clean.tolist(), show_progress_bar=False))
        counts = pd.crosstab(mentions.id, mentions.label).reindex(columns=labels, fill_value=0)
    else:
        counts = pd.DataFrame(columns=labels).rename_axis("id")
    counts = counts.reindex(catalog.loc[catalog.source_id.ne(""), "id"], fill_value=0)
    counts["mentions"] = counts[labels].sum(axis=1)
    counts["rate"] = counts["역풍"] / counts.mentions.where(counts.mentions.gt(0))
    counts["method"] = method
    counts["snapshot"] = f"{folder.name[:4]}-{folder.name[4:6]}-{folder.name[6:]}"
    Path(path).mkdir(parents=True, exist_ok=True)
    counts.reset_index().to_csv(Path(path) / f"comment_reactions_{folder.name}.csv", index=False, encoding="utf-8-sig")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    counts = classify_snapshot(args.output, device=args.device, offline=args.offline)
    print(f"밈 {len(counts)}개 · 직접 언급 댓글 {counts.mentions.sum()}건")
