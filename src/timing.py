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
