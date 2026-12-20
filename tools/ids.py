"""고객 · 영업기회 · 이슈 ID — 새 행에 번호를 매기고, 있는 시트에는 ID 칸만 채운다(지우기 없음).

    python3 tools/ids.py migrate                 # 계획만 보여 줌(기본 · 시트를 고치지 않음)
    python3 tools/ids.py migrate --apply         # 빈 ID 칸을 채움(이미 있는 값 · 다른 칸은 건드리지 않음)
    python3 tools/ids.py migrate --sheet <시트 ID> [--apply]   # 시험용 복사본에(sales-agent.json 의 시트가 아닌 것)
    python3 tools/ids.py show <ID>               # ID 하나가 가리키는 행을 모두

ID 꼴: 고객 CU-0001 · 영업기회 OP-0001 · 이슈 IS-0001(숫자 네 자리 이상). 이름 글자가 아니라 ID 로 가리킨다 —
고객 이름은 영업 시트 안에만 두고, 공장 쪽 문서(git)에는 ID 만 쓴다.

채우는 차례(위에서 아래로):
  1. 고객 「고객 ID」: 빈 행에 행 순서대로 CU-… 를 매긴다.
  2. 영업기회 · 이슈 「고객 ID」: 「고객명」이 고객 탭의 고객과 글자 그대로(빈칸 · 대소문자 무시) 하나만 맞을 때 채운다.
     둘 이상 맞거나(같은 이름 고객) 하나도 안 맞으면 비워 두고 보고에 적는다 — 추측하지 않는다.
  3. 영업기회 「영업기회 ID」 · 이슈 「이슈 ID」: 빈 행에 행 순서대로.
  4. 영업활동 · 계약 · 회의록 · 지원이력 「고객 ID」: 2와 같은 글자 그대로 맞춤.
이름 맞춤은 글자 비교(빈칸 · 대소문자 무시)만 한다 — 뜻을 읽어 짐작하지 않는다.
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g

ID_RE = re.compile(g.ID_FORMAT)
NUM = re.compile(r'^(CU|OP|IS)-(\d+)$')
# 「고객명」으로 「고객 ID」를 채우는 탭
BY_NAME = ['영업기회', '이슈', '영업활동', '계약', '회의록', '지원이력']


def norm(s):
    return re.sub(r'\s+', '', str(s)).lower()


def fmt(prefix, n):
    return f'{prefix}-{n:04d}'


def next_number(prefix, existing):
    """이미 있는 ID 들 가운데 가장 큰 번호 + 1."""
    top = 0
    for v in existing:
        m = NUM.match(str(v).strip())
        if m and m.group(1) == prefix:
            top = max(top, int(m.group(2)))
    return top + 1


def customer_index(customers):
    """[(행, 고객 행)] → {정규화한 이름: [고객 ID …]} (ID 가 없는 고객은 빈 문자열로 세어 둘 이상 맞음을 알아챈다)."""
    idx = {}
    for _, r in customers:
        n = norm(r.get('고객명', ''))
        if n:
            idx.setdefault(n, []).append(str(r.get('고객 ID', '')).strip())
    return idx


def find_customer(idx, name):
    """고객명 → (고객 ID | None, 까닭 | None). 하나만 글자 그대로 맞을 때만 ID."""
    hits = idx.get(norm(name), [])
    if len(hits) == 1 and hits[0]:
        return hits[0], None
    if not hits:
        return None, '고객 탭에 같은 이름이 없음'
    if len(hits) > 1:
        return None, '같은 이름의 고객이 둘 이상'
    return None, '고객에 ID 가 아직 없음'


def plan(tabs):
    """tabs = {탭: (머리글, [(행 번호, {칸: 값})])} → (고칠 칸 [(탭, 행, 칸, 값)], 건너뜀 [(탭, 행, 까닭)], 요약 {탭: 채울 칸 수}).
    이미 값이 있는 칸은 절대 바꾸지 않는다. 지우는 일 없음."""
    changes, skipped = [], []
    cust_head, cust_rows = tabs.get('고객', ([], []))
    work = {t: [(i, dict(r)) for i, r in rs] for t, (_, rs) in tabs.items()}
    # 1. 고객 ID
    if '고객 ID' in cust_head:
        used = [r.get('고객 ID', '') for _, r in work['고객']]
        n = next_number('CU', used)
        for i, r in work['고객']:
            if not str(r.get('고객 ID', '')).strip() and str(r.get('고객명', '')).strip():
                r['고객 ID'] = fmt('CU', n)
                changes.append(('고객', i, '고객 ID', r['고객 ID']))
                n += 1
    idx = customer_index(work.get('고객', []))
    # 2 · 4. 고객 ID(이름 글자 맞춤)
    for t in BY_NAME:
        head, _ = tabs.get(t, ([], []))
        if '고객 ID' not in head:
            continue
        for i, r in work[t]:
            if str(r.get('고객 ID', '')).strip() or not str(r.get('고객명', '')).strip():
                continue
            cid, why = find_customer(idx, r.get('고객명', ''))
            if cid:
                r['고객 ID'] = cid
                changes.append((t, i, '고객 ID', cid))
            else:
                skipped.append((t, i, why))
    # 3. 영업기회 ID · 이슈 ID
    for t, (col, prefix) in g.ID_COLS.items():
        if t == '고객':
            continue
        head, _ = tabs.get(t, ([], []))
        if col not in head:
            continue
        n = next_number(prefix, [r.get(col, '') for _, r in work[t]])
        for i, r in work[t]:
            if not str(r.get(col, '')).strip() and any(str(v).strip() for v in r.values()):
                r[col] = fmt(prefix, n)
                changes.append((t, i, col, r[col]))
                n += 1
    summary = {}
    for t, _, c, _ in changes:
        summary[(t, c)] = summary.get((t, c), 0) + 1
    return changes, skipped, summary


def stamp(tab, head, d, existing, customers=None):
    """새로 쓸 행 d(dict)에 ID 를 붙인다 — sheet.py add 가 부른다. existing = 그 탭의 [(행, 행 dict)], customers = 고객 탭의 [(행, 행 dict)].
    ID 칸이 탭에 없으면(시트가 아직 이 형식이 아님) 아무것도 하지 않는다. 이미 값이 있으면 그대로 둔다.
    → 붙인 ID 들 {칸: 값}"""
    out = {}
    if tab in g.ID_COLS:
        col, prefix = g.ID_COLS[tab]
        if col in head and not str(d.get(col, '')).strip():
            d[col] = fmt(prefix, next_number(prefix, [r.get(col, '') for _, r in existing]))
            out[col] = d[col]
    if '고객 ID' in head and tab != '고객' and not str(d.get('고객 ID', '')).strip() and str(d.get('고객명', '')).strip() and customers is not None:
        cid, _ = find_customer(customer_index(customers), d.get('고객명', ''))
        if cid:
            d['고객 ID'] = cid
            out['고객 ID'] = cid
    return out


ALL_TABS = ['고객', '영업기회', '이슈', '영업활동', '계약', '회의록', '지원이력']


def rows_of(sid, tab):
    """다른 시트(시험용 복사본)의 한 탭."""
    r = g.call('GET', f'{g.SHEETS}/{sid}/values/{g.q(tab, "A1:Z")}', params={'valueRenderOption': 'UNFORMATTED_VALUE', 'dateTimeRenderOption': 'FORMATTED_STRING'})
    v = r.get('values', [])
    if not v:
        return [], []
    head = [str(h).strip() for h in v[0]]
    out = []
    for i, row in enumerate(v[1:], start=2):
        if not any(str(c).strip() for c in row):
            continue
        out.append((i, {h: (row[j] if j < len(row) else '') for j, h in enumerate(head) if h}))
    return head, out


def ensure_columns(sid, heads, apply):
    """ID 칸 머리글이 없는 탭에는 머리글만 뒤에 더한다(있는 칸 · 데이터는 건드리지 않음). → 더한 칸 {탭: [칸]}"""
    added = {}
    data = []
    for t in ALL_TABS:
        want = g.TABS[t]
        have = heads.get(t) or []
        if not have:
            continue
        if have == want[:len(have)] and len(have) < len(want):
            added[t] = want[len(have):]
            data.append({'range': f"'{t}'!{g.col(len(have))}1", 'values': [want[len(have):]]})
        elif have != want[:len(have)]:
            miss = [c for c in want if c not in have and (c.endswith(' ID') or c in ('change', '개발 상태'))]
            if miss:
                print(f'주의: 「{t}」 머리글이 형식과 달라 칸 추가를 건너뜁니다: {have}')
    if apply and data:
        # 탭의 칸 수가 모자라면 먼저 늘린다
        meta = g.call('GET', f'{g.SHEETS}/{sid}', params={'fields': 'sheets.properties(title,sheetId,gridProperties.columnCount)'})
        cols = {x['properties']['title']: (x['properties']['sheetId'], x['properties'].get('gridProperties', {}).get('columnCount', 26)) for x in meta['sheets']}
        widen = [{'appendDimension': {'sheetId': cols[t][0], 'dimension': 'COLUMNS', 'length': len(g.TABS[t]) - cols[t][1]}}
                 for t in added if t in cols and cols[t][1] < len(g.TABS[t])]
        if widen:
            g.call('POST', f'{g.SHEETS}/{sid}:batchUpdate', body={'requests': widen})
        g.call('POST', f'{g.SHEETS}/{sid}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})
    return added


def migrate(sid, apply=False, out=print):
    """있는 시트에 ID 를 매긴다. apply 가 아니면 아무것도 쓰지 않는다. → (칸 추가 {탭: [칸]}, 고칠 칸, 건너뜀)"""
    tabs = {t: rows_of(sid, t) for t in ALL_TABS}
    heads = {t: tabs[t][0] for t in ALL_TABS}
    added = ensure_columns(sid, heads, apply)
    # 머리글이 늘어날 것으로 보고 계획한다(쓰기 전에도 계획이 같게)
    for t, cols in added.items():
        h, rs = tabs[t]
        tabs[t] = (h + cols, rs)
    changes, skipped, summary = plan(tabs)
    out(('적용' if apply else '계획(시트를 고치지 않음)') + f' — 시트 {sid[:8]}…')
    for t, cols in added.items():
        out(f'  칸 추가 「{t}」: ' + ' · '.join(cols))
    for (t, c), n in sorted(summary.items()):
        out(f'  「{t}」 {c}: {n}칸 채움')
    for t, i, why in skipped:
        out(f'  건너뜀 「{t}」 {i}행 — {why}')
    out(f'  합계: {len(changes)}칸 채움 · {len(skipped)}행은 비워 둠(위 까닭) · 지우는 것 없음')
    if apply and changes:
        hdr = {t: tabs[t][0] for t in tabs}
        data = [{'range': f"'{t}'!{g.col(hdr[t].index(c))}{i}", 'values': [[v]]} for t, i, c, v in changes]
        for k in range(0, len(data), 400):
            g.call('POST', f'{g.SHEETS}/{sid}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data[k:k + 400]})
        g.call('POST', f'{g.SHEETS}/{sid}/values/{g.q("변경기록", "A:E")}:append',
               params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'},
               body={'values': [[g.now_kst(), '공장 연결(ids.py)', 'ID', f'{len(changes)}칸', 'ID 칸 채움: ' + ', '.join(f'{t}.{c} {n}' for (t, c), n in sorted(summary.items()))]]})
    return added, changes, skipped


def cmd_show(a):
    import sheet
    want = a.id.strip().upper()
    if not ID_RE.match(want):
        g.die('ID 꼴이 아닙니다(CU-0001 · OP-0001 · IS-0001)')
    hit = 0
    for t in ALL_TABS:
        head, rs = sheet.rows(t)
        for i, r in rs:
            if any(str(v).strip().upper() == want for k, v in r.items() if k.endswith(' ID')):
                hit += 1
                print(f'[{t} {i}행] ' + ' | '.join(f'{k}={v}' for k, v in r.items() if str(v).strip()))
    if not hit:
        print('없음')


def main():
    ap = argparse.ArgumentParser(description='고객 · 영업기회 · 이슈 ID')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('migrate'); p.add_argument('--apply', action='store_true'); p.add_argument('--sheet')
    p = sp.add_parser('show'); p.add_argument('id')
    a = ap.parse_args()
    if a.cmd == 'migrate':
        sid = a.sheet or g.config()['sheet_id']
        if a.apply and not a.sheet:
            print('주의: 이 PC 의 영업 시트에 실제로 씁니다(지우는 것은 없음 — 빈 ID 칸만 채움).')
        migrate(sid, apply=a.apply)
    else:
        cmd_show(a)


if __name__ == '__main__':
    main()
