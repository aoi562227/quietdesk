# 샘플 데스크 (가상 인물)

이 폴더는 Quiet Desk가 판단하는 데 쓰는 전체 상태입니다. **모든 인물·금액·메일은 가상**이며 실제 개인정보나 카드 정보가 아닙니다.

| 파일 | 내용 |
|---|---|
| `persona.json` | 의뢰인(정도윤)의 목표·예산·알림 기준·공유 서비스·규칙 |
| `ledger.json` | 반복 결제 원장 7건 (월 합계 92,090원) |
| `inbox/*.md` | 도착한 안내 9건. 머리말(`id`, `received_at`, `source`, `subject`) + 본문 |
| `decisions/*.json` | 이벤트별 판단 기록 (원문 인용, 도구 호출, 승인 상태) |
| `drafts/*.md` | 저장된 초안·조치 카드 |
| `outbox/*.md` | 승인된 메일이 발송 어댑터로 넘어간 결과 (dry-run) |

## 처음부터 다시 만들기

```bash
rm -rf examples/decisions examples/drafts examples/outbox
mkdir -p examples/decisions examples/drafts examples/outbox
python scripts/run_demo.py
python -m quietdesk.cli render
```

`scripts/run_demo.py`는 안내 9건을 순서대로 판단하고(3번째·8번째는 승인/거절), 마지막에 알림 기준을 0원으로 바꾼 같은 사람의 판단을 한 건 더 만듭니다.
