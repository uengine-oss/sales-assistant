"""시험 · 시연 전에 시트를 가상 데이터만 있던 처음 상태로 — 장부 · 질문 · 기록 탭의 2행부터를 비우고 가상 데이터를 다시 쓴다.
단계를 넘긴 행 · 고친 행도 처음 값으로 돌아간다. 「설정」(폴더 위치) · 「단계」(단계표)는 건드리지 않는다.
    python3 tests/reset.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import g, seed
from sheet import sid, values

KEEP = ('설정', '단계')
meta = g.call('GET', f'{g.SHEETS}/{sid()}', params={'fields': 'sheets.properties(title,sheetId)'})
tabs = [x['properties']['title'] for x in meta['sheets'] if x['properties']['title'] in g.TABS and x['properties']['title'] not in KEEP]
vr = g.call('GET', f'{g.SHEETS}/{sid()}/values:batchGet', params={'ranges': [f"'{t}'!A1:A" for t in tabs]})  # (한 번에 — 분당 읽기 한도)
reqs, done = [], []
for t, r in zip(tabs, vr.get('valueRanges', [])):
    n = len(r.get('values', []))
    if n > 1:
        reqs.append(f"'{t}'!A2:Z{n}")  # (행을 지우지 않고 비운다 — 칸 서식(금액 쉼표 등)이 남게)
        done.append(f'{t} {n - 1}행')
if reqs:
    g.call('POST', f'{g.SHEETS}/{sid()}/values:batchClear', body={'ranges': reqs})
seed.fill(sid())
print('지움: ' + (', '.join(done) if done else '없음') + ' → 가상 데이터 다시 씀')
