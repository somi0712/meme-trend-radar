"""2단계: 제목 판독 결과(DECISIONS)를 반영해 memes.csv(선정)와 후보 상태를 갱신한다.

판독 기준: 최근 30일 안에 서로 다른 채널 3곳 이상이 제목에서 그 밈을 실제로 쓴 영상이 있으면 '선정'.
소개·뜻풀이만 있거나, 일반어휘·다른 의미(예: 화가 샤갈)가 섞여 있으면 보류/탈락.
유행상태는 시계열 근거가 없어 전부 '현재 사용 확인 / 추세 판단 보류'로 둔다.
"""
import csv, json
import memeta_yt as yt

# 선정: cand_id -> (선정구분, 증거 필터어(제목에 포함해야 함, 없으면 전체), 정규 밈명, 비고)
SEL = {
 "C001": ("확정", None, "간바레 챌린지", ""),
 "C002": ("조건부", "L", "L 가져가(권루트)", "증거 채널이 권루트·로블록스 쪽에 몰림"),
 "C003": ("확정", None, "거북이 챌린지(이불 거북이)", ""),
 "C004": ("확정", None, "나이별 반응", ""),
 "C005": ("확정", None, "친한 친구 이름 대기", ""),
 "C007": ("조건부", "한 단어|한단어", "한 단어 챌린지(AI 한 단어 포함)", "C054를 병합. 사용 채널 수 적음, 변형이 둘로 갈림"),
 "C008": ("확정", None, "나 왜 이 순간이 영원할 것 같지", "'영원할 건가 보다' 응답 대사를 같은 밈으로 합침"),
 "C010": ("확정", "줴줴이야", "줴줴이야(한남 말투 포함)", "나무위키 표기는 '한남 말투'. 일부 표현은 혐오성 논란 소지가 있어 내용 점검 필요"),
 "C011": ("확정", None, "TS 말포이", "AI 애니메이션·팬픽 중심"),
 "C013": ("확정", "우사기", "우사기 랩(치이카와)", "치이카와 자체는 IP라서 우사기 랩 단위로 판단"),
 "C014": ("확정", None, "밤티", "'밤티의 반대말=장원영' 변형 합침. 드라마 캐릭터명 용례가 섞임"),
 "C015": ("확정", None, "야르", ""),
 "C017": ("확정", None, "난리자베스", "광고·쇼핑 라이브 용례가 많음"),
 "C022": ("확정", None, "영크크/늙크크", "코르티스 곡 '영크크' 영향. 같은 밈의 짝으로 한 건으로 셈"),
 "C023": ("확정", "야호", "거제 야호", "리센느 관련. 파라파라 챌린지(C024)와 출처 겹침, 표현은 별개"),
 "C024": ("확정", None, "파라파라 챌린지", "3월 재유행 이력. 현재 사용은 확인, 재유행 판정은 보류"),
 "C025": ("확정", "67", "67 밈", "영어권 영상이 검색에 섞임. 한국어 제목 5개 채널로 판단"),
 "C029": ("확정", None, "오살힘", ""),
 "C033": ("확정", None, "체포하겠어 챌린지", ""),
 "C034": ("조건부", None, "연애의 조건 챌린지", "30일 4개 채널, 모음·리액션 영상 비중 큼"),
 "C036": ("확정", None, "박수 치는 고양이", ""),
 "C038": ("확정", None, "라우럴", ""),
 "C039": ("조건부", None, "전여친 감자칼", "상품 홍보·쇼핑 영상 비중 큼"),
 "C040": ("확정", None, "이거 제 이모지야", "젠모지(C009)와 관련. 별개 밈으로 취급"),
 "C041": ("확정", None, "존박 맥도날드 랩", ""),
 "C043": ("확정", None, "NEON 챌린지", "'이혼앤비혼' 오청취 변형 포함"),
 "C046": ("확정", None, "가난하게 컸어?", "드라마 대사. 일반 문장이라 연기 챌린지 용례 위주로 판독"),
 "C050": ("확정", None, "숨긴다고 숨겨지는 것도 아니고", "문구 템플릿"),
 "C052": ("조건부", None, "마카롱 말먹", "30일 3개 채널, 먹방 유행에 가까움"),
}
RESERVE90 = {  # 30일 근거는 약하고 90일 근거만 있는 예비 후보
 "C012": "퇴사할게여: 30일 2채널, 90일 36채널", "C030": "회크닉: 30일 3건, 90일 48채널(지난 유행 가능성)",
 "C035": "배드 챌린지: 30일 1채널, 90일 6채널", "C047": "AI 럼펠스틸츠킨 춤: 30일 0, 90일 4채널",
 "C053": "삐에로 남친(~삐): 30일 0, 90일 13채널",
}
REJECT = {
 "C019": "탈락: '외모정병' 등 일반 어휘 용법이라 밈 단위로 구분 불가",
 "C016": "탈락: 검색 결과 대부분이 화가 샤갈 전시 영상(노이즈). 밈 용례 근거 부족",
 "C028": "탈락: 밈 용례 근거 없음(1개 채널, 제품 재출시 이슈)", "C026": "탈락: 최근 30일 1채널(오래된 유행)",
 "C032": "탈락: 한국어권 사용 근거 없음(30일 1채널)", "C031": "탈락: 30일 0건",
 "C054": "병합: C007(한 단어 챌린지)",
}
HOLD = {
 "C006": "보류: 검색어를 바꿔도 30일 1채널", "C009": "보류: 30일 2채널(이거 제 이모지야 C040과 관련)",
 "C018": "보류: 3개 채널이지만 뜻풀이·소개 위주, 용례 부족", "C021": "보류: 4개 채널이지만 퀴즈·뜻풀이 위주",
 "C020": "보류: 음식 유행 성격이 강해 밈 여부 판단 필요", "C027": "보류: 영어 트렌드, 한국어 사용 근거 적음",
 "C037": "보류: 검색 결과 0건(검색어 재설계 필요)", "C042": "보류: 30일 1채널", "C044": "보류: 검색 결과 0건",
 "C045": "보류: 30일 1채널", "C048": "보류: 검색 결과 0건(검색어 재설계 필요)", "C049": "보류: 30일 1채널",
 "C051": "보류: 30일 1채널",
}

