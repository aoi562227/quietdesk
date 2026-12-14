# 구조 노트

## 파일 책임

| 경로 | 역할 |
|---|---|
| `quietdesk/models.py` | 판단 스키마(Pydantic): Persona, Ledger, Event, Citation, Artifact, DecisionRecord |
| `quietdesk/store.py` | 데스크 폴더 상태: inbox 파싱, 원장·판단 기록 읽기/쓰기, 초안, outbox |
| `quietdesk/tools.py` | 도구 7종(읽기 4 · 준비 1 · 외부 행동 1) + 감사 도구 2종 + `ReadMemory`(실제로 연 원문) |
| `quietdesk/prompt.py` | 데스크 시스템 프롬프트(사람·규칙·절차)와 최종 JSON 계약, 감사자 프롬프트 |
| `quietdesk/agent.py` | `create_deep_agent` 조립: 서브에이전트, `interrupt_on`, 체크포인터 |
| `quietdesk/reference.py` | 프롬프트가 지시하는 절차를 결정론적으로 재현하는 참조 정책(리플레이·테스트용) |
| `quietdesk/scripted.py` | 결정론적 `BaseChatModel` — 그래프는 그대로, 다음 행동만 재생 |
| `quietdesk/runner.py` | 한 이벤트 실행: 추적 콜백, interrupt 처리, JSON 검증, 인용 대조, 기록 저장 |
| `quietdesk/console.py` | 기록 → 자체 완결 HTML 콘솔 |
| `scripts/run_demo.py` | 데모 9건 + 개인화 변형 1건 기록 생성 |
| `scripts/verify_ui.py` | Playwright로 실제 렌더 검수 + 스크린샷 |

## 판단 흐름의 안전장치

1. **스키마 검증** — 최종 답변이 `DraftDecision`을 통과하지 못하면 한 번 교정 요청, 그래도 실패하면 실패 기록.
2. **인용 대조** — `ReadMemory`에 남은 원문에 없는 인용은 통과하지 못한다. 러너가 `decisions/*.json`에 `인용 검증 실패`를 남긴다.
3. **행동 분리** — 외부 행동 도구는 하나(`send_mail`)뿐이고 `interrupt_on`으로 묶여 있다. 다른 도구는 데스크 폴더 밖으로 나가지 않는다.
4. **기억** — 거절 기록은 이후 같은 서비스 제안을 막는다. 중복 안내는 이전 판단으로 걸러진다.

## 상태 전이

```
event ──▶ act (부작용 없음)                예: 조치 카드, 공유 서비스 초안
      ──▶ await_approval ──▶ approve ──▶ act        (outbox 파일 생성)
                          └─ reject  ──▶ cancelled  (발송 없음, 기억됨)
      ──▶ silent                          (이유와 인용만 기록)
```

## 재현

```bash
python scripts/run_demo.py     # 결정론적 리플레이 → 같은 판단·같은 순서
python -m quietdesk.cli render # 콘솔 재생성
python -m pytest -q            # 33개
```
