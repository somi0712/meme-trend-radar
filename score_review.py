"""사람 검수 결과와 AI 레이블의 일치도 계산. 원본 정답셋은 수정하지 않는다.

사용: python score_review.py 검수_A.xlsx [검수_B.xlsx ...]
"""
import sys
from itertools import combinations

import pandas as pd
from sklearn.metrics import cohen_kappa_score

LABELS = ["역풍", "호감", "중립"]
gold = pd.read_csv("data/gold_backlash.csv").set_index("comment_id")
raters = {"AI": gold.label}
for path in sys.argv[1:]:
    sheet = pd.read_excel(path, sheet_name="검수").set_index("comment_id")
    labels = sheet["내 레이블"].dropna().astype(str).str.strip()
    bad = labels[~labels.isin(LABELS)]
    if len(bad):
        sys.exit(f"{path}: 허용되지 않은 값 {sorted(set(bad))}")
    print(f"{path}: {len(labels)}/{len(gold)}건 입력")
    raters[path] = labels
if len(raters) == 1:
    sys.exit(__doc__)

for a, b in combinations(raters, 2):
    both = pd.concat([raters[a], raters[b]], axis=1, join="inner").dropna()
    if both.empty:
        continue
    x, y = both.iloc[:, 0], both.iloc[:, 1]
    print(f"\n{a} vs {b}: {len(both)}건 · 일치율 {x.eq(y).mean():.1%} · Cohen κ {cohen_kappa_score(x, y):.3f}")
    print(pd.crosstab(x, y, rownames=[a], colnames=[b]))

table = pd.DataFrame(raters)
humans = table.drop(columns="AI")
differ = table[humans.apply(lambda r: r.dropna().ne(table.AI[r.name]).any(), axis=1)]
differ.join(gold.clean).to_csv("data/labels/gold_disagreements.csv", encoding="utf-8-sig")
print(f"\nAI 와 다른 댓글 {len(differ)}건 → data/labels/gold_disagreements.csv")
