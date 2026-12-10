"""웹앱 화면 동작 점검 (저장된 판정 결과를 그대로 사용)."""
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
TIMING = pd.read_csv(ROOT / "outputs/memeta/timing.csv", keep_default_na=False)


def run():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    assert not app.exception
    return app


def text_of(app):
    parts = [e.value for kind in (app.header, app.subheader, app.markdown, app.info, app.warning, app.caption)
             for e in kind]
    return "\n".join(map(str, parts))


def test_first_screen_shows_badge_counts_and_examples():
    app = run()
    counts = {m.label: str(m.value) for m in app.metric}
    for name, n in TIMING.badge.value_counts().items():
        assert any(name in label and value.startswith(str(n)) for label, value in counts.items())
    assert [b for b in app.button if b.key and b.key.startswith("example_")]


def test_example_button_shows_verdict():
    app = run()
    app.button(key="example_0").click().run()
    assert not app.exception
    assert any("·" in h.value for h in app.header)
    assert "근거 원문" in text_of(app)


def test_every_meme_in_the_list_renders():
    app = run()
    for name in TIMING["name"]:
        app.selectbox(key="picked").select(name).run()
        assert not app.exception, name
        assert any(name in h.value for h in app.header), name


def test_unknown_meme_is_held_not_guessed():
    app = run()
    app.text_input(key="question").input("존재하지않는밈xyz 써도 돼?").run()
    assert not app.exception
    assert any("판정 보류" in w.value for w in app.warning)


def test_industry_tab_is_not_empty_when_nothing_is_recommended():
    app = run()
    assert [s for s in app.selectbox if s.label == "업종"]
