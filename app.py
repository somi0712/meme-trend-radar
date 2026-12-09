"""밈타 웹앱: 밈과 용도를 입력하면 규칙 판정·근거·추세를 보여준다. LLM 은 호출하지 않는다.

실행: streamlit run app.py
"""
import re
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from config import DATA, OUT
from src.agent import answer
from src.evidence import evidence_tables, resolve, snapshot_date
from src.timing import deciding_reason

# 배지 → (신호 톤, 짧은 설명). 순서 = 쓸 수 있는 순서
BADGES = {"지금 활용": ("green", "바로 써도 되는 밈"), "타깃 한정 활용": ("green", "특정 타깃에만"),
          "초기 테스트": ("yellow", "작게 시험해 볼 밈"), "막차 주의": ("yellow", "곧 늦을 수 있는 밈"),
          "사용 비추천": ("red", "쓰지 않는 편이 나은 밈"), "판정 보류": ("gray", "근거가 부족한 밈")}
RISK_TONE = {"초록": "green", "노랑": "yellow", "빨강": "red", "회색": "gray"}
STAGE_ORDER = ["태동", "상승", "정점", "하락", "재소비", "보류"]
BADGE_RANK = {name: rank for rank, name in enumerate(BADGES)}
ACCENT = "#1E5EFF"
# 데이터에 남은 검수 메모 문구는 화면에 내지 않는다
NOTE = re.compile(r"AI\(Claude\)\s*1차\s*검수[·\s]*사람\s*미확인:?\s*|\s*·\s*사람 검수 전")


def tidy(text):
    return NOTE.sub("", str(text)).strip()


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def lamps(tone):
    """신호등 세 칸: 빨강·노랑·초록 중 해당 톤만 켠다. 회색(보류)은 모두 꺼진다."""
    return '<span class="lamps">' + "".join(
        f'<i class="{c}{" on" if c == tone else ""}"></i>' for c in ("red", "yellow", "green")) + "</span>"


def badge(name):
    tone = BADGES.get(name, ("gray", ""))[0]
    return f'<span class="badge {tone}">{lamps(tone)}{escape(str(name))}</span>'


