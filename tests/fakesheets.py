"""구글 시트 가짜 — g.call 을 갈아 끼워 tools/sheet.py · ids.py · link.py 를 네트워크 없이 시험한다.

시트 여러 개(영업 시트 · 공장 시트)를 한 번에 둔다. 고객은 지어낸 이름(가나정밀 · 하늘식품 …)만 쓴다. 실제 시트 · 토큰에 닿지 않는다.
"""
import json, os, re, sys, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import g

NEW_COLS = {'고객 ID', '영업기회 ID', '이슈 ID', 'change', '개발 상태'}


def legacy_head(tab):
    """ID 칸이 생기기 전 머리글(예전 시트)."""
    return [h for h in g.TABS[tab] if h not in NEW_COLS and not (h == '고객 ID' or h == '이슈 ID')]


def col_index(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


class FakeGoogle:
    def __init__(self):
        self.books = {}      # 시트 ID → {탭: [[칸…]…]} (0행 = 머리글)
        self.log = []        # (method, kind, sid, tab)
        self.fail_writes_to = set()

    def book(self, sid, tabs=None, legacy=False):
        b = self.books.setdefault(sid, {})
        for t in (tabs or g.TABS):
            b.setdefault(t, [legacy_head(t) if legacy else list(g.TABS[t])])
        return b

    # ---- g.call 대역
    def __call__(self, method, url, body=None, params=None, raw=None, headers=None, tries=5):
        if params:
            url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params, doseq=True)
        base, _, qs = url.partition('?')
        params = dict(urllib.parse.parse_qsl(qs))
        path = base[len(g.SHEETS) + 1:] if base.startswith(g.SHEETS) else base
        sid, _, rest = path.partition('/')
        if sid.endswith(':batchUpdate'):
            for r in (body or {}).get('requests', []):
                if 'addSheet' in r:
                    self.books.setdefault(sid[:-len(':batchUpdate')], {}).setdefault(r['addSheet']['properties']['title'], [[]])
            return {}
        if sid not in self.books:
            g.die(f'(가짜) 모르는 시트 {sid}')
        b = self.books[sid]
        if rest == '' and method == 'GET':
            return {'sheets': [{'properties': {'title': t, 'sheetId': i, 'gridProperties': {'columnCount': max(len(r) for r in rows)}}}
                               for i, (t, rows) in enumerate(b.items())]}
        if rest == 'values:batchUpdate':
            for d in body['data']:
                self._put(sid, d['range'], d['values'])
            return {}
        m = re.match(r'values/(.+?)(:append)?$', rest)
        if not m:
            raise AssertionError(f'(가짜) 모르는 호출 {method} {url}')
        rng = urllib.parse.unquote(m.group(1))
        tab, _, cell = rng.partition('!')
        tab = tab.strip("'")
        if m.group(2):
            self.log.append(('append', sid, tab))
            if (sid, tab) in self.fail_writes_to:
                g.die('(가짜) 쓰기 거절')
            rows = b.setdefault(tab, [[]])
            first = len(rows) + 1
            for v in body['values']:
                rows.append(list(v))
            n = len(rows)
            return {'updates': {'updatedRange': f"'{tab}'!A{first}:{g.col(len(rows[-1]) - 1)}{n}"}}
        if method == 'PUT':
            self._put(sid, rng, body['values'])
            return {}
        if tab not in b:
            g.die(f'(가짜) 탭 없음 {tab}')
        return {'values': [list(r) for r in b[tab]]}

    def _put(self, sid, rng, values):
        self.log.append(('put', sid, rng))
        tab, _, cell = rng.partition('!')
        tab = tab.strip("'")
        mm = re.match(r'([A-Z]+)(\d+)', cell)
        c0, r0 = col_index(mm.group(1)), int(mm.group(2)) - 1
        rows = self.books[sid].setdefault(tab, [[]])
        for dr, vals in enumerate(values):
            while len(rows) <= r0 + dr:
                rows.append([])
            row = rows[r0 + dr]
            while len(row) < c0 + len(vals):
                row.append('')
            for dc, v in enumerate(vals):
                row[c0 + dc] = v

    # ---- 편의
    def add(self, sid, tab, d):
        head = self.books[sid][tab][0]
        self.books[sid][tab].append([d.get(h, '') for h in head])

    def table(self, sid, tab):
        rows = self.books[sid][tab]
        return [dict(zip(rows[0], r + [''] * (len(rows[0]) - len(r)))) for r in rows[1:]]

    def install(self, config=None, asker=('영업B', 'sales-b@example.com')):
        self._saved = (g.call, g.config, g.asker)
        g.call = self
        g.config = lambda: dict(config or {'sheet_id': 'SALES'})
        g.asker = lambda: asker
        return self

    def uninstall(self):
        g.call, g.config, g.asker = self._saved
