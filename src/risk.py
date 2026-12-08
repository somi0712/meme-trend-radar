import re


def assess(meme, facts, overrides):
    card = facts["card"][1] if facts["card"] else {}
    text = " ".join([meme["name"], meme.get("context_note", ""), card.get("리스크", "")])
    context = "회색"
    reason = "맥락 검수 대기"
    if card.get("위험도") in {"높음", "중간", "낮음"}:
        context = {"높음": "빨강", "중간": "노랑", "낮음": "초록"}[card["위험도"]]
        reason = "맥락 카드 " + facts["card"][0]
    if context != "빨강" and re.search(r"비속어|비하|혐오|종교|이혼|조롱|욕설|민감", text):
        context, reason = "노랑", "민감 맥락 규칙 검출"
    ip = {"character": "노랑", "music": "노랑", "person": "노랑", "unknown": "회색",
          "original": "초록"}.get(meme.get("ip"), "회색")
    if overrides is not None:
        context, ip, reason = overrides.context, overrides.ip, overrides.reason
    elif facts["backlash_n"] >= 10 and facts["backlash_rate"] >= 0.2 and context == "초록":
        context, reason = "노랑", reason + " · 기존 댓글 표본 역풍 20% 이상"
    priority = {"초록": 0, "회색": 1, "노랑": 2, "빨강": 3}
    return context, ip, max((context, ip), key=priority.get), reason
