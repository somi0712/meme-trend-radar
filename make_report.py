"""collection_report.md 생성. 사용법: python3 make_report.py"""
import csv, json, collections
import memeta_yt as yt

def load(p): return list(csv.DictReader(open(yt.V3 / p, encoding="utf-8-sig")))
V, C, M, K = load("videos.csv"), load("comments.csv"), load("memes.csv"), load("meme_candidates.csv")
state = json.load(open(yt.V3 / "collection_state.json", encoding="utf-8"))["memes"]
nv, nc = collections.Counter(v["cand_id"] for v in V), collections.Counter(c["cand_id"] for c in C)
n30 = collections.Counter(v["cand_id"] for v in V if v["최근30일"] == "Y")
chs = collections.defaultdict(set)
for v in V: chs[v["cand_id"]].add(v["channel_id"])
short = [m for m in M if nv[m["cand_id"]] < 20]
types = collections.Counter(v["콘텐츠유형(휴리스틱)"] for v in V)
empty = sum(1 for c in C if not c["text"].strip())
tx = collections.Counter((c["cand_id"], c["text"].strip()) for c in C)
dups = sum(v - 1 for k, v in tx.items() if v > 1 and k[1])
cand = collections.Counter(k["검증상태"] for k in K)
L = []
L += ["# 밈 데이터셋 수집 보고서 (실행일 2026-11-23)", "",
      "저장 경로: `data/20261123/` (UTF-8 BOM CSV). 기존 `data/` 파일은 건드리지 않았다.", "",
      "## 1. 요약", "",
      f"- 후보 {len(K)}개 조사 → 선정 {len(M)}개(확정 {sum(m['선정구분']=='확정' for m in M)}, 조건부 {sum(m['선정구분']!='확정' for m in M)}). **목표 30개에는 {30-len(M)}개 부족.**",
      f"- 후보 상태: " + ", ".join(f"{k} {v}" for k, v in cand.items()),
      f"- 수집 영상 **{len(V)}개**(목표 600~900), 댓글 **{len(C):,}건**(목표 약 3만~4.5만). 목표 대비 영상 {len(V)/600:.0%}~{len(V)/900:.0%}, 댓글 {len(C)/30000:.0%}~{len(C)/45000:.0%}.",
      f"- 영상 20개 미만인 밈 {len(short)}개: " + ", ".join(f"{m['밈명']}({nv[m['cand_id']]})" for m in short),
      f"- 콘텐츠유형(제목·채널명 키워드 휴리스틱, 사람 검수 아님): " + ", ".join(f"{k} {v}" for k, v in types.most_common()),
      f"- 댓글 품질: 본문 빈 행 {empty}건, 같은 밈 안 동일 본문 {dups}건(복붙·스팸 가능, 삭제하지 않고 남겨 둠), 2자 이하 {sum(len(c['text'].strip())<=2 for c in C)}건.", "",
      "## 2. 선정 밈별 확보량", "",
      "| cand | 밈 | 구분 | 영상 | 최근30일 영상 | 채널 수 | 댓글 | 상태 |", "|---|---|---|---|---|---|---|---|"]
for m in M:
    c = m["cand_id"]
    st = "충족" if nv[c] >= 20 else f"영상 부족({nv[c]}/20), 보충 대기"
    L.append(f"| {c} | {m['밈명']} | {m['선정구분']} | {nv[c]} | {n30[c]} | {len(chs[c])} | {nc[c]} | {st} |")
L += ["", "## 3. 누락·실패 내역", "",
      "- **검색 일일 한도 소진**: 후보 검증과 발굴 검색에서 YouTube Search Queries 일일 한도(실측 약 107회)를 오늘 모두 썼다. 영상 20개 미만 밈의 **추가 검색 보충은 하지 못했다.** 댓글·영상 조회 한도는 남아 있어 기존 후보 영상 안에서 수집을 끝냈다.",
      "- **영상 부족 원인**: 검색 1페이지(최대 50개)와 제목·설명 일치, 댓글 1개 이상, 한 채널 최대 3개 규칙을 적용하면 작은 밈은 20개가 안 된다. 합성하거나 무관한 영상으로 채우지 않았다.",
      "- **릴스·틱톡**: 접근 불가로 수집하지 못했다. TikTok 웹은 로그인 화면(HTTP 200이지만 본문 없음), Instagram 해시태그 페이지는 HTTP 400, Instagram MCP는 연결 실패 상태였다. 로그인 우회나 비공식 스크래핑은 하지 않았다.",
      "- **유행 상태**: 시계열(주 단위 영상 수 등)을 확보하지 못해 모든 밈을 `현재 사용 확인 / 추세 판단 보류`로 기록했다. '상승'·'피로'·'재유행'은 부여하지 않았다.",
      "- **관련성 점검은 일부만 사람이 읽음**: 시험 수집 3개 밈은 제목을 읽어 확인했고 나머지는 제목·설명 키워드 일치로만 걸렀다. `야르릉(자전거 알람)`처럼 키워드만 겹친 영상이 섞여 있을 수 있다.",
      "- **댓글 정렬 편향**: 영상당 인기순(relevance) 상위 50개라 대표 반응 쪽으로 치우친다.", "",
      "## 4. 검증 완료 목록과 추가 조사 후보 (분리)", "",
      f"- 검증 완료(30일 확인): {len(M)}개 — 위 표.",
      "- 예비(90일 확인만 있음): " + ", ".join(k['밈명'] for k in K if k['검증상태'].startswith('예비')),
      "- 보류(근거 부족): " + ", ".join(k['밈명'] for k in K if k['검증상태'] == '보류'),
      "- 탈락·병합: " + ", ".join(f"{k['밈명']}" for k in K if k['검증상태'] in ('탈락', '병합')), "",
      "## 5. 재실행·이어하기", "",
      "```bash",
      "cd \"개인 프로젝트/밈 트렌드 레이더\"",
      "export MEMETA_YOUTUBE_API_KEY=...        # 또는 .env 에 한 줄 (이미 설정됨)",
      "python3 collect.py --topup                # 검색 한도 초기화(한국 시간 약 17시) 후: 영상 20개 미만 밈 보충",
      "python3 qc.py && python3 make_report.py   # 품질 점검과 이 보고서 갱신",
      "```", "",
      "- `collect.py`는 받은 영상을 건너뛰고(`collection_state.json`, `videos.csv`) 응답을 `cache/`에 저장하므로 중단 후 같은 명령으로 이어진다. 할당량 소진 때는 `중단:` 메시지와 함께 종료 코드 2로 끝난다.",
      "- 후보 추가·재검증: `verify_candidates.py`(후보 CSV의 `검색어` 열 사용) → `select_memes.py`의 판독표 갱신 → `collect.py`.", ""]
open(yt.V3 / "collection_report.md", "w", encoding="utf-8").write("\n".join(L))
print("\n".join(L[:12]))
