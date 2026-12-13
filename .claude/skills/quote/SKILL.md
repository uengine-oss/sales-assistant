---
name: quote
description: 견적서 초안을 구글 문서로 만든다 — 협상 단계로 넘어갈 때(pipeline) 또는 「○○ 견적서 만들어 줘」.
---

# 견적서

1. `python3 tools/report.py customer <고객명>` 과 `company.md`(제품 · 가격 기준)를 읽는다.
2. 양식 `.claude/skills/init-sales-agent/templates/견적서_양식.md` 를 따라 `out/<고객명>-견적서-<YYYYMMDD-HHMM>.md` 를 쓴다. 수량 · 단가 · 기간은 시트 · 회의 · 활동에 나온 것만, 없으면 `[확인 필요: …]`. 금액 합계는 영업기회 「금액(원)」과 맞춘다(다르면 확인 필요).
3. `python3 tools/doc.py out/<고객명>-견적서.md --title "<고객명> <건명> 견적서(초안)"` → 링크를 돌려준다.
