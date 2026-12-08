STAGE_SCORE = {"상승": 1, "재소비": 0.9, "정점": 0.65, "태동": 0.4}


def top5(verdicts):
    ranked = verdicts.loc[verdicts.risk.eq("초록") & verdicts.stage.isin(STAGE_SCORE)].copy()
    ranked["stage_points"] = ranked.stage.map(STAGE_SCORE).astype(float) * 40
    ranked["momentum_points"] = ranked.G.clip(0, 1) * 25
    ranked = ranked.assign(industry=ranked.industries.str.split("|")).explode("industry")
    ranked = ranked.loc[ranked.industry.ne("")]
    ranked["fit_points"] = 35 * ranked.fit
    ranked["score"] = ranked.stage_points + ranked.fit_points + ranked.momentum_points
    return ranked.sort_values(["industry", "score", "id"], ascending=[True, False, True]).groupby("industry").head(5)
