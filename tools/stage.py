"""영업 단계 넘기기 — 칸반 보드의 「다음 단계로」 · 채팅의 「○○ 계약으로 넘겨 줘」를 기록하는 도구.
문서는 단계마다 정해진 스킬이 만들고, 이 도구는 시트 기록만 맡는다(단계 · 확률 · 단계 변경일 · 문서 칸 · 「단계기록」 탭).

    python3 tools/stage.py list                        # 단계표(시트 「단계」 탭 — 회사마다 바꿈)
    python3 tools/stage.py show <영업기회 행>            # 그 건의 지금 단계 · 다음 단계 · 넘어갈 때 만들 문서 · 스킬
    python3 tools/stage.py move <영업기회 행> <단계> [--doc "문서 이름|링크" …] [--next "새 단계의 다음 할 일"] [--note "…"]
    python3 tools/stage.py split <금액> 30 40 30          # 수금 회차 금액(비율 % — 원 단위, 나머지는 마지막 회차에)
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g
from sheet import rows, stage_table, log_change, sid, show as fmt


def table():
    t = stage_table()
    return t, {r['단계']: r for r in t}


def flow(t):
    """앞으로 나아가는 단계들(구분이 「종료」인 것은 빼고) — 「다음 단계」는 이 순서로."""
    return [r['단계'] for r in t if r.get('구분') != '종료']


def cmd_list(a):
    t, _ = table()
    for r in t:
        doc = f" → 만들 문서: {r['넘어갈 때 만들 문서']}({r['스킬']} 스킬)" if r.get('넘어갈 때 만들 문서') else ''
        print(f"{r['순서']}. {r['단계']} [{r['구분']} · 확률 {fmt(r['확률(%)'])}%]{doc} — {r.get('설명', '')}")


def get(row):
    head, rs = rows('영업기회')
    r = dict(rs).get(row)
    if r is None:
        g.die(f'영업기회 {row}행이 비어 있거나 없습니다 — sheet.py read 영업기회 --find <고객> 로 행을 확인하세요')
    return head, r


def cmd_show(a):
    t, by = table()
    _, r = get(a.row)
    cur = r.get('단계', '')
    f = flow(t)
    nxt = f[f.index(cur) + 1] if cur in f and f.index(cur) + 1 < len(f) else None
    print(f"영업기회 {a.row}행 · {r.get('고객명')} · {r.get('건명')} · {fmt(r.get('금액(원)'))}원 · 지금 단계 {cur or '(없음)'}"
          + (f" · 단계 변경일 {r['단계 변경일']}" if r.get('단계 변경일') else ''))
    if nxt:
        n = by[nxt]
        print(f"다음 단계: {nxt} — 만들 문서: {n.get('넘어갈 때 만들 문서') or '(없음)'}"
              + (f" → {n['스킬']} 스킬" if n.get('스킬') else '') + f" · {n.get('설명', '')}")
    else:
        print('다음 단계: 없음(마지막 단계이거나 종료된 건)')
    if r.get('문서'):
        print('지금까지 만든 문서:\n' + str(r['문서']))


def cmd_move(a):
    t, by = table()
    if a.stage not in by:
        g.die(f'「{a.stage}」 단계가 단계표에 없습니다: ' + ' · '.join(by))
    head, r = get(a.row)
    cur = r.get('단계', '')
    if cur == a.stage:
        g.die(f'이미 「{cur}」 단계입니다')
    f = flow(t)
    jump = ''
    if cur in f and a.stage in f and f.index(a.stage) != f.index(cur) + 1:
        jump = ' (건너뜀)' if f.index(a.stage) > f.index(cur) + 1 else ' (되돌림)'
    docs = []
    for d in a.doc or []:
        name, _, link = d.partition('|')
        docs.append(f'{a.stage} · {name.strip()}: {link.strip()}' if link else f'{a.stage} · {name.strip()}')
    patch = {'단계': a.stage, '확률(%)': by[a.stage].get('확률(%)', ''), '단계 변경일': g.today_kst(), '수정일': g.today_kst()}
    if a.next:
        patch['다음 할 일'] = a.next
    if docs:
        patch['문서'] = '\n'.join(([str(r['문서'])] if r.get('문서') else []) + docs)
    data = [{'range': f"'영업기회'!{g.col(head.index(k))}{a.row}", 'values': [[v]]} for k, v in patch.items() if k in head]
    g.call('POST', f'{g.SHEETS}/{sid()}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})
    who = g.asker()[0]
    g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q("단계기록", "A1")}:append',
           params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'},
           body={'values': [[g.now_kst(), r.get('고객명', ''), r.get('건명', ''), a.row, cur, a.stage, '\n'.join(docs) or (a.note or ''), who]]})
    log_change('영업기회', a.row, f'단계: {cur or "(빈칸)"} → {a.stage}{jump}' + (f' · 문서 {len(docs)}개' if docs else ''))
    print(f"영업기회 {a.row}행 {r.get('고객명')} · {r.get('건명')}: {cur or '(빈칸)'} → {a.stage}{jump}. 단계기록 한 줄."
          + (f" 문서 {len(docs)}개를 「문서」 칸에 붙였습니다." if docs else ''))


def cmd_split(a):
    total = int(round(float(str(a.amount).replace(',', ''))))
    if sum(a.ratios) != 100:
        g.die(f'비율 합이 100이 아닙니다: {a.ratios}')
    parts = [total * r // 100 for r in a.ratios]
    parts[-1] += total - sum(parts)
    names = ['계약금', '중도금', '잔금'] if len(parts) == 3 else [f'{k + 1}회차' for k in range(len(parts))]
    for n, r, v in zip(names, a.ratios, parts):
        print(f'{n}\t{r}%\t{v}')
    print(f'합계\t100%\t{sum(parts)}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('list')
    p = sp.add_parser('show'); p.add_argument('row', type=int)
    p = sp.add_parser('move'); p.add_argument('row', type=int); p.add_argument('stage'); p.add_argument('--doc', action='append'); p.add_argument('--note'); p.add_argument('--next', help='새 단계의 다음 할 일')
    p = sp.add_parser('split'); p.add_argument('amount'); p.add_argument('ratios', type=int, nargs='+')
    a = ap.parse_args()
    {'list': cmd_list, 'show': cmd_show, 'move': cmd_move, 'split': cmd_split}[a.cmd](a)
