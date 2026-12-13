---
name: maintenance
description: 유지보수 안내문(무상 기간 · 유상 전환 조건 · 연락 창구)을 구글 문서로 만든다 — 유지보수 단계로 넘어갈 때(pipeline) 또는 「○○ 유지보수 안내문 만들어 줘」.
---

# 유지보수 안내

1. `python3 tools/report.py customer <고객명>` — 계약 탭의 검수일 · 무상 종료일 · 유지보수 금액, 지원 이력.
2. 검수일이 비었으면 사람이 말한 검수일로 계약 행을 고치고(`update 계약 <행> '{"검수일": …, "무상 종료일": …}'` — 무상 기간은 company.md 기준), 모르면 고치지 말고 `[확인 필요: 검수일]`.
3. 양식 `.claude/skills/init-sales-agent/templates/유지보수안내_양식.md` 로 `out/<고객명>-유지보수안내-<YYYYMMDD-HHMM>.md` → `python3 tools/doc.py … --title "<고객명> 유지보수 안내"` → 링크.