st.set_page_config(page_title="밈타 · 이 밈 지금 써도 돼?", page_icon=":material/radar:", layout="wide")
html("""
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>
:root { --bg:#fafafa; --card:#ffffff; --raised:#f4f4f5; --line:rgba(23,23,23,.08);
  --ink:#171717; --sub:#525252; --muted:#737373; --accent:#1E5EFF;
  --green:#16a34a; --yellow:#b45309; --red:#dc2626; --off:#e4e4e7;
  --ease:cubic-bezier(0.22,1,0.36,1); }
html, body, .stApp, [class*="css"], button, input, textarea { font-family:"Pretendard Variable",Pretendard,-apple-system,sans-serif !important; }
.stApp { background:var(--bg); color:var(--ink); }
[data-testid="stHeader"] { background:transparent; }
.block-container { max-width:1200px; padding:48px 32px 96px; }
h1,h2,h3 { color:var(--ink); letter-spacing:0; }
.num { font-variant-numeric:tabular-nums; }

/* 머리말 */
.masthead { display:flex; justify-content:space-between; align-items:flex-end; gap:24px; flex-wrap:wrap;
  padding-bottom:24px; border-bottom:1px solid var(--line); }
.brand { font-size:14px; font-weight:600; color:var(--ink); }
.brand span { color:var(--muted); font-weight:400; margin-left:8px; }
.masthead h1 { font-size:32px; line-height:1.15; font-weight:500; margin:12px 0 8px; padding:0; }
.masthead p { color:var(--sub); font-size:15px; margin:0; }
.meta { color:var(--muted); font-size:13px; font-variant-numeric:tabular-nums; text-align:right; line-height:20px; }
.meta b { color:var(--ink); font-weight:500; }

/* 배지별 개수 */
.counts { display:grid; grid-template-columns:repeat(6,1fr); margin:24px 0 8px;
  background:var(--card); border:1px solid var(--line); border-radius:12px; }
.counts > div { padding:16px 20px; border-left:1px solid var(--line); }
.counts > div:first-child { border-left:0; }
.counts .n { font-size:28px; line-height:1; font-weight:500; font-variant-numeric:tabular-nums; }
.counts .n.zero { color:var(--muted); }
.counts .t { display:flex; align-items:center; gap:8px; font-size:13px; color:var(--sub); margin-top:12px; }
.counts .s { font-size:12px; color:var(--muted); margin-top:4px; }

/* 신호등: 시그니처 */
.lamps { display:inline-flex; gap:3px; padding:3px 4px; border-radius:6px; background:#27272a; vertical-align:middle; }
.lamps i { width:6px; height:6px; border-radius:50%; background:#52525b; display:block; }
.lamps i.red.on { background:#f87171; } .lamps i.yellow.on { background:#fbbf24; } .lamps i.green.on { background:#4ade80; }
.badge { display:inline-flex; align-items:center; gap:8px; font-size:14px; font-weight:600; }
.badge.green { color:var(--green); } .badge.yellow { color:var(--yellow); }
.badge.red { color:var(--red); } .badge.gray { color:var(--muted); }
.tag { display:inline-block; font-size:12px; color:var(--sub); background:var(--raised); border-radius:4px; padding:2px 8px; margin-left:8px; }

/* 판정 블록: 화면의 중심 */
.panel { background:var(--card); border:1px solid var(--line); border-radius:16px; box-shadow:0 1px 2px rgba(0,0,0,.05); }
.verdict { padding:24px; margin:24px 0 32px; }
.verdict .name { font-size:28px; line-height:1.15; font-weight:500; margin:16px 0 8px; }
.verdict .why { color:var(--sub); font-size:15px; line-height:22px; }
.facts { display:grid; grid-template-columns:repeat(3,1fr); margin:24px -24px 0; border-top:1px solid var(--line); }
.facts > div { padding:20px 24px 0; border-left:1px solid var(--line); }
.facts > div:first-child { border-left:0; }
.facts .k { font-size:12px; color:var(--muted); }
.facts .v { font-size:18px; font-weight:500; margin:8px 0; font-variant-numeric:tabular-nums; }
.facts .d { font-size:13px; line-height:20px; color:var(--sub); }
.copyline { margin:24px -24px -24px; padding:16px 24px; border-top:1px solid var(--line); background:var(--raised);
  border-radius:0 0 15px 15px; font-size:14px; color:var(--ink); }
.copyline .k { font-size:12px; color:var(--muted); margin-right:12px; }
.copyline.none { color:var(--sub); }

.section { font-size:16px; font-weight:600; margin:32px 0 12px; }
.section span { font-size:13px; font-weight:400; color:var(--muted); margin-left:8px; }
.hint { color:var(--muted); font-size:14px; }
.evid { padding:4px 24px; }
.evid div { display:flex; gap:12px; padding:12px 0; border-top:1px solid var(--line); font-size:14px; line-height:20px; color:var(--ink); word-break:break-all; }
.evid div:first-child { border-top:0; }
.evid b { color:var(--muted); font-weight:400; font-variant-numeric:tabular-nums; min-width:28px; }

.grid3 { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }
.card { padding:20px; }
.card .k { font-size:12px; color:var(--muted); }
.card .v { font-size:18px; font-weight:500; margin:8px 0; }
.card .d { font-size:13px; line-height:20px; color:var(--sub); }
.card .row { display:flex; align-items:center; justify-content:space-between; }

/* 탭·입력·버튼 */
[data-testid="stTabs"] [role="tablist"] { gap:24px; border-bottom:1px solid var(--line); margin-top:16px; }
[data-testid="stTab"] { padding:12px 0; height:auto; background:transparent; }
[data-testid="stTab"] p { font-size:15px; font-weight:500; color:var(--muted); }
[data-testid="stTab"][aria-selected="true"] p { color:var(--ink); }
[data-baseweb="tab-highlight"] { background:var(--accent) !important; height:2px; }
[data-baseweb="tab-border"] { display:none; }
[data-testid="stTextInput"] input, [data-baseweb="select"] > div { border-radius:8px !important; background:var(--card) !important; }
[data-testid="stTextInput"] input { padding:12px 16px; font-size:15px; }
[data-testid="stTextInput"] input:focus { border-color:var(--accent) !important; }
.stButton button, .stDownloadButton button { border-radius:8px; border:1px solid var(--line); background:var(--card);
  color:var(--ink); font-weight:400; transition:background-color 150ms var(--ease), border-color 150ms var(--ease); }
.stButton button:hover, .stDownloadButton button:hover { background:var(--raised); border-color:rgba(23,23,23,.16); color:var(--ink); }
.stButton button:active { transform:scale(.98); }
.stButton button:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
[data-testid="stDataFrame"] { border-radius:12px; overflow:hidden; border:1px solid var(--line); }
@media (max-width:900px) { .counts { grid-template-columns:repeat(3,1fr); } .counts > div:nth-child(4) { border-left:0; }
  .counts > div:nth-child(n+4) { border-top:1px solid var(--line); }
  .facts, .grid3 { grid-template-columns:1fr; } .facts > div { border-left:0; } .meta { text-align:left; } }
</style>
""".replace("\n\n", "\n"))  # 빈 줄이 있으면 마크다운이 HTML 블록을 끊는다

