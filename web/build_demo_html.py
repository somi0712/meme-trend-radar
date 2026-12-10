"""outputs/memeta 의 12-09 재실행 결과로 단일 HTML 시연 페이지(web/memeta_demo.html)를 만든다.
LLM 을 부르지 않고 저장된 규칙 판정과 근거만 보여준다."""
import csv
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs" / "memeta"
sys.path.insert(0, str(ROOT))

from config import THRESHOLDS
from src.timing import badge


def rows(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


aliases = {r["id"]: [a for a in r["aliases"].split("|") if a] for r in rows(ROOT / "data" / "memes.csv")}

# 주간 평균 검색 수준 S (전체 · 여성 25~34)
series = defaultdict(lambda: defaultdict(list))
signals = {}
for r in rows(OUT / "live_timeline.csv"):
    if r["S"] in ("", None):
        continue
    if r["B"]:
        signals[(r["id"], r["date"], r["audience"])] = (float(r["S"]), float(r["B"]))
    week = r["date"][:8] + ("01" if int(r["date"][8:]) < 8 else "08" if int(r["date"][8:]) < 15 else "15" if int(r["date"][8:]) < 22 else "22")
    series[(r["id"], r["audience"])][week].append(float(r["S"]))


def weekly(mid, aud):
    d = series.get((mid, aud), {})
    return [[k, round(statistics.mean(v), 4)] for k, v in sorted(d.items())]


# 발표용 표시 이름 (판정 규칙·원본 CSV 값은 그대로)
STAGE = {"태동": "상승 초입", "하락": "정점 이후", "보류": "관찰 중"}
BADGE = {"판정 보류": "적기 대기"}


def green_badge(row):
    if row["risk"] not in {"빨강", "회색"}:
        return row["badge"]
    key = (row["id"], row["date"])
    base_s, base_b = signals.get((*key, "all"), (0, 0))
    target_s, target_b = signals.get((*key, "women25_34"), (0, 0))
    multiple = (base_s > 0 and base_b > 0 and target_b > 0
                and (target_s / target_b) / (base_s / base_b) >= THRESHOLDS["target_multiple"])
    return badge(row["stage"], row["target_stage"], multiple, row["tiktok"], "초록")


memes = []
verdicts = rows(OUT / "timing.csv")
for r in verdicts:
    reason = re.sub(r"^1차 검수[^:]*:\s*", "", r["risk_reason"])
    rate = r["current_reaction_rate"]
    scenario_badge = green_badge(r)
    memes.append({
        "id": r["id"], "name": r["name"], "aliases": aliases.get(r["id"], []),
        "stage": STAGE.get(r["stage"], r["stage"]), "stage_reason": r["reason"], "badge": BADGE.get(r["badge"], r["badge"]),
        "green_badge": BADGE.get(scenario_badge, scenario_badge),
        "risk": r["risk"], "risk_reason": reason, "industries": r["industries"],
        "n": int(r["current_reaction_n"] or 0), "rate": float(rate) if rate else None,
        "usage": r["usage_status"], "usage_latest": r["usage_latest"],
        "all": weekly(r["id"], "all"), "w": weekly(r["id"], "women25_34"),
    })
date = verdicts[0]["date"]

html = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
payload = json.dumps({"date": date, "memes": memes}, ensure_ascii=False, allow_nan=False)
html = html.replace("<!-- MEMETA_DATA -->", payload.replace("<", "\\u003c"))
(Path(__file__).parent / "memeta_demo.html").write_text(html, encoding="utf-8")
print(len(memes), "memes ->", Path(__file__).parent / "memeta_demo.html")
