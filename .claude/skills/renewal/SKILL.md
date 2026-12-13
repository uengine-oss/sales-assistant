---
name: renewal
description: 유지보수 갱신 안내문과 갱신 견적을 구글 문서로 만든다 — 갱신 단계로 넘어갈 때(pipeline) 또는 「○○ 유지보수 갱신 안내해 줘」.
---

# 갱신 안내 · 견적

1. `python3 tools/report.py customer <고객명>` — 계약 탭의 무상 종료일 · 유지보수 금액(원/년) · 청구 주기, 지원 이력(지난 1년 지원 건수 — 코드로 센 값).
2. 양식 `.claude/skills/init-sales-agent/templates/갱신안내_양식.md` 로 `out/<고객명>-갱신안내-<YYYYMMDD-HHMM>.md` — 갱신 금액은 계약 탭의 「유지보수 금액(원/년)」 그대로(인상 · 할인은 사람이 말한 것만).
3. `python3 tools/doc.py … --title "<고객명> 유지보수 갱신 안내 · 견적"` → 링크. 계약 행 메모에 「갱신 안내 YYYY-MM-DD」를 덧붙인다(`update 계약`).