if not (OUT / "timing.csv").exists():
    st.error("판정 결과가 없습니다. 터미널에서 `python run_all.py` 를 먼저 실행하세요.")
    st.stop()

data = pd.read_csv(OUT / "timing.csv", keep_default_na=False)
catalog = pd.read_csv(DATA / "memes.csv", keep_default_na=False)

html(f"""
<div class="masthead">
  <div><div class="brand">밈타<span>밈 트렌드 레이더</span></div><h1>이 밈, 지금 써도 돼?</h1>
  <p>중소 브랜드 마케터와 공공기관 홍보 담당자를 위한 밈 타이밍·위험 점검 도구</p></div>
  <div class="meta">검색량 기준일 <b>{data.date.max()}</b><br>댓글 수집본 <b>{snapshot_date().date()}</b><br>
  판정 대상 <b>{len(data)}개</b></div>
</div>""")

counts = data.badge.value_counts()
html('<div class="counts">' + "".join(
    f'<div><div class="n{" zero" if not counts.get(name, 0) else ""}">{counts.get(name, 0)}</div>'
    f'<div class="t">{lamps(tone)}{name}</div><div class="s">{note}</div></div>'
    for name, (tone, note) in BADGES.items()) + "</div>")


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


def evidence_list(items):
    html('<div class="panel evid">' + "".join(
        f"<div><b>[{number}]</b><span>{escape(tidy(item))}</span></div>" for number, item in enumerate(items, 1)) + "</div>")


ask, board, industry_tab, about = st.tabs(["밈 물어보기", "전체 판정", "업종별 추천", "판정 방법"])