def main():
    cands = list(csv.DictReader(open(yt.V3 / "meme_candidates.csv", encoding="utf-8-sig")))
    summ = {r["cand_id"]: r for r in csv.DictReader(open(yt.V3 / "verify_summary.csv", encoding="utf-8-sig"))}
    out = []
    for c in cands:
        cid = c["cand_id"]
        if cid in SEL:
            kind, flt, name, note = SEL[cid]
            raw = json.load(open(yt.V3 / "verify_raw" / f"{cid}.json", encoding="utf-8"))
            if cid == "C007":  # 병합된 C054 영상도 증거에 포함
                raw += json.load(open(yt.V3 / "verify_raw" / "C054.json", encoding="utf-8"))
            ok = [v for v in raw if v["term_in_title"] and v["age_days"] <= 30
                  and (not flt or any(f in v["title"] for f in flt.split("|")))]
            seen, ev = set(), []
            for v in sorted(ok, key=lambda v: -v["views"]):
                if v["channel_id"] in seen: continue
                seen.add(v["channel_id"]); ev.append(v)
            all90 = [v for v in raw if v["term_in_title"]]
            s = summ[cid]
            out.append({"cand_id": cid, "밈명": name, "선정구분": kind,
                        "최근30일_사용확인": "Y", "최근90일_사용확인": "Y",
                        "30일_영상수(제목일치)": len(ok), "30일_채널수": len(seen), "90일_채널수": s["90일_제목_채널"],
                        "증거_영상URL(상위 5개 채널)": " ".join("https://www.youtube.com/watch?v=" + v["video_id"] for v in ev[:5]),
                        "증거_제목": " || ".join(v["title"][:40] for v in ev[:5]),
                        "90일내_최초업로드": min((v["published"][:10] for v in all90), default=""),
                        "90일내_최근업로드": max((v["published"][:10] for v in all90), default=""),
                        "유행상태": "현재 사용 확인 / 추세 판단 보류", "비고": note})
            c["검증상태"] = "선정(30일 확인)" if kind == "확정" else "선정(조건부, 30일 확인)"
        elif cid in RESERVE90:
            c["검증상태"] = "예비(90일 확인)"; c["비고"] = RESERVE90[cid]
        elif cid in REJECT:
            c["검증상태"] = REJECT[cid].split(":")[0]; c["비고"] = REJECT[cid].split(":", 1)[1].strip()
        elif cid in HOLD:
            c["검증상태"] = "보류"; c["비고"] = HOLD[cid].split(":", 1)[1].strip()
        else:
            c["검증상태"] = "미판정"
    with open(yt.V3 / "meme_candidates.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(cands[0])); w.writeheader(); w.writerows(cands)
    with open(yt.V3 / "memes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    from collections import Counter
    print(Counter(c["검증상태"] for c in cands))
    print("선정", len(out), "/ 증거 채널 3 미만:", [o["cand_id"] for o in out if o["30일_채널수"] < 3])

main()
