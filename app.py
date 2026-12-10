"""밈타 웹앱: 밈과 용도를 입력하면 규칙 판정·근거·추세를 보여준다.

실행: .venv/bin/streamlit run app.py
"""
import altair as alt
import pandas as pd
import streamlit as st

from config import DATA, OUT
from src.agent import answer
from src.evidence import evidence_tables, resolve, snapshot_date
from src.timing import deciding_reason

ICON = {"지금 활용": "🟢", "타깃 한정 활용": "🟢", "초기 테스트": "🟡", "막차 주의": "🟡",
        "사용 비추천": "🔴", "판정 보류": "⚪"}
STAGE_ORDER = ["태동", "상승", "정점", "하락", "재소비", "보류"]
BADGE_RANK = {name: rank for rank, name in enumerate(ICON)}  # 쓸 수 있는 순서

st.set_page_config(page_title="밈타 · 이 밈 지금 써도 돼?", page_icon="📡", layout="wide")
st.title("📡 밈타 · 이 밈 지금 써도 돼?")
st.caption("중소 브랜드 마케터와 공공기관 홍보 담당자를 위한 밈 타이밍·위험 점검 도구")

if not (OUT / "timing.csv").exists():
    st.error("판정 결과가 없습니다. 터미널에서 `python run_all.py` 를 먼저 실행하세요.")
    st.stop()

data = pd.read_csv(OUT / "timing.csv", keep_default_na=False)
catalog = pd.read_csv(DATA / "memes.csv", keep_default_na=False)
st.info(f"검색량 판정 기준일 **{data.date.max()}** · 댓글·영상 수집본 **{snapshot_date().date()}** · "
        f"판정 대상 {len(data)}개 밈\n\n위험 검수는 AI 1차 검수이며 사람 확인 전입니다. 최종 결정 전에 근거를 직접 확인하세요.")


counts = data.badge.value_counts()
for column, (name, icon) in zip(st.columns(len(ICON)), ICON.items()):
    column.metric(f"{icon} {name}", f"{counts.get(name, 0)}개")


def examples():
    """오늘 데이터에서 성격이 다른 질문 셋: 쓸 수 있는 밈, 댓글이 많은 밈, 데이터 밖 밈."""
    ranked = data.assign(rank=data.badge.map(BADGE_RANK), n=pd.to_numeric(data.current_reaction_n, errors="coerce"))
    best = ranked.sort_values(["rank", "n"], ascending=[True, False]).iloc[0]["name"]
    busy = ranked.loc[ranked["name"].ne(best)].sort_values("n", ascending=False).iloc[0]["name"]
    return [f"{best} 써도 돼?", f"{busy} 카페 신메뉴 릴스에 써도 돼?", "아직 없는 새 밈 써도 돼?"]


def ask_example(text):
    st.session_state.question = text
    st.session_state.picked = None


def ask_picked():
    if st.session_state.picked:
        st.session_state.question = f"{st.session_state.picked} 써도 돼?"


def context_search(meme_id):
    def search(_query):
        cards = evidence_tables()[-1]
        wanted = set(data.loc[data.id.eq(meme_id), "card_id"])
        return [f"{head} · {fields.get('리스크', '')} · {fields.get('출처', '')}"
                for head, fields in cards.values() if head in wanted]
    return search


ask, board, industry_tab, about = st.tabs(["밈 물어보기", "전체 판정", "업종별 추천", "판정 방법"])

with ask:
    left, right = st.columns([3, 2])
    question = left.text_input("밈 이름과 쓰려는 용도를 적고 Enter 를 누르세요", key="question",
                               placeholder=f"예: {examples()[1]}")
    right.selectbox("또는 목록에서 선택", data.name, index=None, placeholder="밈 선택",
                    key="picked", on_change=ask_picked)
    for number, (column, text) in enumerate(zip(st.columns(3), examples())):
        column.button(text, key=f"example_{number}", on_click=ask_example, args=(text,), width="stretch")
    meme_id = resolve(question, catalog) if question else None

    if not question:
        st.write("질문을 입력하거나, 위의 예시를 누르거나, 목록에서 밈을 선택하세요.")
    elif meme_id not in set(data.id):
        st.warning("⚪ 판정 보류 · 이 밈은 오늘의 판정 대상에 없습니다. 추측해서 답하지 않습니다.")
        held = answer(question, catalog, data, legacy=True)
        if len(held["evidence"]) > 1:
            st.subheader("참고: 이전에 모은 자료 (판정 근거 아님)")
            for item in held["evidence"][1:]:
                st.markdown(f"- {item}")
        st.caption("철자를 확인하거나 목록에서 선택해 보세요. 판정 대상 전체는 '전체 판정' 탭에 있습니다.")
    else:
        row = data.loc[data.id.eq(meme_id)].iloc[0]
        result = answer(question, catalog, data, context_search(meme_id), legacy=True)
        st.header(f"{ICON.get(row.badge, '⚪')} {row['name']} · {row.badge}")
        st.markdown(f"**결정 이유:** {deciding_reason(row.stage, row.risk, row.badge)}")
        a, b, c = st.columns(3)
        a.subheader("① 타이밍")
        a.write(f"**{row.stage}** · {row.reason}")
        b.subheader("② 반응")
        mentions = int(float(row.current_reaction_n or 0))
        rate = pd.to_numeric(row.current_reaction_rate, errors="coerce")
        if mentions and pd.notna(rate):
            b.write(f"밈을 직접 언급한 댓글 **{mentions}건 중 {round(rate * mentions)}건**({rate:.1%})을 "
                    "분류기가 역풍으로 예측")
            b.caption("밈 피로와 브랜드 사용 비판이 함께 들어간 값입니다. 광고 수용도가 아니며 배지에 직접 반영하지 않습니다.")
        else:
            b.write("직접 언급 댓글 표본 없음")
        c.subheader("③ 맥락·권리")
        c.write(f"위험 **{row.risk}** (맥락 {row.context_risk} / 권리 {row.ip_risk})")
        c.caption(row.risk_reason)
        if result["copy"]:
            st.success(result["copy"])
        else:
            st.error("위험 신호 또는 타이밍 때문에 카피를 제안하지 않습니다.")

        history_file = OUT / "live_timeline.csv"
        if history_file.exists():
            history = pd.read_csv(history_file, parse_dates=["date"])
            series = history.loc[history.id.eq(meme_id) & history.audience.eq("all"), ["date", "S"]]
            st.subheader("검색 추세 (앵커 대비 수준 · 7일 평균)")
            # 확대·이동을 끈 차트: 휠로 페이지를 내릴 때 축이 함께 바뀌지 않게 한다
            st.altair_chart(alt.Chart(series).mark_line().encode(
                x=alt.X("date:T", title="날짜"), y=alt.Y("S:Q", title="수준")), width="stretch")

        st.subheader("근거 원문")
        for number, item in enumerate(result["evidence"], 1):
            st.markdown(f"**[{number}]** {item}")

