import pandas as pd

from src import explain as grounding
from src.copywriter import draft
from src.evidence import canonical, evidence_tables, resolve, snapshot_date


def answer(question, memes, verdicts, context_search=None, explain=None, *, legacy=False):
    meme_id = resolve(question, memes)
    matched = verdicts.loc[verdicts.id.eq(meme_id)]
    if matched.empty:
        supporting = ["질문에 대응하는 일간 판정 근거 부족"]
        if legacy:
            _, _, backlash, baseline, _, cards = evidence_tables()
            query = canonical(question)
            matches = []
            for key, (head, fields) in cards.items():
                names = [key, *fields.get("별칭", "").split(",")]
                matches.extend((len(canonical(name)), key) for name in names
                               if len(canonical(name)) >= 2 and canonical(name) in query)
            if matches:
                _, key = max(matches)
                head, fields = cards[key]
                supporting.append(f"{head} · {fields.get('리스크', '')}")
                if key in baseline.index:
                    supporting.append(f"BERTopic 과제#2 기준선 {baseline.at[key, '단계']}")
                if key in backlash.index and pd.notna(backlash.at[key, "역풍비율"]):
                    supporting.append(f"기존 댓글 표본(과제#2 스냅샷) 역풍 {backlash.at[key, '역풍비율']:.1%} "
                                      f"({int(backlash.at[key, '언급'])}건)")
        return {"verdict": "판정 보류", "evidence": supporting, "copy": ""}
    row = matched.iloc[0]
    supporting = [
        f"네이버 검색어트렌드 {row.date} · {row.stage} · {row.reason}",
        f"틱톡 수동 관측 {row.tiktok}",
        f"여성 25~34세 네이버 검색량 단계 {row.target_stage} (검색 추세 단계이며 관심이 높다는 뜻은 아님)",
        f"맥락 {row.context_risk} / IP {row.ip_risk} · {row.risk_reason}",
    ]
    if row.usage_latest:
        supporting.append(f"사용 수집본 {snapshot_date().date()} 내 유효 고유 댓글 {row.comment_n}건")
        supporting.append(f"최근 영상 표본 사용 근거 {row.usage_status} · 최근 영상 {row.usage_latest} · {row.usage_urls}")
    reaction_rate = pd.to_numeric(row.get("current_reaction_rate"), errors="coerce")
    if row.get("current_reaction_n", 0) > 0 and pd.notna(reaction_rate):
        supporting.append(f"직접 언급 댓글 표본({snapshot_date().date()}) {row.current_reaction_n}건 중 분류기가 역풍으로 예측한 비율 "
                          f"{reaction_rate:.1%} (04 반응 분류기 · 사람 검수 전)")
    if row.legacy_stage:
        supporting.append(f"BERTopic 과제#2 기준선 {row.legacy_stage}")
    previous_rate = pd.to_numeric(row.get("backlash_rate"), errors="coerce")
    if row.backlash_n and pd.notna(previous_rate):
        supporting.append(f"기존 댓글 표본(과제#2 스냅샷) 역풍 {previous_rate:.1%} ({row.backlash_n}건)")
    if context_search:
        supporting.extend(context_search(question))
    result = {"verdict": row.badge, "evidence": supporting, "copy": draft(row, "해당 콘텐츠")}
    if explain:
        listed = "\n".join(f"- {grounding.URL.sub('', item).rstrip(' ·')} [{i}]" for i, item in enumerate(supporting, 1))
        text = explain(
            f"'{question}'에 대한 판정 설명을 작성하세요. 판정 {row.badge}는 바꾸지 않습니다.\n"
            f"첫 줄은 '판정: {row.badge}'입니다. 그다음에는 아래 근거 줄 가운데 판단에 필요한 줄을 "
            f"'- 내용 [번호]' 모양 그대로 한 줄씩 옮겨 쓰세요. '맥락 · IP' 위험 줄은 반드시 넣습니다. "
            f"제목, 구분선, 근거에 없는 해석·추측·조언은 넣지 마세요.\n\n{listed}"
        )
        result["llm_explanation"] = text
        result.update(grounding.explain(text, supporting, row.badge))
    return result
