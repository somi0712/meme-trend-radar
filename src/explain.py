"""LLM 설명의 근거 대조. LLM 은 근거 줄을 '고르기만' 하고, 화면의 문장은 항상 근거 원문이다.

LLM 한 줄이 인용 번호의 근거에 글자 그대로(기호·공백 제외) 들어 있으면 그 근거를 고른 것으로 인정한다.
바꿔 쓴 문장·덧붙인 해석·결론은 버린다(근거를 잘못 읽는 것을 막기 위해). 핵심 근거(검색 단계·위험·직접 언급 반응)는 LLM 이 빠뜨려도 넣는다.
"""
import re

URL = re.compile(r"https?://\S+")
CITE = re.compile(r"\[(\d+)\]")


def _plain(text):
    return re.sub(r"[^0-9a-z가-힣.%]", "", URL.sub("", str(text)).lower()).strip(".")


def _is_core(item):
    return item.startswith(("네이버", "직접 언급")) or (item.startswith("맥락 ") and "/ IP " in item)


def select(text, items, verdict):
    """(선택된 근거 번호 목록, 버린 LLM 줄 목록)."""
    chosen, dropped = [], []
    for raw in str(text).split("\n"):
        line = raw.strip()
        if not re.search(r"[0-9A-Za-z가-힣]", line) or _plain(line) == _plain(f"판정: {verdict}"):
            continue
        refs = [int(n) for n in CITE.findall(line)]
        body = _plain(CITE.sub("", re.sub(r"^[-*•]\s*", "", line)))
        match = [n for n in refs if 1 <= n <= len(items) and len(body) >= 4 and body in _plain(items[n - 1])]
        if match:
            chosen += [n for n in match if n not in chosen]
        else:
            dropped.append(line)
    return chosen, dropped


def explain(text, items, verdict):
    """화면에 보일 설명과 점검 기록."""
    chosen, dropped = select(text, items, verdict)
    added = [i for i, item in enumerate(items, 1) if _is_core(item) and i not in chosen]
    fallback = not chosen
    numbers = list(range(1, len(items) + 1)) if fallback else sorted(added + chosen)
    lines = [f"판정: {verdict}"] + [f"- {URL.sub('', items[n - 1]).rstrip(' ·')} [{n}]" for n in numbers]
    source = ("근거 원문 전체 (LLM 이 고른 근거 없음)" if fallback else
              f"LLM 이 고른 근거 {len(chosen)}건" + (f" + 빠뜨린 핵심 근거 {len(added)}건" if added else "") + " · 문장은 원문")
    return {"explanation": "\n".join(lines), "explanation_source": source, "explanation_dropped": dropped}
