"""시험 · 시연 전에 시트를 가상 데이터만 있던 처음 상태로 — 장부 · 질문 · 기록 탭의 2행부터를 지우고 가상 데이터를 다시 쓴다.
단계를 넘긴 행 · 고친 행도 처음 값으로 돌아간다. 「설정」(폴더 위치) · 「단계」(단계표)는 건드리지 않는다.
    python3 tests/reset.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import g, seed
from sheet import sid, values

KEEP = ('설정', '단계')
meta = g.call('GET', f'{g.SHEETS}/{sid()}', params={'fields': 'sheets.properties(title,sheetId)'})
reqs, done = [], []
for s in meta['sheets']:
    t, gid = s['properties']['title'], s['properties']['sheetId']
    if t in KEEP or t not in g.TABS:
        continue
    n = len(values(t, 'A1:A'))
    if n > 1:
        reqs.append({'deleteDimension': {'range': {'sheetId': gid, 'dimension': 'ROWS', 'startIndex': 1, 'endIndex': n}}})
        done.append(f'{t} {n - 1}행')
if reqs:
    g.call('POST', f'{g.SHEETS}/{sid()}:batchUpdate', body={'requests': reqs})
seed.fill(sid())
print('지움: ' + (', '.join(done) if done else '없음') + ' → 가상 데이터 다시 씀')
