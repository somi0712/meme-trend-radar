def evidence(rows):
    return rows.loc[rows.kind.isin(["오염", "업종"]) & rows.tag.fillna("").ne("")]