with ask:
    left, right = st.columns([3, 2])
    question = left.text_input("밈 이름과 용도", key="question", placeholder=f"예: {examples()[1]}")
    right.selectbox("목록에서 선택", data.name, index=None, placeholder="밈 선택",
                    key="picked", on_change=ask_picked)
    for number, (column, text) in enumerate(zip(st.columns(3), examples())):
        column.button(text, key=f"example_{number}", on_click=ask_example, args=(text,), width="stretch")
    meme_id = resolve(question, catalog) if question else None

    if not question:
        html('<p class="hint">질문을 입력하거나 예시를 누르거나 목록에서 밈을 고르세요</p>')
    elif meme_id not in set(data.id):
        html(f"""<div class="panel verdict">{badge("판정 보류")}
        <div class="name">판정 대상에 없는 밈</div>
        <div class="why">오늘의 판정 대상에 없어 추측해서 답하지 않습니다. 철자를 확인하거나 목록에서 고르세요.</div></div>""")
        held = answer(question, catalog, data, legacy=True)
        if len(held["evidence"]) > 1:
            html('<div class="section">이전에 모은 자료<span>판정 근거 아님</span></div>')
            evidence_list(held["evidence"][1:])
    else:
        row = data.loc[data.id.eq(meme_id)].iloc[0]
        result = answer(question, catalog, data, context_search(meme_id), legacy=True)

        mentions = int(float(row.current_reaction_n or 0))
        rate = pd.to_numeric(row.current_reaction_rate, errors="coerce")
        if mentions and pd.notna(rate):
            reaction = (f"역풍 {rate:.1%}", f"직접 언급 댓글 {mentions:,}건 중 {round(rate * mentions):,}건을 분류기가 역풍으로 예측. "
                        "밈 피로와 브랜드 사용 비판이 섞인 참고값이며 배지에 직접 반영하지 않습니다.")
        else:
            reaction = ("표본 없음", "밈을 직접 언급한 댓글 표본이 없습니다.")
        facts = [("① 타이밍", row.stage, row.reason), ("② 댓글 반응", *reaction),
                 ("③ 맥락·권리", f"위험 {row.risk}", f"맥락 {row.context_risk} · 권리 {row.ip_risk} · {tidy(row.risk_reason)}")]
        if result["copy"]:
            copyline = f'<div class="copyline"><span class="k">카피 제안</span>{escape(result["copy"])}</div>'
        else:
            copyline = '<div class="copyline none"><span class="k">카피 제안</span>위험 신호 또는 타이밍 때문에 제안하지 않음</div>'
        html(f"""<div class="panel verdict">{badge(row.badge)}<span class="tag">{escape(row.stage)}</span>
        <div class="name">{escape(row['name'])}</div>
        <div class="why">{escape(deciding_reason(row.stage, row.risk, row.badge))}</div>
        <div class="facts">""" + "".join(
            f'<div><div class="k">{k}</div><div class="v">{escape(str(v))}</div><div class="d">{escape(str(d))}</div></div>'
            for k, v, d in facts) + f"</div>{copyline}</div>")

        history_file = OUT / "live_timeline.csv"
        if history_file.exists():
            history = pd.read_csv(history_file, parse_dates=["date"])
            series = history.loc[history.id.eq(meme_id) & history.audience.eq("all"), ["date", "S"]]
            html('<div class="section">검색 추세<span>앵커 대비 수준 · 7일 평균</span></div>')
            base = alt.Chart(series).encode(x=alt.X("date:T", title=None, axis=alt.Axis(format="%m/%d", grid=False)),
                                            y=alt.Y("S:Q", title=None, axis=alt.Axis(tickCount=4)))
            area = base.mark_area(color=ACCENT, opacity=0.08)
            last = alt.Chart(series.tail(1)).mark_point(color=ACCENT, filled=True, size=48).encode(x="date:T", y="S:Q")
            # 확대·이동을 끈 차트: 휠로 페이지를 내릴 때 축이 함께 바뀌지 않게 한다
            chart = (area + base.mark_line(color=ACCENT, strokeWidth=2) + last).properties(height=280).configure_view(
                strokeWidth=0).configure(background="transparent").configure_axis(
                labelColor="#737373", labelFontSize=12, domainColor="#e5e5e5", tickColor="#e5e5e5", gridColor="#f0f0f0")
            st.altair_chart(chart, width="stretch")

        html('<div class="section">근거 원문</div>')
        evidence_list(result["evidence"])

