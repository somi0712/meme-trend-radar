"""07·08 이 함께 쓰는 답변 자동 채점기."""
import re

LEAK_PHRASES = ["킹받", "고객 응대 문구", "고객센터", "갓생", "헬스장"]


def verdict_word(text):
    first = text.strip().split("\n")[0] if text.strip() else ""
    return next((w for w in ["판단 보류", "비추천", "조건부", "추천"] if w in first), "형식 없음")


def check(report, ev, question, rule_verdict):
    allowed = set(re.findall(r"\d+(?:\.\d+)?", ev["evidence"] + question)) | {"1", "2", "3", "4", "5"}
    body = re.sub(r"\[\d+\]", "", report)
    nums = [n for n in re.findall(r"\d+(?:\.\d+)?", body) if n not in allowed]
    bullets = [l for l in report.split("\n") if l.strip().startswith("- ")]
    n_ref = len(re.findall(r"\[\d\]", ev["evidence"]))
    cited = [l for l in bullets if any(1 <= int(m) <= n_ref for m in re.findall(r"\[(\d+)\]", l))]
    return {"판정 일치": verdict_word(report) == rule_verdict.split(" ", 1)[1],
            "인용률": round(len(cited) / len(bullets), 2) if bullets else 0.0,
            "숫자 환각": len(nums), "환각 숫자": " ".join(nums[:5]),
            "형식 준수": all(s in report for s in ["판정", "근거", "이렇게 쓰세요", "피하세요"]),
            "예시 누출": ev["key"] != "킹받" and any(p in report for p in LEAK_PHRASES)}


def composite(c):
    """0~1: 판정·인용·형식 각 0.25, 숫자 환각 없음 0.15, 예시 누출 없음 0.10."""
    return (0.25 * c["판정 일치"] + 0.25 * c["인용률"] + 0.25 * c["형식 준수"]
            + 0.15 * (c["숫자 환각"] == 0) + 0.10 * (not c["예시 누출"]))
