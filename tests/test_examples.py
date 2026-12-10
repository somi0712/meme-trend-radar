import pandas as pd

from src.examples import CHECKS, RELAXABLE, REQUIRED, pick_stable


def row(name, month, **failed):
    base = {"name": name, "source_month": month, "S28": 0.1, "comment_n": 100, **{c: True for c in CHECKS}}
    base.update({{"green": REQUIRED[0], "reactions": REQUIRED[1], "falling": RELAXABLE[4], "volume": RELAXABLE[5]}[k]: False
                 for k in failed})
    return base


def test_required_checks_are_never_relaxed():
    table = pd.DataFrame([row("회색", "2026-11", green=1), row("반응없음", "2026-11", reactions=1)])
    assert pick_stable(table)[0] is None


def test_more_passed_checks_beats_newer_month():
    table = pd.DataFrame([row("최신", "2026-11", falling=1, volume=1), row("안정", "2026-10", falling=1)])
    assert pick_stable(table)[0]["name"] == "안정"
