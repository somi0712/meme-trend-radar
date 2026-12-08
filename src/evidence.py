import re

import pandas as pd

from config import DATA, NAVER_LAG_DAYS, ROOT


def canonical(text):
    return re.sub(r"[^\w]+", "", str(text).casefold()).replace("_", "")


def usage_snapshot():
    """data/YYYYMMDD 중 사용 증거(memes.csv·comments.csv)가 있는 가장 최근 폴더. 없으면 기존 11-23 폴더."""
    dirs = sorted(p for p in DATA.glob("????????") if p.is_dir() and re.fullmatch(r"\d{8}", p.name)
                  and (p / "memes.csv").exists() and (p / "comments.csv").exists())
    return dirs[-1] if dirs else DATA / "20261123"


def snapshot_date():
    return pd.Timestamp(usage_snapshot().name)


def evidence_tables():
    snapshot = usage_snapshot()
    usage = pd.read_csv(snapshot / "memes.csv").set_index("cand_id")
    comments = pd.read_csv(snapshot / "comments.csv").drop_duplicates(["cand_id", "comment_id"])
    comments = comments.loc[comments.text.fillna("").str.strip().ne("")]
    counts = comments.groupby("cand_id").size()
    backlash = pd.read_csv(ROOT / "outputs" / "meme_risk_table.csv").set_index("유행어")
    baseline = pd.read_csv(ROOT / "meme_word_lifecycle.csv").set_index("유행어")
    cards = {}
    for filename in ("meme_cards.md", "meme_cards_v4.md"):
        for block in (DATA / filename).read_text(encoding="utf-8").split("\n## ")[1:]:
            head, *lines = block.splitlines()
            fields = dict(line[2:].split(": ", 1) for line in lines
                          if line.startswith("- ") and ": " in line)
            if fields.get("데이터 키"):
                cards[fields["데이터 키"]] = (head, fields)
    reaction_file = snapshot / f"comment_reactions_{snapshot.name}.csv"
    reactions = pd.read_csv(reaction_file).set_index("id") if reaction_file.exists() else pd.DataFrame()
    return usage, counts, backlash, baseline, reactions, cards


def evidence(meme, tables, end=None):
    usage, counts, backlash, baseline, reactions, cards = tables
    key, source = meme.legacy_key, meme.source_id
    has_usage = source in usage.index and (end is None or end + pd.Timedelta(days=NAVER_LAG_DAYS) >= snapshot_date())
    has_reactions = has_usage and meme.id in reactions.index
    return {
        "current_reaction_n": int(reactions.at[meme.id, "mentions"]) if has_reactions else 0,
        "current_reaction_rate": reactions.at[meme.id, "rate"] if has_reactions else None,
        "usage_status": usage.at[source, "선정구분"] if has_usage else "",
        "usage_latest": usage.at[source, "90일내_최근업로드"] if has_usage else "",
        "usage_urls": usage.at[source, "증거_영상URL(상위 5개 채널)"] if has_usage else "",
        "comment_n": int(counts.get(source, 0)) if has_usage else 0,
        "legacy_stage": baseline.at[key, "단계"] if key in baseline.index else "",
        "backlash_n": int(backlash.at[key, "언급"]) if key in backlash.index else 0,
        "backlash_rate": backlash.at[key, "역풍비율"] if key in backlash.index else None,
        "card": cards.get(meme.name) or cards.get(key),
    }


def meme_cards(question, memes, verdicts, cards):
    """질문이 가리키는 밈의 맥락 카드만 돌려준다. 검색 순위만 높은 다른 밈 카드·일반 가이드는 근거로 쓰지 않는다."""
    meme_id = resolve(question, memes)
    meme = memes.loc[memes.id.eq(meme_id)]
    if meme.empty:
        return []
    meme = meme.iloc[0]
    names = {canonical(w) for w in [meme["name"], meme.legacy_key, *meme.aliases.split("|")] if len(canonical(w)) >= 2}
    card_id = set(verdicts.loc[verdicts.id.eq(meme_id), "card_id"]) - {""}
    found = []
    for head, fields in cards.values():
        keys = {canonical(w) for w in [fields.get("데이터 키", ""), *fields.get("별칭", "").split(",")]}
        if head in card_id or (fields.get("종류", "밈") == "밈" and names & keys):
            found.append(f"맥락 카드 {head} · {fields.get('리스크', '')} · {fields.get('출처', '')}")
    return found or ["맥락 카드 없음 · 이 밈 전용 카드가 아직 없음"]


def resolve(question, memes):
    query = canonical(question)
    aliases = [(canonical(word), row.id) for row in memes.itertuples()
               for word in [row.name, *row.aliases.split("|")] if len(canonical(word)) >= 2]
    matches = [(len(alias), meme_id) for alias, meme_id in aliases if alias in query]
    if matches:
        size = max(n for n, _ in matches)
        winners = {meme_id for n, meme_id in matches if n == size}
        if len(winners) == 1:
            return winners.pop()
    return None
