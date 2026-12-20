"""구글 시트 읽기 · 쓰기 — 오케스트레이터 · 스킬 · 폴링 에이전트가 쓰는 하나뿐인 도구.

    python3 tools/sheet.py tabs                                   # 탭 · 머리글 · 행 수
    python3 tools/sheet.py read 고객 [--find 새날] [--where "담당 영업=김도윤"] [--limit 50] [--json]
    python3 tools/sheet.py add 고객 '{"고객명": "…", "업종": "…"}'
    python3 tools/sheet.py add-many 고객 out/import/고객.jsonl          # 여러 행 한 번에(엑셀 옮기기 — 한 줄이 한 행)
    python3 tools/sheet.py add-rows 수금 '[{"회차": "계약금", …}, {…}]'  # 여러 행 한 번에(명령 하나로 — 셸 반복문 금지)
    python3 tools/sheet.py update 영업기회 7 '{"단계": "견적", "확률(%)": 50}'
    python3 tools/sheet.py init [--title "영업 관리"] [--seed]      # 새 시트 만들기(처음 한 번)
    python3 tools/sheet.py migrate                                # 있는 시트를 지금 형식으로(빠진 탭 · 칸만 더함)
    python3 tools/sheet.py share <메일>                            # 팀원에게 시트 · 회의록 폴더 편집, 음성 폴더 보기 권한

add · update 는 「변경기록」 탭에 요청자(환경 변수 SALES_ASKER) · 탭 · 행 · 바뀐 내용을 한 줄 남긴다.
행 번호는 시트 왼쪽에 보이는 번호 그대로다(머리글이 1행).
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g

NUM_COLS = re.compile(r'\((원|원/년|%)\)$')


def sid():
    return g.config()['sheet_id']


def values(tab, rng='A1:Z'):
    r = g.call('GET', f'{g.SHEETS}/{sid()}/values/{g.q(tab, rng)}',
               params={'valueRenderOption': 'UNFORMATTED_VALUE', 'dateTimeRenderOption': 'FORMATTED_STRING'})
    return r.get('values', [])


def rows(tab):
    """[(행 번호, {머리글: 값})] — 빈 행은 뺀다."""
    v = values(tab)
    if not v:
        return [], []
    head = [str(h).strip() for h in v[0]]
    out = []
    for i, r in enumerate(v[1:], start=2):
        if not any(str(c).strip() for c in r):
            continue
        out.append((i, {h: (r[j] if j < len(r) else '') for j, h in enumerate(head) if h}))
    return head, out


def norm(s):
    return re.sub(r'\s+', '', str(s)).lower()


def to_cell(h, v):
    """금액 · 확률 칸은 숫자로(쉼표 · 「원」 · 「%」 떼기). 나머지는 글 그대로."""
    if v is None:
        return ''
    if NUM_COLS.search(h) and isinstance(v, str):
        t = v.replace(',', '').replace('원', '').replace('%', '').strip()
        if re.fullmatch(r'-?\d+(\.\d+)?', t):
            return float(t) if '.' in t else int(t)
    return v


def show(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, int) and abs(v) >= 10000:
        return f'{v:,}'
    return str(v)


def log_change(tab, row, text):
    who = g.asker()[0]
    g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q("변경기록", "A:E")}:append',
           params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'},
           body={'values': [[g.now_kst(), who, tab, row, text[:1000]]]})


def cmd_tabs(a):
    meta = g.call('GET', f'{g.SHEETS}/{sid()}', params={'fields': 'properties.title,sheets.properties(title,gridProperties.rowCount)'})
    print('시트:', meta['properties']['title'])
    for s in meta['sheets']:
        t = s['properties']['title']
        head, rs = rows(t)
        print(f'- {t} ({len(rs)}행): ' + ' · '.join(head))


def cmd_read(a):
    head, rs = rows(a.tab)
    if not head:
        g.die(f'탭 「{a.tab}」 이 없거나 비었습니다 — tabs 로 탭 이름을 확인하세요')
    for w in a.where or []:
        k, _, val = w.partition('=')
        k = k.strip()
        if k not in head:
            g.die(f'「{a.tab}」 에 「{k}」 칸이 없습니다. 칸: ' + ' · '.join(head))
        rs = [(i, r) for i, r in rs if norm(r.get(k, '')) == norm(val)]
    if a.find:
        f = norm(a.find)
        rs = [(i, r) for i, r in rs if any(f in norm(v) for v in r.values())]
    total = len(rs)
    rs = rs[-a.limit:] if a.limit else rs
    if a.json:
        print(json.dumps([{'행': i, **r} for i, r in rs], ensure_ascii=False))
        return
    print(f'「{a.tab}」 {total}행' + (f' 중 마지막 {len(rs)}행' if len(rs) < total else ''))
    for i, r in rs:
        print(f'[행 {i}] ' + ' | '.join(f'{k}={show(v)}' for k, v in r.items() if str(v).strip() != ''))


def parse_obj(s):
    try:
        d = json.loads(s)
    except json.JSONDecodeError as e:
        g.die(f'JSON 이 아닙니다: {e}')
    if not isinstance(d, dict):
        g.die('{"칸 이름": 값} 꼴이어야 합니다')
    return d


def stamp_ids(tab, head, items, existing):
    """새 행에 ID(고객 CU · 영업기회 OP · 이슈 IS)와 고객 ID 를 붙인다 — 시트에 ID 칸이 있을 때만. → 첫 행에 붙인 {칸: 값}"""
    import ids
    customers = None
    if '고객 ID' in head and tab != '고객':
        try:
            customers = rows('고객')[1]
        except SystemExit:
            customers = None
    first, seen = {}, list(existing)
    for k, d in enumerate(items):
        got = ids.stamp(tab, head, d, seen, customers)
        seen.append((0, dict(d)))
        if k == 0:
            first = got
    return first


def cmd_add(a):
    d = parse_obj(a.json_obj)
    head, existing = rows(a.tab)
    if not head:
        g.die(f'탭 「{a.tab}」 이 없습니다')
    bad = [k for k in d if k not in head]
    if bad:
        g.die(f'없는 칸: {bad} — 「{a.tab}」 칸: ' + ' · '.join(head))
    for k in ('등록일', '수정일'):
        if k in head and not d.get(k):
            d[k] = g.today_kst()
    stamped = stamp_ids(a.tab, head, [d], existing)
    row = [to_cell(h, d.get(h, '')) for h in head]
    r = g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q(a.tab, "A1")}:append',
               params={'valueInputOption': 'RAW', 'insertDataOption': 'OVERWRITE'}, body={'values': [row]})
    n = int(re.search(r'(\d+)(?::[A-Z]+\d+)?$', r['updates']['updatedRange']).group(1))
    log_change(a.tab, n, '추가: ' + ', '.join(f'{k}={show(to_cell(k, v))}' for k, v in d.items() if str(v) != ''))
    print(f'「{a.tab}」 {n}행에 추가했습니다.' + (' ID: ' + ', '.join(f'{k}={v}' for k, v in stamped.items()) if stamped else ''))


def cmd_add_rows(a):
    """여러 행을 한 번에 — 명령 하나로(셸 반복문으로 add 를 여러 번 부르지 않게). JSON 배열 [{"칸": 값}, …]."""
    try:
        items = json.loads(a.json_list)
    except json.JSONDecodeError as e:
        g.die(f'JSON 배열이 아닙니다: {e}')
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        g.die('[{"칸": 값}, …] 꼴이어야 합니다')
    add_items(a.tab, items, '여러 행')


def cmd_add_many(a):
    """여러 행을 한 번에(엑셀 옮기기) — JSONL 한 줄이 한 행 {"칸": 값}. 칸 이름은 탭 머리글과 같아야 한다. 변경기록은 한 줄로 요약."""
    items = [json.loads(l) for l in open(a.jsonl, encoding='utf-8') if l.strip()]
    add_items(a.tab, items, os.path.basename(a.jsonl))


def add_items(tab, items, what):
    class A: pass
    a = A(); a.tab = tab
    head, existing = rows(a.tab)
    if not head:
        g.die(f'탭 「{a.tab}」 이 없습니다')
    bad = sorted({k for d in items for k in d if k not in head})
    if bad:
        g.die(f'없는 칸: {bad} — 「{a.tab}」 칸: ' + ' · '.join(head))
    for d in items:
        for k in ('등록일', '수정일'):
            if k in head and not d.get(k):
                d[k] = g.today_kst()
    stamp_ids(tab, head, items, existing)
    body = [[to_cell(h, d.get(h, '')) for h in head] for d in items]
    r = g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q(a.tab, "A1")}:append',
               params={'valueInputOption': 'RAW', 'insertDataOption': 'OVERWRITE'}, body={'values': body})
    rng = r['updates']['updatedRange'].split('!')[1]
    if len(items) <= 5:
        log_change(a.tab, rng, '추가 ' + ' / '.join(', '.join(f'{k}={show(to_cell(k, v))}' for k, v in d.items() if str(v) != '') for d in items))
    else:
        log_change(a.tab, rng, f'한꺼번에 추가 {len(items)}행 ({what})')
    print(f'「{a.tab}」 {rng} 에 {len(items)}행 추가했습니다.')


def cmd_update(a):
    d = parse_obj(a.json_obj)
    head, rs = rows(a.tab)
    cur = dict(rs).get(a.row)
    if cur is None:
        g.die(f'「{a.tab}」 {a.row}행이 비어 있거나 없습니다')
    bad = [k for k in d if k not in head]
    if bad:
        g.die(f'없는 칸: {bad} — 「{a.tab}」 칸: ' + ' · '.join(head))
    if '수정일' in head and '수정일' not in d:
        d['수정일'] = g.today_kst()
    data, diff = [], []
    for k, v in d.items():
        c = head.index(k)
        nv = to_cell(k, v)
        data.append({'range': f"'{a.tab}'!{g.col(c)}{a.row}", 'values': [[nv]]})
        if k != '수정일':
            diff.append(f'{k}: {show(cur.get(k, "")) or "(빈칸)"} → {show(nv) or "(빈칸)"}')
    g.call('POST', f'{g.SHEETS}/{sid()}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})
    log_change(a.tab, a.row, '수정: ' + '; '.join(diff))
    print(f'「{a.tab}」 {a.row}행을 고쳤습니다: ' + '; '.join(diff))


def update_issue(row, d, head=None, log=True):
    """이슈 한 행의 칸을 고친다(link.py 가 개발 상태 · change 를 맞출 때) — 있는 칸만, 변경기록에 한 줄."""
    head = head or rows('이슈')[0]
    bad = [k for k in d if k not in head]
    if bad:
        g.die(f'없는 칸: {bad} — 「이슈」 칸: ' + ' · '.join(head))
    data = [{'range': f"'이슈'!{g.col(head.index(k))}{row}", 'values': [[to_cell(k, v)]]} for k, v in d.items()]
    g.call('POST', f'{g.SHEETS}/{sid()}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})
    if log:
        log_change('이슈', row, '수정: ' + '; '.join(f'{k} → {show(v)}' for k, v in d.items()))


def format_tabs(sheet_id, ids, tabs):
    """머리글 굵게 · 금액 칸 쉼표 · 긴 글 칸 넓게 · 단계 고르기."""
    reqs = []
    for t in tabs:
        h, sh = g.TABS[t], ids[t]
        reqs.append({'repeatCell': {'range': {'sheetId': sh, 'startRowIndex': 0, 'endRowIndex': 1},
                                    'cell': {'userEnteredFormat': {'textFormat': {'bold': True}, 'backgroundColor': {'red': 0.91, 'green': 0.94, 'blue': 0.99}}},
                                    'fields': 'userEnteredFormat(textFormat,backgroundColor)'}})
        for j, name in enumerate(h):
            if NUM_COLS.search(name) and '%' not in name:
                reqs.append({'repeatCell': {'range': {'sheetId': sh, 'startRowIndex': 1, 'startColumnIndex': j, 'endColumnIndex': j + 1},
                                            'cell': {'userEnteredFormat': {'numberFormat': {'type': 'NUMBER', 'pattern': '#,##0'}}},
                                            'fields': 'userEnteredFormat.numberFormat'}})
            wide = name in g.WIDE
            reqs.append({'updateDimensionProperties': {'range': {'sheetId': sh, 'dimension': 'COLUMNS', 'startIndex': j, 'endIndex': j + 1},
                                                       'properties': {'pixelSize': 360 if wide else 110}, 'fields': 'pixelSize'}})
            if wide:
                reqs.append({'repeatCell': {'range': {'sheetId': sh, 'startRowIndex': 1, 'startColumnIndex': j, 'endColumnIndex': j + 1},
                                            'cell': {'userEnteredFormat': {'wrapStrategy': 'WRAP', 'verticalAlignment': 'TOP'}},
                                            'fields': 'userEnteredFormat(wrapStrategy,verticalAlignment)'}})
        if '단계' in h and t != '단계':  # (단계표 탭 자체는 회사가 새 단계를 적는 곳 — 고르기 목록을 걸지 않음)
            j = h.index('단계')
            reqs.append({'setDataValidation': {'range': {'sheetId': sh, 'startRowIndex': 1, 'startColumnIndex': j, 'endColumnIndex': j + 1},
                                               'rule': {'condition': {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': x} for x in g.STAGES]},
                                                        'strict': False, 'showCustomUi': True}}})
    if reqs:
        g.call('POST', f'{g.SHEETS}/{sheet_id}:batchUpdate', body={'requests': reqs})


def stage_table():
    """「단계」 탭(회사마다 바꾸는 단계표) → [{순서, 단계, 구분, 확률(%), 넘어갈 때 만들 문서, 스킬, 설명}] 순서대로. 탭이 비면 기본값."""
    try:
        _, rs = rows('단계')
    except SystemExit:
        rs = []
    out = [r for _, r in rs if str(r.get('단계', '')).strip()]
    if not out:
        out = [dict(zip(g.TABS['단계'], r)) for r in g.STAGE_TABLE]
    return sorted(out, key=lambda r: float(r.get('순서') or 0))


def ensure_stages(sheet_id, ids):
    """「단계」 탭이 비었으면 기본 단계표를 넣고, 영업기회 「단계」 칸 고르기 목록을 단계표에 맞춘다. 예전 단계 이름은 새 이름으로."""
    notes = []
    v = values('단계', 'A2:A')
    if not any(r and str(r[0]).strip() for r in v):
        g.call('PUT', f'{g.SHEETS}/{sheet_id}/values/{g.q("단계", "A2")}', params={'valueInputOption': 'RAW'}, body={'values': g.STAGE_TABLE})
        notes.append('단계표 기본값')
    names = [r['단계'] for r in stage_table()]
    head, rs = rows('영업기회')
    if '단계' in head:
        j = head.index('단계')
        old = [(i, r['단계']) for i, r in rs if r.get('단계') in g.OLD_STAGES]
        if old:
            g.call('POST', f'{g.SHEETS}/{sheet_id}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': [
                {'range': f"'영업기회'!{g.col(j)}{i}", 'values': [[g.OLD_STAGES[st]]]} for i, st in old]})
            log_change('영업기회', f'{len(old)}행', '단계 이름 바꿈(새 단계표): ' + ', '.join(f'{a}→{b}' for a, b in g.OLD_STAGES.items()))
            notes.append(f'단계 이름 {len(old)}건 바꿈')
        g.call('POST', f'{g.SHEETS}/{sheet_id}:batchUpdate', body={'requests': [{'setDataValidation': {
            'range': {'sheetId': ids['영업기회'], 'startRowIndex': 1, 'startColumnIndex': j, 'endColumnIndex': j + 1},
            'rule': {'condition': {'type': 'ONE_OF_LIST', 'values': [{'userEnteredValue': x} for x in names]}, 'strict': False, 'showCustomUi': True}}}]})
    return notes


def setting(key, value=None):
    """「설정」 탭의 항목 하나 읽기(값 없이) · 쓰기."""
    head, rs = rows('설정')
    for i, r in rs:
        if r.get('항목') == key:
            if value is None:
                return r.get('값')
            g.call('PUT', f'{g.SHEETS}/{sid()}/values/{g.q("설정", f"B{i}")}', params={'valueInputOption': 'RAW'}, body={'values': [[value]]})
            return value
    if value is None:
        return None
    g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q("설정", "A1")}:append', params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'},
           body={'values': [[key, value]]})
    return value


FOLDERS = {'회의록 폴더': '영업 회의록', '음성 폴더': '영업 음성'}


def ensure_folder(key='회의록 폴더'):
    """드라이브 폴더 — 「영업 회의록」(웹페이지가 회의 녹음을 올림) · 「영업 음성」(폴링 에이전트가 답 음성을 올림). 설정 탭에 ID."""
    fid = setting(key)
    if fid:
        return fid
    f = g.call('POST', 'https://www.googleapis.com/drive/v3/files', body={'name': FOLDERS[key], 'mimeType': 'application/vnd.google-apps.folder'})
    setting(key, f['id'])
    if not setting('에이전트 계정'):
        me = g.call('GET', 'https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'})['user']['emailAddress']
        setting('에이전트 계정', me)
    return f['id']


def migrate(sheet_id):
    """시트를 지금 형식으로 — 없는 탭은 만들고, 머리글이 모자라면 뒤에 칸을 더한다(있는 칸 · 데이터는 건드리지 않음)."""
    meta = g.call('GET', f'{g.SHEETS}/{sheet_id}', params={'fields': 'sheets.properties(title,sheetId,gridProperties.columnCount)'})
    ids = {x['properties']['title']: x['properties']['sheetId'] for x in meta['sheets']}
    cols = {x['properties']['title']: x['properties'].get('gridProperties', {}).get('columnCount', 26) for x in meta['sheets']}
    widen = [{'appendDimension': {'sheetId': ids[t], 'dimension': 'COLUMNS', 'length': len(g.TABS[t]) - cols[t]}}
             for t in g.TABS if t in ids and cols[t] < len(g.TABS[t])]
    if widen:  # (머리글이 늘었는데 탭의 칸 수가 모자라면 먼저 칸을 늘린다)
        g.call('POST', f'{g.SHEETS}/{sheet_id}:batchUpdate', body={'requests': widen})
    new = [t for t in g.TABS if t not in ids]
    if new:
        r = g.call('POST', f'{g.SHEETS}/{sheet_id}:batchUpdate', body={'requests': [
            {'addSheet': {'properties': {'title': t, 'gridProperties': {'frozenRowCount': 1, 'columnCount': max(len(g.TABS[t]), 8)}}}} for t in new]})
        for rep in r['replies']:
            p = rep['addSheet']['properties']
            ids[p['title']] = p['sheetId']
    data, grown = [], []
    # 머리글은 한 번에 읽는다(탭마다 따로 읽으면 분당 읽기 한도에 걸림)
    vr = g.call('GET', f'{g.SHEETS}/{sheet_id}/values:batchGet', params={'ranges': [f"'{t}'!A1:Z1" for t in g.TABS], 'valueRenderOption': 'UNFORMATTED_VALUE'})
    heads = {t: [str(x).strip() for x in ((r.get('values') or [[]])[0])] for t, r in zip(g.TABS, vr.get('valueRanges', []))}
    for t, h in g.TABS.items():
        cur = heads.get(t, [])
        if cur == h[:len(cur)] and len(cur) < len(h):
            data.append({'range': f"'{t}'!{g.col(len(cur))}1", 'values': [h[len(cur):]]})
            grown.append(f'{t}(+{", ".join(h[len(cur):])})')
        elif cur and cur != h[:len(cur)]:
            print(f'주의: 「{t}」 머리글이 형식과 다릅니다 — 손대지 않았습니다: {cur}')
    if data:
        g.call('POST', f'{g.SHEETS}/{sheet_id}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})
    format_tabs(sheet_id, ids, [t for t in g.TABS if t in new or any(x.startswith(t + '(') for x in grown)])
    fid = all(ensure_folder(k) for k in FOLDERS)
    st = ensure_stages(sheet_id, ids)
    print('형식 맞춤: ' + ('새 탭 ' + ', '.join(new) if new else '새 탭 없음') + (' · 칸 추가 ' + ', '.join(grown) if grown else '') + f' · 드라이브 폴더(회의록 · 음성) {"있음" if fid else "없음"}' + (' · ' + ', '.join(st) if st else ''))


def cmd_init(a):
    if os.path.exists(g.CONFIG) and json.load(open(g.CONFIG, encoding='utf-8')).get('sheet_id') and not a.force:
        g.die('설정 파일이 이미 있습니다(시트가 있음). 형식만 맞추려면 migrate, 새로 만들려면 --force')
    sheets = [{'properties': {'title': t, 'gridProperties': {'frozenRowCount': 1, 'columnCount': max(len(h), 8)}}} for t, h in g.TABS.items()]
    s = g.call('POST', g.SHEETS, body={'properties': {'title': a.title, 'locale': 'ko_KR', 'timeZone': 'Asia/Seoul'}, 'sheets': sheets})
    sheet_id = s['spreadsheetId']
    ids = {x['properties']['title']: x['properties']['sheetId'] for x in s['sheets']}
    cfg = json.load(open(g.CONFIG, encoding='utf-8')) if os.path.exists(g.CONFIG) else {}
    cfg.update({'sheet_id': sheet_id, 'url': s['spreadsheetUrl'], 'sheet_title': a.title})
    json.dump(cfg, open(g.CONFIG, 'w'), ensure_ascii=False, indent=1)
    g.call('POST', f'{g.SHEETS}/{sheet_id}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': [
        {'range': f"'{t}'!A1", 'values': [h]} for t, h in g.TABS.items()]})
    format_tabs(sheet_id, ids, list(g.TABS))
    for k in FOLDERS:
        ensure_folder(k)
    ensure_stages(sheet_id, ids)
    print('새 시트를 만들었습니다:', s['spreadsheetUrl'])
    if a.seed:
        import seed
        seed.fill(sheet_id)


def cmd_share(a):
    """팀원 한 명에게 시트 · 회의록 폴더 편집 권한, 음성 폴더 보기 권한(알림 메일 없음)."""
    for fid, what in ((sid(), '시트'), (setting('회의록 폴더'), '회의록 폴더'), (setting('음성 폴더'), '음성 폴더')):
        if fid:
            g.call('POST', f'https://www.googleapis.com/drive/v3/files/{fid}/permissions', params={'sendNotificationEmail': 'false'},
                   body={'type': 'user', 'role': 'reader' if what == '음성 폴더' else 'writer', 'emailAddress': a.email})
            print(f'{what}: {a.email} 편집 권한')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='구글 시트 읽기 · 쓰기')
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('tabs')
    p = sp.add_parser('read'); p.add_argument('tab'); p.add_argument('--find'); p.add_argument('--where', action='append')
    p.add_argument('--limit', type=int, default=0); p.add_argument('--json', action='store_true')
    p = sp.add_parser('add'); p.add_argument('tab'); p.add_argument('json_obj')
    p = sp.add_parser('add-many'); p.add_argument('tab'); p.add_argument('jsonl')
    p = sp.add_parser('add-rows'); p.add_argument('tab'); p.add_argument('json_list')
    p = sp.add_parser('update'); p.add_argument('tab'); p.add_argument('row', type=int); p.add_argument('json_obj')
    p = sp.add_parser('init'); p.add_argument('--title', default='영업 관리'); p.add_argument('--seed', action='store_true'); p.add_argument('--force', action='store_true')
    sp.add_parser('migrate')
    p = sp.add_parser('share'); p.add_argument('email')
    a = ap.parse_args()
    {'tabs': cmd_tabs, 'read': cmd_read, 'add': cmd_add, 'add-many': cmd_add_many, 'add-rows': cmd_add_rows, 'update': cmd_update, 'init': cmd_init,
     'migrate': lambda a: migrate(sid()), 'share': cmd_share}[a.cmd](a)
