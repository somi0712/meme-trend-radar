def badge(stage, target, target_multiple, tiktok, risk):
    if risk == "빨강":
        return "사용 비추천"
    if stage == "보류":
        return "판정 보류"
    if stage == "하락":
        return "사용 비추천"
    if risk == "회색":
        return "판정 보류"
    if stage == "정점":
        return "막차 주의"
    if target in {"상승", "재소비"} and target_multiple and risk == "초록":
        return "타깃 한정 활용"
    if stage in {"상승", "재소비"} and tiktok == "상승" and risk == "초록":
        return "지금 활용"
    return "초기 테스트"


def deciding_reason(stage, risk, badge_name):
    """badge() 가 이 배지를 낸 첫 번째 조건을 한 문장으로."""
    if risk == "빨강":
        return "맥락·권리 위험이 빨강이라 사용하지 않습니다."
    if stage == "보류":
        return "검색 추세 근거가 부족해 판정하지 않습니다."
    if stage == "하락":
        return "검색 추세가 하락 단계입니다. 위험 색이나 댓글 반응과 관계없이 비추천입니다."
    if risk == "회색":
        return "맥락·권리 검수가 안 돼 판정하지 않습니다."
    if stage == "정점":
        return "검색 추세가 정점이라 곧 늦을 수 있습니다."
    if badge_name in {"타깃 한정 활용", "지금 활용"}:
        return "상승 신호가 있고 위험이 초록입니다."
    return f"'지금 활용' 조건(상승 신호 + 틱톡 관측 + 위험 초록)을 채우지 못했습니다. 현재 단계 {stage}, 위험 {risk}."
