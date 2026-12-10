# 모델별 역할과 관련 논문

## 프로젝트에서 사용한 모델과 알고리즘

| 구성 | 역할 |
| --- | --- |
| multilingual-e5-base | 댓글을 벡터로 변환한다. 반응 분류와 댓글 주제 분석에 사용했다. |
| Linear SVM | 댓글 벡터를 바탕으로 역풍·중립·호감을 분류한다. |
| BERTopic | 댓글 주제를 탐색한다. UMAP으로 차원을 줄이고, HDBSCAN으로 밀집된 문서를 묶고, c-TF-IDF로 각 묶음의 대표 표현을 뽑는다. 발표에서 다룬 최종 결과는 56개 토픽이다. |
| BM25 · ko-SRoBERTa · RRF | 단어가 겹치는 카드와 의미가 가까운 카드를 각각 검색한 뒤 순위를 결합한다. |
| EXAONE 3.5 · ReAct | 질문에서 밈과 용도를 파악하고 도구를 호출하는 실험에 사용했다. EXAONE은 설명 실험의 근거 선택에도 사용했다. |
| 판정 규칙 | 검색 단계와 위험 색 등을 평가해 배지를 정한다. |

## 발표 6쪽 관련 논문

1. **Leskovec·Backstrom·Kleinberg, Meme-tracking and the Dynamics of the News Cycle (2009)** — 뉴스와 블로그에서 반복 인용된 문구를 묶고 시계열로 추적했다. 분석 자료에서 뉴스가 블로그보다 약 2.5시간 먼저 정점에 이르는 경향을 보고했다. MEMETA에서는 관심이 시기에 따라 움직이고 관측 매체에 따라 시차가 있다는 배경으로 참고했다. [원문](https://www.cs.cornell.edu/home/kleinber/kdd09-quotes.pdf)
2. **Weng·Flammini·Vespignani·Menczer, Competition among Memes in a World with Limited Attention (2012)** — 트위터 해시태그 자료와 확산 모의실험을 비교했다. 이용자의 제한된 주의와 사회 연결망 구조로 일부 밈이 널리 퍼지고 대부분이 빠르게 사라지는 현상을 설명했다. MEMETA의 밈 수명과 타이밍 문제를 뒷받침하는 배경이다. [원문](https://pmc.ncbi.nlm.nih.gov/articles/PMC3315179/)
3. **Grootendorst, BERTopic (2022)** — 문서를 임베딩으로 변환해 유사 문서를 군집화하고, c-TF-IDF로 군집의 대표 표현을 찾는 방법을 제안했다. MEMETA는 댓글 주제 지도와 분포를 탐색하는 데 적용했다. [원문](https://arxiv.org/abs/2203.05794)
4. **Lewis 외, Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks (2020)** — 위키백과 인덱스에서 질문과 관련된 문서를 검색해 생성 모델에 입력하는 방법을 제안했다. MEMETA는 맥락 카드에서 근거를 검색해 설명에 연결하는 방식에 이 아이디어를 적용했다. [원문](https://arxiv.org/abs/2005.11401)
5. **Yao 외, ReAct: Synergizing Reasoning and Acting in Language Models (2023)** — LLM이 추론과 외부 행동을 번갈아 실행하며 추가 정보를 수집하는 방식을 제안했다. MEMETA는 EXAONE이 타이밍·반응·맥락 도구를 호출하는 비교 실험에 적용했다. [원문](https://arxiv.org/abs/2210.03629)

생애 단계의 수치 임계값은 MEMETA에서 정하고 비교한 실험 설정이다. [생애 단계와 검증](lifecycle.md)
