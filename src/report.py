import html

import pandas as pd


def packet(scored, path):
    eligible = scored.loc[scored.S.notna() & scored.predicted.ne("보류")].sort_values(["id", "date"])
    # Spread manual cases across stages and memes. Reviewers see only the dated input series.
    by_stage = []
    for _, stage in eligible.groupby("predicted", sort=True):
        stage = stage.sample(frac=1, random_state=42).copy()
        stage["meme_round"] = stage.groupby("id").cumcount()
        by_stage.append(stage.sort_values("meme_round", kind="stable").reset_index(drop=True))
    rows = []
    for offset in range(max((len(part) for part in by_stage), default=0)):
        rows.extend(part.iloc[offset] for part in by_stage if offset < len(part))
        if len(rows) >= 30:
            break
    items = []
    for row in rows[:30]:
        items.append({"item_id": f"{row.id}-{row.date.date()}", "id": row.id, "date": str(row.date.date())})
    table = pd.DataFrame(items, columns=["item_id", "id", "date"])
    sheet = path / "manual_check_sheet.csv"
    if sheet.exists():
        previous = pd.read_csv(sheet, dtype=str).fillna("")
        table = table.merge(previous[["item_id", "rater_1", "rater_2", "rater_3"]],
                            on="item_id", how="left", validate="one_to_one").fillna("")
    else:
        table = table.assign(rater_1="", rater_2="", rater_3="")
    table.to_csv(sheet, index=False, encoding="utf-8-sig")
    sections = []
    for item in items:
        day = pd.Timestamp(item["date"])
        view = scored.loc[scored.id.eq(item["id"]) & scored.date.between(day - pd.Timedelta(days=56), day),
                          ["date", "S"]].copy()
        view["date"] = view.date.dt.strftime("%Y-%m-%d")
        sections.append(f"<h2>{html.escape(item['item_id'])}</h2>{view.round(4).to_html(index=False)}")
    (path / "manual_check_packet.html").write_text(
        '<meta charset="utf-8"><h1>수동 검증</h1><p>태동·상승·정점·하락·재소비·보류 중 선택</p>'
        + "".join(sections), encoding="utf-8")


def casecharts(scored, path):
    charts = path / "casecharts"
    charts.mkdir(exist_ok=True)
    for meme_id, group in scored.groupby("id"):
        points = group.reset_index(drop=True)
        maximum = max(points.S.max(), 0.001)
        coords = " ".join(f"{40 + 670 * index / max(len(points) - 1, 1):.1f},"
                          f"{210 - 160 * value / maximum:.1f}"
                          for index, value in points.S.dropna().items())
        body = points[["date", "S", "actual", "predicted"]].assign(
            date=points.date.dt.strftime("%Y-%m-%d")).round(4).to_html(index=False)
        start, end = points.date.iloc[0].date(), points.date.iloc[-1].date()
        figure = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 245" width="740" height="245" '
            f'role="img" aria-label="{html.escape(meme_id)} 앵커 대비 7일 이동 평균 검색 수준">'
            f'<text x="40" y="30">{html.escape(meme_id)} · 7-day mean L · max {maximum:.3g}</text>'
            f'<path d="M40 45 V210 H710" stroke="#555" fill="none"/>'
            f'<text x="40" y="232">{start}</text><text x="710" y="232" text-anchor="end">{end}</text>'
            f'<polyline points="{coords}" stroke="#32689b" stroke-width="2" fill="none"/></svg>'
        )
        (charts / f"{meme_id}.svg").write_text(figure, encoding="utf-8")
        (charts / f"{meme_id}.html").write_text(
            f'<meta charset="utf-8"><h1>{html.escape(meme_id)} · 주간 판정 비교</h1>{figure}{body}',
            encoding="utf-8")


def weekly(verdicts, ranking, path, demo=False):
    heading = "# 주간 밈 리포트 · 합성 데모" if demo else "# 주간 밈 리포트"
    date = verdicts.date.max()
    items = [f"- {row.name} · {row.stage} · {row.badge} · {row.risk}" for row in verdicts.itertuples()]
    top = [f"- {row.industry} · {row.name} · {row.score:.1f}" for row in ranking.itertuples()]
    (path / "weekly_report.md").write_text(
        "\n".join([heading, "", f"데이터 기준일 {date}", "", "## 업종별 TOP5", "",
                   *(top or ["조건을 충족한 후보 없음"]), "", "## 전체 판정", "", *items, ""]),
        encoding="utf-8")
