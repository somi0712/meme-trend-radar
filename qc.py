"""품질 점검: 밈별 실제 확보량, 관련성, 필드 결측, 중복, 채널 쏠림, 콘텐츠유형 분포.
사용법: python3 qc.py [cand_id,...]   (생략하면 videos.csv에 있는 전체)
"""
import csv, sys, collections
import memeta_yt as yt


def load(p):
    return list(csv.DictReader(open(yt.V3 / p, encoding="utf-8-sig"))) if (yt.V3 / p).exists() else []


def main():
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    V = [r for r in load("videos.csv") if not only or r["cand_id"] in only]
    C = [r for r in load("comments.csv") if not only or r["cand_id"] in only]
    memes = {r["cand_id"]: r for r in load("memes.csv")}
    bymeme = collections.defaultdict(list)
    for v in V: bymeme[v["cand_id"]].append(v)
    cbymeme = collections.defaultdict(list)
    for c in C: cbymeme[c["cand_id"]].append(c)
    print(f'{"cand":5} {"밈명":22} 영상 30일 제목일치 최대채널비중 댓글  댓글0영상  유형(일반/해설/기관/상업)')
    for cid, vs in bymeme.items():
        n = len(vs); d30 = sum(v["최근30일"] == "Y" for v in vs); tt = sum(v["관련성(제목/설명)"] == "제목" for v in vs)
        ch = collections.Counter(v["channel_id"] for v in vs).most_common(1)[0][1]
        t = collections.Counter(v["콘텐츠유형(휴리스틱)"] for v in vs)
        zero = sum(int(v["댓글수집수"]) == 0 for v in vs)
        print(f'{cid:5} {memes[cid]["밈명"][:20]:22} {n:3} {d30:4} {tt:4} {ch:8} {len(cbymeme[cid]):6} {zero:6}   '
              f'{t["일반 이용자(추정)"]}/{t["해설"]}/{t["기관·미디어"]}/{t["브랜드·상업"]}')
    print("\n[필드 결측] 영상:", {k: sum(1 for v in V if not v[k]) for k in ("title", "published", "channel_id") if any(not v[k] for v in V)} or "없음",
          "| 댓글:", {k: sum(1 for c in C if not c[k]) for k in ("text", "comment_id", "published") if any(not c[k] for c in C)} or "없음")
    dup_c = len(C) - len({(c["cand_id"], c["comment_id"]) for c in C})
    texts = collections.Counter((c["cand_id"], c["text"].strip()) for c in C)
    dup_t = sum(v - 1 for v in texts.values() if v > 1)
    cross = collections.defaultdict(set)
    for v in V: cross[v["video_id"]].add(v["cand_id"])
    shared = {k: s for k, s in cross.items() if len(s) > 1}
    print(f"[중복] comment_id 중복 {dup_c}건 | 같은 밈 안 동일 본문 {dup_t}건 | 여러 밈에 걸친 영상 {len(shared)}개")
    short = sum(len(c["text"].strip()) <= 2 for c in C)
    print(f"[댓글 품질] 2자 이하 {short}건({short / max(len(C), 1):.1%}), 총 {len(C)}건")
    for k, s in list(shared.items())[:5]: print("   공유 영상", k, sorted(s))


main()
