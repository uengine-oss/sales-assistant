"""시험 · 시연 전에 시트를 가상 데이터만 있던 처음 상태로 — 가상 데이터 뒤에 붙은 행(질문 · 등록 · 변경기록)을 지운다.
    python3 tests/reset.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import g, seed
from sheet import sid, values
keep = {t: len(r) for t, r in seed.DATA.items()}
meta = g.call('GET', f'{g.SHEETS}/{sid()}', params={'fields': 'sheets.properties(title,sheetId)'})
reqs, done = [], []
for s in meta['sheets']:
    t, gid = s['properties']['title'], s['properties']['sheetId']
    if t == '설정' or t not in g.TABS:
        continue
    n = len(values(t, 'A1:A'))
    first = 1 + keep.get(t, 0)  # (0부터 센 행 번호: 머리글 0 + 가상 데이터)
    if n > first:
        reqs.append({'deleteDimension': {'range': {'sheetId': gid, 'dimension': 'ROWS', 'startIndex': first, 'endIndex': n}}})
        done.append(f'{t} {n - first}행')
if reqs:
    g.call('POST', f'{g.SHEETS}/{sid()}:batchUpdate', body={'requests': reqs})
print('지움: ' + (', '.join(done) if done else '없음'))
