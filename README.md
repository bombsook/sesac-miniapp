# 글로벌 기업 데이터 조회

Yahoo Finance에서 글로벌 상장 종목을 찾고, 선택한 기업의 시세·평가 지표와 사업 설명을 바탕으로 한 경쟁사 후보를 확인하는 로컬 시제품입니다.

## 주요 기능

- 검색 결과에서 거래소별 상장 종목을 선택합니다.
- 기업 정보와 최근 5년 월별 조정 종가를 표시합니다.
- Yahoo Finance가 제공하는 현재 및 연도별 PER·P/S·P/B를 표시합니다.
- 제공되는 SEC 제출 문서 링크를 표시합니다.
- 기업 설명으로 직접·인접 경쟁사를 추천하고, 사용자가 목록을 추가·제외합니다.
- 종목 검색은 24시간, 기업 자료는 30분 캐시합니다.

## 데이터 출처와 한계

`yfinance`를 통해 Yahoo Finance 자료를 조회합니다. `yfinance`는 Yahoo 공식 지원 도구가 아니며, 이 앱은 로컬 확인용 시제품입니다. 데이터의 제공 범위와 최신성은 종목마다 다를 수 있고, 평가 배수는 앱이 계산하지 않고 Yahoo Finance 제공값을 표시합니다. SEC 공시 목록은 미국 제출 기업 중심이며, 다른 국가의 현지 공시를 보장하지 않습니다. [yfinance 안내](https://github.com/ranaroussi/yfinance)

## 실행

```powershell
uv run streamlit run app.py
```

## 구조

- `app.py`: 종목 검색과 기업 자료 화면
- `yahoo_data.py`: Yahoo Finance 검색, 시세·기업 정보·평가 배수·SEC 공시 조회
- `competitor_recommender.py`: ChatUpstage 구조화 출력으로 사업 유사성에 따른 경쟁사를 분류
- `requirements.md`: 기능 및 데이터 범위

기존 DEMO01 가상 기업 데이터 조회 흐름과 `sample_data.py`는 제거했습니다. 과거 제출용 테스트 스크립트와 테스트 로그, 발표 자료는 이전 구현 기록으로 남겨 두었습니다.

## STEP 2 기법 적용

- 적용한 기법: MECE와 로직트리로 직접 경쟁사·인접 경쟁사·비관련·근거 부족을 구분하고, LangChain 구조화 출력으로 응답 스키마를 고정했습니다.
- 적용한 곳(파일과 함수): `competitor_recommender.py`의 `recommend_competitors`, `app.py`의 `render_competitor_recommendations`, `yahoo_data.py`의 `verify_competitor_candidate`
- 달라진 점: Yahoo Finance에서 선택한 기업의 사업 설명을 수정해 입력하고, 제품·서비스, 고객·수요, 수익 방식·가치사슬 기준으로 경쟁사 후보와 이유를 확인합니다. Yahoo Finance 티커 확인은 상태 표시로만 사용하며, 미확인 후보도 사업 유사성을 기준으로 목록에서 제외하지 않습니다.

## 프롬프트와 수정 이력

Codex 가 파일을 바꿀 때마다 아래 표에 한 줄씩 더합니다(AGENTS.md 의 README 자동 기록 규칙).

| 날짜 | 받은 요청 | 바꾼 파일 | 바꾼 내용 |
|---|---|---|---|
| 2026-12-07 | 1단계 요구사항 정리 진행 | `requirements.md` | 멀티플 그래프의 연도·평균 계산 기준과 공시 요약 테스트 입력의 판정 기준을 구체화 |
| 2026-12-07 | 핵심 기능 1 구현 | `app.py` | DEMO01과 비교기업 9곳 조회 화면만 먼저 표시하도록 정리하고 입력 안내를 유지 |
| 2026-12-07 | 요구사항 체크리스트와 기능 3·4 테스트 입력 추가 | `requirements.md` | 기능 1~4의 확인 항목과 기능별 보통·빈·주제 외 테스트 입력 총 8개를 정리 |
| 2026-12-07 | AI 코드 리뷰의 공시 빈 입력 지적 반영 | `app.py`, `tests/test_peer_tracker.py` | 공시 본문이 비면 API 키 확인과 Solar 호출 전에 선택 안내를 표시하도록 보완 |
| 2026-12-07 | 핵심 기능 2 구현 | `app.py`, `tests/test_peer_tracker.py` | 기능 1 조회 결과 아래에 PER·PBR·PSR 그래프와 비교기업 평균선을 표시 |
| 2026-12-07 | SYSTEM_PROMPT 답변 순서 실험 | `app.py` | 같은 가상 공시를 대상으로 요약 항목의 정리 순서만 추가하고 답을 비교 |
| 2026-12-07 | TEMPERATURE 답변 비교 | `app.py` | 같은 공시와 프롬프트를 유지하고 TEMPERATURE를 0.3에서 0.0으로 낮춰 결과 비교 |
| 2026-12-07 | MAX_TOKENS 답변 비교 | `app.py` | 같은 공시와 프롬프트를 유지하고 MAX_TOKENS를 2000에서 500으로 낮춰 결과 비교 |
| 2026-12-07 | 핵심 기능 3·4 구현 | `app.py` | 선택한 가상 공시의 제목·날짜·예시 링크·본문을 표시하고, 원문이 아닌 입력은 차단한 뒤 Solar 다섯 줄 요약을 제공 |
| 2026-12-07 | 테스트 입력과 자가 채점 진행 | `test_app.py`, `test_log.md`, `README.md` | 테스트 스크립트를 8개 입력에 맞추고 실행 결과를 기록했으며, 앱 체크리스트 10개 중 9개가 예라고 정리 |
| 2026-12-07 | README 제출 내용 작성 | `README.md` | 앱 소개, 주요 기능, 시스템 흐름, 핵심 AI 코드, 코드 리뷰 반영 내용과 제출 확인 항목을 실제 구현에 맞게 채움 |
| 2026-12-08 | 피어 트래커 발표 슬라이드 초안 제작 | `presentation/index.html`, `presentation/assets/peer-tracker-overview.png` | 5장 인터랙티브 HTML 발표와 서비스 흐름 설명용 일러스트를 추가 |
| 2026-12-08 | 발표 PDF의 디자인과 장 구성 반영 | `presentation/index.html`, `presentation/assets/peer-tracker-overview.png` | 흰 바탕과 청록색 중심의 간결한 스타일로 바꾸고 해결 장을 핵심 기능 두 흐름으로 정리 |
| 2026-12-08 | 2장 그래프와 수치 추가 | `presentation/index.html` | 실제 시연 데이터로 PER·PBR·PSR 전환 그래프와 2025년 평균값, 가상 공시의 예산·일정·재원을 표시 |
| 2026-12-08 | 발표 이미지 용량 최적화 | `presentation/index.html`, `presentation/assets/peer-tracker-overview.webp` | 슬라이드에서 WebP 이미지를 사용하도록 바꾸어 Vercel 배포 파일 크기를 줄임 |
| 2026-12-13 | 삼성전자 실제 데이터 연결 시제품 | `app.py`, `live_data.py`, `requirements.md` | OpenDART 공시·재무제표와 KRX 연계 시세를 조회하고 출처·계산 기준을 표시하는 로컬 시제품 추가 |
| 2026-12-13 | 글로벌 종목 조회로 전환 | `app.py`, `yahoo_data.py`, `pyproject.toml`, `uv.lock`, `requirements.md` | Yahoo Finance 검색, 시세·평가 배수, 제공 가능한 SEC 공시를 조회하는 로컬 시제품 추가 |
| 2026-12-13 | 가상 데이터 조회 흐름 정리 | `app.py`, `sample_data.py`, `requirements.md` | 앱을 Yahoo Finance 조회 중심으로 바꾸고 DEMO01 가상 데이터 의존성과 요구사항을 정리 |
| 2026-12-13 | 사업 설명 기반 경쟁사 추천 기능 추가 | `app.py`, `competitor_recommender.py`, `yahoo_data.py`, `pyproject.toml`, `uv.lock`, `requirements.md`, `README.md` | ChatUpstage 구조화 출력과 MECE 로직트리 분류, Yahoo Finance 티커 확인, 사용자 편집 목록을 추가하고 STEP 2 기법 적용을 기록 |
| 2026-12-13 | Streamlit 실행기 경로 수정 | `.venv/Scripts/streamlit.exe` | 이전 드라이브 경로를 참조하던 실행기를 현재 프로젝트의 가상환경 경로로 다시 생성 |
