"""표준 영업관리 엑셀 양식(영업관리_양식.xlsx)을 만든다 — 시트의 장부 탭과 같은 머리글 + 예시 두 줄 + 작성 안내.
    .venv/bin/python .claude/skills/init-sales-agent/templates/make_xlsx.py
엑셀이 없는 회사는 이 양식에 채워 넣고, 있는 회사는 이 머리글에 맞춰 옮긴다.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import g, seed
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

LEDGER = ['고객', '영업기회', '영업활동', '이슈', '계약', '지원이력']
ISSUES = [['2026-12-13', '미르화학', '협력사와 도면을 메일로 주고받아 유출 경로를 추적할 수 없음', '위험', '김도윤', '열림', '회의 2026-12-13'],
          ['2026-12-13', '미르화학', '퇴사자 PC에 남은 문서를 회수할 절차가 없음', '요구사항', '김도윤', '열림', '회의 2026-12-13']]
GUIDE = [
    ('이 양식은', '영업 비서 구글 시트의 장부 탭과 같은 모양입니다. 탭마다 1행 머리글은 그대로 두고 2행부터 채웁니다. 예시 두 줄(가상 회사 가나소프트)은 지우고 쓰세요.'),
    ('날짜', 'YYYY-MM-DD (예: 2026-12-19). 예상 계약월은 YYYY-MM (예: 2027-02).'),
    ('금액', '원 단위 숫자 (예: 120000000). 「1.2억」 「1,200만」처럼 적어도 옮길 때 숫자로 바꿉니다.'),
    ('확률(%)', '0~100 숫자. 단계표 기본값은 리드 10 · 제안 30 · 협상 60 · 계약 이후 100 · 실주 0.'),
    ('단계', '리드 · 제안 · 협상 · 계약 · 수금 · 유지보수 · 갱신 · 실주 중 하나(시트 「단계」 탭의 단계표 — 회사마다 바꿀 수 있음).'),
    ('영업활동 유형', '방문 · 전화 · 메일 · 데모 · 회의 · 기타.'),
    ('이슈 구분 · 상태', '구분: 요구사항 · 불만 · 기술 문의 · 위험. 상태: 열림 · 진행 · 닫힘.'),
    ('계약 청구 주기', '월 · 분기 · 연. 다음 수금일을 적어 두면 「다가오는 일」에 나옵니다.'),
    ('옮기기', 'Claude Code에서 「영업 에이전트 열어 줘」(처음이면 설치하면서 이 파일을 시트로 옮깁니다).'),
]

wb = Workbook()
ws = wb.active
ws.title = '작성 안내'
ws.append(['항목', '설명'])
for r in GUIDE:
    ws.append(list(r))
ws.column_dimensions['A'].width = 18
ws.column_dimensions['B'].width = 110
head_fill = PatternFill('solid', fgColor='E8F0FD')
for c in ws[1]:
    c.font = Font(bold=True); c.fill = head_fill
for tab in LEDGER:
    w = wb.create_sheet(tab)
    head = g.TABS[tab]
    w.append(head)
    rows = ISSUES if tab == '이슈' else seed.DATA.get(tab, [])[:2]
    for r in rows:
        w.append(r)
    for j, h in enumerate(head, start=1):
        w.cell(1, j).font = Font(bold=True); w.cell(1, j).fill = head_fill
        wide = h in g.WIDE
        w.column_dimensions[w.cell(1, j).column_letter].width = 44 if wide else 16
        for i in range(2, len(rows) + 2):
            if wide:
                w.cell(i, j).alignment = Alignment(wrap_text=True, vertical='top')
            if '(원' in h:
                w.cell(i, j).number_format = '#,##0'
    w.freeze_panes = 'A2'
out = os.path.join(HERE, '영업관리_양식.xlsx')
wb.save(out)
print(out)
