import pandas as pd
import streamlit as st

from config import DATA, OUT
from src.agent import answer
from src.evidence import evidence_tables, resolve

st.set_page_config(page_title="밈타 v4", layout="wide")
st.title("밈타 v4")
demo = st.sidebar.checkbox("데모 데이터", value=not (OUT / "timing.csv").exists())  # 실측 결과가 있으면 실측을 기본으로
path = OUT / "demo" if demo else OUT
if demo:
    st.info("합성 데이터 시연")
if not (path / "timing.csv").exists():
    st.info("터미널에서 python run.py demo 또는 python run.py daily를 먼저 실행하세요.")
    st.stop()
data = pd.read_csv(path / "timing.csv", keep_default_na=False)
catalog = pd.read_csv((path if demo else DATA) / "memes.csv", keep_default_na=False)
st.caption(f"데이터 기준일 {data.date.max()}")
top, detail, all_rows, validation = st.tabs(["업종별 TOP5", "밈 판정", "전체표", "사후 검증"])
with top:
    ranked = pd.read_csv(path / "top5.csv")
    if ranked.empty:
        st.info("추천 조건을 충족한 밈이 없습니다.")
    else:
        industry = st.selectbox("업종", ranked.industry.unique())
        st.dataframe(ranked.loc[ranked.industry.eq(industry), ["name", "score", "badge", "stage"]], hide_index=True)
with detail:
    # 입력 → 판정 → 근거 순서. 입력문에서 밈을 찾고, 못 찾을 때만 목록에서 고르게 한다.
    question = st.text_input("밈 이름과 사용 용도", f"카페 신메뉴 릴스에 {data.name.iloc[0] if demo else '야르'}",
                             placeholder="예: 카페 신메뉴 릴스에 야르")
    meme_id = resolve(question, catalog)
    if meme_id is None:
        st.caption("입력에서 밈 이름을 찾지 못했습니다. 목록에서 고르세요.")
        name = st.selectbox("밈", data.name)
        meme_id = data.loc[data.name.eq(name), "id"].iloc[0]
        question = f"{name} · {question}"
    matched = data.loc[data.id.eq(meme_id)]
    row = matched.iloc[0] if not matched.empty else None
    def recover_context(query):
        cards = evidence_tables()[-1]
        matched = data.loc[data.id.eq(resolve(query, catalog)), "card_id"]
        if matched.empty:
            return []
        return [f"{head} · {fields.get('리스크', '')} · {fields.get('출처', '')}"
                for head, fields in cards.values() if head == matched.iloc[0]]
    result = answer(question, catalog, data, None if demo else recover_context, legacy=not demo)
    if row is None:
        st.subheader(result["verdict"])
    else:
        st.subheader(f"{result['verdict']} · {row.stage}")
        st.write(row.reason)
        st.write(f"맥락 {row.context_risk} · IP {row.ip_risk} · 틱톡 {row.tiktok} · 여성 25~34세 {row.target_stage}")
    if result["copy"]:
        st.success(result["copy"])
    st.caption("규칙 판정과 번호를 붙인 근거")
    for i, item in enumerate(result["evidence"], 1):
        st.text(f"[{i}] {item}")
    if row is not None and (path / "live_timeline.csv").exists():
        history = pd.read_csv(path / "live_timeline.csv", parse_dates=["date"])
        series = history.loc[history.id.eq(row.id) & history.audience.eq("all"), ["date", "S"]]
        st.line_chart(series, x="date", y="S", x_label="날짜", y_label="앵커 대비 검색 수준 · 7일 평균")
    for name in ("instagram_evidence.csv", "youtube_weekly.csv"):
        file = path / name
        if row is not None and file.exists():
            table = pd.read_csv(file)
            relevant = table.loc[table.id.eq(row.id)]
            if not relevant.empty:
                st.dataframe(relevant, hide_index=True)
with all_rows:
    st.dataframe(data[["name", "stage", "badge", "risk", "target_stage", "usage_status", "comment_n"]], hide_index=True)
with validation:
    files = sorted(path.glob("metrics_*.json"))
    if files:
        chosen = st.selectbox("검증 실행", [f.stem.removeprefix("metrics_") for f in files])
        st.json((path / f"metrics_{chosen}.json").read_text(encoding="utf-8"))
        st.dataframe(pd.read_csv(path / f"confusion_{chosen}.csv"), hide_index=True)
    else:
        st.info("저장된 검증 결과가 없습니다.")
