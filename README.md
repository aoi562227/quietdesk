# Quiet Desk — 조용한 정산 데스크

> 구독·고정비 결제를 지켜보다가, **정말 바뀐 것만** 알리고, 사용자가 바로 보낼 수 있는 문장까지 준비하는 개인 에이전트.

2026 LangChain Personal Agent Hackathon (LangChain KR × AIFactory) 출품작입니다.
핵심 판단은 **LangChain Deep Agents**가 수행하고, 외부로 나가는 행동은 **승인 게이트**를 지나야 합니다.

- 실행 기록 콘솔: [`site/index.html`](site/index.html) (자체 완결 HTML, 외부 CDN 없음)
- 판단 기록 원본: [`runs/records.json`](runs/records.json) · [`examples/decisions/`](examples/decisions)
- 제출용 설명서: [`SUBMISSION.md`](SUBMISSION.md) · 영상 스크립트: [`VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md)

## 무엇을 하는가

한 사람(샘플: 정도윤, 1인 가구 직장인)의 **반복 결제 원장**을 들고, 받은편지함에 도착한 안내를 하나씩 판단합니다.

| 도착한 것 | Quiet Desk가 하는 일 |
|---|---|
| 요금 인상 안내 (넷플릭스 17,000 → 20,500원) | 연 42,000원 영향 계산 → 공유 중인 서비스라 해지 대신 **요금제 조정 문의 초안** |
| 구독 자동 갱신 인상 (쿠팡 와우 4,990 → 7,890원) | **해지 요청 초안** → `send_mail`은 승인 대기 |
| 같은 금액이 한 달에 두 번 승인 (노션 12,000원 ×2) | 중복 청구로 판단 → **환불 요청 초안** → 승인하면 발송 어댑터로 |
| 결제 실패 (유튜브 프리미엄, 카드 한도) | 금액과 무관하게 즉시 **조치 카드** (재시도 전에 할 일) |
| 일회성 쇼핑 (무신사 38,000원) | **침묵** — 고정비가 아니다 |
| 같은 인상 안내 재수신 | **침묵** — 이미 초안을 만들어 두었다 |
| 월 500원 인상 (연 6,000원) | **침묵** — 이 사람의 알림 기준(연 12,000원) 미만 |
| 제목엔 9,900원, 본문엔 3,900원 | **본문을 사실로** 삼아 정정하고 **침묵** |
| 사용자가 거절한 서비스의 재안내 | **침묵** — 거절을 기억한다 |

조용한 것이 기본값입니다. 안내 9건 중 5건은 아무 말도 하지 않았고, 그 침묵의 이유도 모두 기록에 남습니다.
(개인화 비교용 변형 1건을 더해 판단 기록은 10건입니다.)

## 구조

```
inbox/*.md ──▶ Deep Agents (quiet_desk)
                    │  write_todos로 계획
                    │  read_event / read_ledger / read_decision_log 로 근거 확인
                    │  compute_impact 로 월·연 차액 계산
                    ├─▶ task → evidence_auditor (서브에이전트)
                    │        read_event + verify_quotes 로 인용문 원문 대조
                    ├─▶ save_draft (초안·조치 카드)
                    └─▶ send_mail ──(HumanInTheLoop interrupt)──▶ 사용자 승인 ──▶ outbox
                                                        └─ 거절 → 기록만, 발송 없음
                    ▼
          decisions/*.json (입력 · 인용 · 도구 호출 · 판단 · 보류 사유)
                    ▼
          site/index.html (실행 기록 콘솔)
```

- **에이전트**: `deepagents.create_deep_agent` (LangChain 1.6 / LangGraph 1.3). 기본 제공되는 계획(`write_todos`)·파일 도구·`task` 위에 우리 도구 7개를 얹었습니다.
- **서브에이전트**: `evidence_auditor` — 판단마다 인용문이 원문에 실제로 있는지 검사합니다. 감사 없이 기록되지 않습니다.
- **승인 게이트**: `interrupt_on={"send_mail": True}` → LangGraph interrupt. 승인/거절/보류가 상태로 남고, 거절은 이후 제안을 막는 기억이 됩니다.
- **개인화**: `examples/persona.json`의 목표·알림 기준·공유 서비스·규칙이 프롬프트와 판단에 들어갑니다. 같은 안내라도 기준이 다르면 판단이 달라집니다(콘솔 하단 비교).

## 실행

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pip install langchain-openai    # 실시간 모델을 쓸 때만 (또는 langchain-anthropic / langchain-google-genai)

python scripts/run_demo.py          # 10건 판단 기록 생성 (examples/decisions, runs/records.json)
python -m quietdesk.cli render      # site/index.html 콘솔 생성
python -m quietdesk.cli list        # 받은편지함 · 판단 목록
python -m quietdesk.cli run evt-2026-12-08-netflix --approve wait
```

### 실제 모델로 돌리기

```bash
export OPENAI_API_KEY=...           # 또는 ANTHROPIC_API_KEY / GOOGLE_API_KEY
python scripts/run_demo.py --model openai:gpt-5-mini
```

같은 그래프·같은 도구·같은 승인 게이트를 그대로 쓰고, 판단만 실시간 모델이 합니다.
키가 없을 때는 `quietdesk/scripted.py`의 결정론적 리플레이가 프롬프트가 지시하는 절차를 그대로 따라갑니다(도구 호출·서브에이전트·interrupt 모두 실제 실행). 이 덕분에 데모 기록이 매번 같은 순서로 재현됩니다.

### LangSmith 추적

```bash
export LANGSMITH_TRACING=true LANGSMITH_API_KEY=...
python scripts/run_demo.py --model openai:gpt-5-mini
```

Deep Agents/LangGraph 실행은 표준 콜백을 타므로 LangSmith에 그대로 올라갑니다. 키가 없어도 각 판단은 `decisions/*.json`과 콘솔의 "실행 기록"에 도구 호출·인자·결과·소요시간으로 남습니다.

## 테스트 · 검수

```bash
python -m pytest -q                 # 33 passed
python scripts/verify_ui.py         # 실제 Chromium으로 콘솔 렌더 검수 + 스크린샷 9장
```

- `tests/test_reference.py` — 판단 규칙(임계값·중복·정정·일회성·공유 서비스·개인화)
- `tests/test_graph.py` — 실제 그래프 실행: 승인 전 발송 없음, 거절 후 재제안 없음, 인용 원문 대조, 서브에이전트 호출
- `tests/test_console.py` — 콘솔에 외부 CDN 없음, 모든 기록 임베드 확인
- `scripts/verify_ui.py` — 페이지 오류 0 확인, 데스크톱/모바일 스크린샷 (`screenshots/`)

## 알려진 한계

- **발송은 dry-run**: `send_mail`은 `outbox/`에 메일 파일을 쓰는 어댑터입니다. 실제 SMTP/Gmail 어댑터는 이 함수 하나만 교체하면 됩니다(승인 게이트는 그대로).
- **원문은 로컬 이벤트 재생**: 메일함·카드 알림 실시간 연동 대신 `examples/inbox/*.md`를 재생합니다. 대회 규정이 "실시간 연동과 로컬 이벤트 재생을 똑같이 인정"하므로 이 방식을 택했고, 어댑터 경계(`DeskStore.events`)는 그대로 둡니다.
- **모델 없이 기록한 데모**: 키가 없는 환경이라 `runs/records.json`은 결정론적 리플레이로 만들었습니다. 실시간 모델 실행 경로는 `--model` 인자로 동일하게 동작하며, 문장 품질은 모델에 따라 달라집니다.
- **판단 범위**: 반복 결제(구독·멤버십)만 봅니다. 대출·보험·세금 같은 고정비는 원장 스키마만 확장하면 같은 흐름에 들어옵니다.

## 라이선스 · 크레딧

- 코드: MIT (`LICENSE`)
- 사용한 오픈소스: [LangChain](https://github.com/langchain-ai/langchain) · [LangGraph](https://github.com/langchain-ai/langgraph) · [Deep Agents](https://github.com/langchain-ai/deepagents) · [Pydantic](https://github.com/pydantic/pydantic) · [pytest](https://github.com/pytest-dev/pytest) · [Playwright](https://github.com/microsoft/playwright)(검수용)
- 콘솔은 프레임워크 없이 만든 자체 완결 HTML/CSS/JS입니다. 웹폰트·CDN을 쓰지 않습니다.
- 샘플 인물·금액·메일은 모두 **가상 데이터**입니다. 실제 개인·카드 정보가 아닙니다.