with board:
    keyword = st.text_input("밈 이름 검색", key="keyword")
    left, right = st.columns(2)
    stages = left.multiselect("단계 필터", STAGE_ORDER, default=[], placeholder="전체")
    badges = right.multiselect("배지 필터", list(ICON), default=[], placeholder="전체")
    table = data.sort_values("badge", key=lambda column: column.map(BADGE_RANK), kind="stable")
    if keyword:
        table = table.loc[table["name"].str.contains(keyword, case=False, regex=False)]
    if stages:
        table = table.loc[table.stage.isin(stages)]
    if badges:
        table = table.loc[table.badge.isin(badges)]
    table = table[["name", "badge", "stage", "risk", "target_stage", "current_reaction_n", "risk_reason"]]
    table.columns = ["밈", "배지", "단계", "위험", "여성 25~34세 단계", "직접 언급 댓글", "위험 사유"]
    st.caption(f"{len(table)}개 · 쓸 수 있는 배지부터 정렬")
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("CSV 내려받기", table.to_csv(index=False).encode("utf-8-sig"), "meme_verdicts.csv", "text/csv")

with industry_tab:
    ranked = pd.read_csv(OUT / "top5.csv")
    tagged = data.assign(industry=data.industries.str.split("|")).explode("industry")
    tagged = tagged.loc[tagged.industry.ne("")]
    industries = sorted(set(tagged.industry) | set(ranked.industry))
    if ranked.empty:
        st.info("이번 기준일에는 추천 조건(위험 초록 + 태동·상승·정점·재소비)을 충족한 밈이 없습니다. "
                "아래는 추천이 아니라, 업종에 연결된 밈의 현재 판정을 확인하는 참고 목록입니다.")
    industry = st.selectbox("업종", industries)
    shown = ranked.loc[ranked.industry.eq(industry), ["name", "score", "badge", "stage"]]
    if not shown.empty:
        st.subheader("추천")
        shown.columns = ["밈", "점수", "배지", "단계"]
        st.dataframe(shown, hide_index=True, width="stretch")
        st.caption("점수 = 단계 40 + 업종 적합도 35 + 모멘텀 25.")
    st.subheader("이 업종에 연결된 밈의 현재 판정 (참고)")
    related = tagged.loc[tagged.industry.eq(industry)].sort_values(
        "badge", key=lambda column: column.map(BADGE_RANK), kind="stable")[["name", "badge", "stage", "risk"]]
    related.columns = ["밈", "배지", "단계", "위험"]
    st.dataframe(related, hide_index=True, width="stretch")
    st.caption("업종·적합도 값은 AI 제안값입니다.")

with about:
    st.markdown("""
**판정은 규칙이 합니다. 이 웹앱은 LLM 을 호출하지 않으며, LLM 설명 실험은 07·08 노트북에 있습니다.**

1. **타이밍** — 네이버 일간 검색량을 기준어(앵커) 대비 수준으로 바꿔 태동·상승·정점·하락·재소비를 판정
2. **위험** — 맥락 카드, 민감 표현 규칙, 권리(IP), 검수 기록을 초록·노랑·빨강·회색으로 판정
3. **반응** — 밈을 직접 언급한 유튜브 댓글의 역풍 신호(분류기 예측) (참고 지표, 배지에는 직접 반영하지 않음)

**한계:** 틱톡·인스타그램 관측이 없고, 정답셋과 위험 검수는 사람 확인 전입니다. 추천 성능이 검증된 서비스는 아닙니다.
""")
