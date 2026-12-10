def draft(row, use):
    if row["risk"] in {"빨강", "회색"} or row["stage"] in {"하락", "보류"}:
        return ""
    if row["risk"] == "노랑":
        return f"{use} 초안은 맥락과 권리 검수 후 소규모로 테스트하세요."
    return f"{use}에서 브랜드 상황을 한 문장으로 먼저 보여주고, 고객이 공감할 반응을 마지막에 짧게 붙여보세요."
