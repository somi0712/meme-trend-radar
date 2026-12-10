import pandas as pd

from src import explain
from src.evidence import evidence_tables, meme_cards

ITEMS = ["네이버 검색어트렌드 2026-11-25 · 태동 · 뚜렷한 상승·정점 기준에 미달",
         "여성 25~34세 네이버 검색량 단계 태동 (검색 추세 단계이며 관심이 높다는 뜻은 아님)",
         "맥락 노랑 / IP 노랑 · 조롱 소지"]


def test_invented_or_reversed_reading_is_dropped():
    for line in ("- 주로 25~34세 여성 사이에서 관심이 있음 [2]",
                 "- 네이버 검색어트렌드 2026-11-25 · 태동 · 뚜렷한 상승·정점 기준에 도달 [1]",
                 "- 태동 [7]"):
        out = explain.explain(f"판정: 판정 보류\n{line}", ITEMS, "판정 보류")
        assert out["explanation_dropped"] == [line]
        assert "관심이 있음" not in out["explanation"] and "기준에 도달" not in out["explanation"]


def test_selected_lines_show_original_text_and_keep_risk():
    out = explain.explain("판정: 판정 보류\n- 네이버 검색어트렌드 2026-11-25 · 태동 [1]", ITEMS, "판정 보류")
    assert out["explanation_dropped"] == []
    assert f"- {ITEMS[0]} [1]" in out["explanation"] and f"- {ITEMS[2]} [3]" in out["explanation"]
    assert ITEMS[1] not in out["explanation"]


def test_only_own_cards_are_attached():
    memes = pd.DataFrame([dict(id="X1", name="거제 야호", aliases="리센느", legacy_key=""),
                          dict(id="X2", name="밤양갱", aliases="", legacy_key="밤양갱")])
    verdicts = pd.DataFrame([dict(id="X1", card_id=""), dict(id="X2", card_id="")])
    cards = evidence_tables()[-1]
    assert meme_cards("거제 야호 써도 돼?", memes, verdicts, cards) == ["맥락 카드 없음 · 이 밈 전용 카드가 아직 없음"]
    found = meme_cards("밤양갱 써도 돼?", memes, verdicts, cards)
    assert len(found) == 1 and "밤양갱" in found[0]