with board:
    keyword = st.text_input("밈 이름 검색", key="keyword")
    left, right = st.columns(2)
    stages = left.multiselect("단계", STAGE_ORDER, default=[], placeholder="전체")
    badges = right.multiselect("배지", list(BADGES), default=[], placeholder="전체")
    table = data.sort_values("badge", key=lambda column: column.map(BADGE_RANK), kind="stable")
    if keyword:
        table = table.loc[table["name"].str.contains(keyword, case=False, regex=False)]
    if stages:
        table = table.loc[table.stage.isin(stages)]
    if badges:
        table = table.loc[table.badge.isin(badges)]
    table = table[["name", "badge", "stage", "risk", "target_stage", "current_reaction_n", "risk_reason"]].assign(
        risk_reason=lambda t: t.risk_reason.map(tidy))
    table.columns = ["밈", "배지", "단계", "위험", "여성 25~34세 단계", "직접 언급 댓글", "위험 사유"]
    html(f'<p class="hint">{len(table)}개 · 쓸 수 있는 배지부터 정렬</p>')
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("CSV 내려받기", table.to_csv(index=False).encode("utf-8-sig"), "meme_verdicts.csv", "text/csv")

with industry_tab:
    ranked = pd.read_csv(OUT / "top5.csv")
    tagged = data.assign(industry=data.industries.str.split("|")).explode("industry")
    tagged = tagged.loc[tagged.industry.ne("")]
    industries = sorted(set(tagged.industry) | set(ranked.industry))
    if ranked.empty:
        html('<div class="panel card" style="margin-bottom:24px"><div class="k">이번 기준일 추천 없음</div>'
             '<div class="d">추천 조건(위험 초록 + 태동·상승·정점·재소비)을 충족한 밈이 없습니다. '
             '아래는 추천이 아니라 업종에 연결된 밈의 현재 판정입니다.</div></div>')
    industry = st.selectbox("업종", industries)
    shown = ranked.loc[ranked.industry.eq(industry), ["name", "score", "badge", "stage"]]
    if not shown.empty:
        html('<div class="section">추천</div>')
        shown.columns = ["밈", "점수", "배지", "단계"]
        st.dataframe(shown, hide_index=True, width="stretch")
        html('<p class="hint">점수 = 단계 40 + 업종 적합도 35 + 모멘텀 25</p>')
    related = tagged.loc[tagged.industry.eq(industry)].sort_values(
        "badge", key=lambda column: column.map(BADGE_RANK), kind="stable")
    html(f'<div class="section">{escape(industry)} 업종에 연결된 밈<span>현재 판정</span></div>')
    html('<div class="grid3">' + "".join(
        f'<div class="panel card"><div class="row">{badge(r.badge)}<span class="tag">위험 {escape(r.risk)}</span></div>'
        f'<div class="v">{escape(r["name"])}</div><div class="d">단계 {escape(r.stage)}</div></div>'
        for _, r in related.iterrows()) + "</div>")

with about:
    html("""
<div class="panel card" style="margin:8px 0 12px"><div class="k">원칙</div>
<div class="v">판정은 규칙이 합니다</div>
<div class="d">이 웹앱은 LLM 을 호출하지 않습니다. LLM 설명 실험은 07·08 노트북에 있습니다.</div></div>
<div class="grid3">
<div class="panel card"><div class="k">01 · 타이밍</div><div class="v">검색 추세 단계</div>
<div class="d">네이버 일간 검색량을 기준어(앵커) 대비 수준으로 바꿔 태동·상승·정점·하락·재소비를 판정합니다.</div></div>
<div class="panel card"><div class="k">02 · 위험</div><div class="v">맥락·권리 색</div>
<div class="d">맥락 카드, 민감 표현 규칙, 권리(IP) 정보로 초록·노랑·빨강·회색을 매깁니다.</div></div>
<div class="panel card"><div class="k">03 · 반응</div><div class="v">댓글 역풍 신호</div>
<div class="d">밈을 직접 언급한 유튜브 댓글을 분류기로 나눈 참고 지표입니다. 배지에는 직접 반영하지 않습니다.</div></div>
</div>
<div class="panel card" style="margin-top:12px"><div class="k">한계</div>
<div class="d">틱톡·인스타그램 관측이 없고, 추천 성능이 검증된 서비스는 아닙니다. 최종 결정 전에 근거 원문을 직접 확인하세요.</div></div>
""")
