"""영업현황 숫자 — 모델이 암산하지 않게 코드가 시트에서 바로 계산한다.

    python3 tools/report.py pipeline [--owner 김도윤] [--from 2027-01 --to 2027-06]   # 단계별 · 담당별 건수 · 금액 · 확률 반영 금액
    python3 tools/report.py customer 한결                                            # 고객 한 곳의 모든 것(고객 · 영업기회 · 활동 · 계약 · 지원)
    python3 tools/report.py due [--days 45]                                          # 다가오는 일: 무상 종료 · 수금 · 계약 예정 · 할 일
    python3 tools/report.py recent [--days 7] [--owner 김도윤]                        # 최근 영업활동
"""
import argparse, datetime as dt, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g
from sheet import rows, norm, show, stage_table

_T = None


def stages():
    global _T
    _T = _T or stage_table()
    return _T


def open_stages():
    """아직 수주 전인 단계(단계표의 구분 「영업」) — 파이프라인 합계에 들어가는 단계."""
    return [r['단계'] for r in stages() if r.get('구분') == '영업']


def num(v):
    try:
        return float(str(v).replace(',', '')) if str(v).strip() != '' else 0.0
    except ValueError:
        return 0.0


def won(x):
    x = int(round(x))
    s = f'{x:,}원'
    if x >= 100000000:
        s += f'(약 {x / 100000000:.2f}억)'.replace('.00억', '억')
    return s


def pipeline(a):
    _, rs = rows('영업기회')
    rs = [r for _, r in rs]
    if a.owner:
        rs = [r for r in rs if norm(r.get('담당 영업')) == norm(a.owner)]
    if a.frm or a.to:
        rs = [r for r in rs if (not a.frm or str(r.get('예상 계약월', '')) >= a.frm) and (not a.to or str(r.get('예상 계약월', '')) <= a.to)]
    title = '영업기회' + (f' — {a.owner}' if a.owner else '') + (f' — 예상 계약월 {a.frm or "…"} ~ {a.to or "…"}' if a.frm or a.to else '')
    print(f'{title} (기준 {g.today_kst()}, 시트 「영업기회」 {len(rs)}건)')
    print('\n[단계별]')
    for st in [r['단계'] for r in stages()]:
        x = [r for r in rs if r.get('단계') == st]
        if x:
            amt = sum(num(r.get('금액(원)')) for r in x)
            wtd = sum(num(r.get('금액(원)')) * num(r.get('확률(%)')) / 100 for r in x)
            print(f'- {st}: {len(x)}건 · 금액 {won(amt)} · 확률 반영 {won(wtd)}')
    OPEN = open_stages()
    op = [r for r in rs if r.get('단계') in OPEN]
    print(f'\n[진행 중({"·".join(OPEN)}) 합계] {len(op)}건 · 금액 {won(sum(num(r.get("금액(원)")) for r in op))} · 확률 반영 {won(sum(num(r.get("금액(원)")) * num(r.get("확률(%)")) / 100 for r in op))}')
    print('\n[담당 영업별 — 진행 중]')
    owners = sorted({r.get('담당 영업', '') for r in op})
    for o in owners:
        x = [r for r in op if r.get('담당 영업', '') == o]
        print(f'- {o or "(담당 없음)"}: {len(x)}건 · 금액 {won(sum(num(r.get("금액(원)")) for r in x))} · 확률 반영 {won(sum(num(r.get("금액(원)")) * num(r.get("확률(%)")) / 100 for r in x))}')
    print('\n[진행 중 건]')
    for r in sorted(op, key=lambda r: -num(r.get('금액(원)'))):
        print(f'- {r.get("고객명")} · {r.get("건명")} · {r.get("단계")} {show(r.get("확률(%)"))}% · {won(num(r.get("금액(원)")))} · 예상 {r.get("예상 계약월")} · {r.get("담당 영업")} · 다음: {r.get("다음 할 일")}')


def customer(a):
    f = norm(a.name)
    _, cs = rows('고객')
    names = sorted({r['고객명'] for _, r in cs if f in norm(r.get('고객명'))})
    if not names:
        print(f'「고객」 탭에 「{a.name}」 이(가) 들어간 고객이 없습니다.')
        others = set()
        for t in ('영업기회', '계약', '영업활동', '지원이력'):
            others |= {r.get('고객명') for _, r in rows(t)[1] if f in norm(r.get('고객명'))}
        if others:
            print('다른 탭에는 있습니다: ' + ', '.join(sorted(others)))
        return
    for n in names:
        print(f'■ {n}')
        for t in ('고객', '영업기회', '계약', '영업활동', '지원이력'):
            x = [(i, r) for i, r in rows(t)[1] if norm(r.get('고객명')) == norm(n)]
            print(f'\n[{t}] {len(x)}건')
            for i, r in x:
                print(f'  (행 {i}) ' + ' | '.join(f'{k}={show(v)}' for k, v in r.items() if k != '고객명' and str(v).strip() != ''))
        print()


def parse_date(s):
    s = str(s).strip()[:10]
    for f in ('%Y-%m-%d', '%Y.%m.%d', '%Y/%m/%d'):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def due(a):
    today = dt.date.fromisoformat(g.today_kst())
    end = today + dt.timedelta(days=a.days)
    print(f'다가오는 일 — {today} ~ {end} ({a.days}일)')
    _, cs = rows('계약')
    print('\n[무상 유지보수 종료(유상 전환 협의)]')
    n = 0
    for i, r in cs:
        d = parse_date(r.get('무상 종료일'))
        if d and today <= d <= end:
            n += 1
            print(f'- {d} ({(d - today).days}일 남음) {r.get("고객명")} · {r.get("계약명")} · 유지보수 {won(num(r.get("유지보수 금액(원/년)")))}/년 (계약 행 {i})')
    print('  없음' if not n else '', end='')
    print('\n[수금 예정]')
    n = 0
    for i, r in sorted(cs, key=lambda x: str(parse_date(x[1].get('다음 수금일')) or '')):
        d = parse_date(r.get('다음 수금일'))
        if d and d <= end:
            n += 1
            late = ' ← 지남' if d < today else ''
            print(f'- {d}{late} {r.get("고객명")} · {r.get("계약명")} · {r.get("청구 주기")} 청구 · 유지보수 {won(num(r.get("유지보수 금액(원/년)")))}/년 (계약 행 {i})')
    print('  없음' if not n else '', end='')
    try:
        _, bs = rows('수금')
    except SystemExit:
        bs = []
    print('\n[수금 회차(계약금 · 중도금 · 잔금) — 아직 수금 안 됨]')
    n = 0
    for i, r in sorted(bs, key=lambda x: str(x[1].get('청구 예정일') or '')):
        d = parse_date(r.get('청구 예정일'))
        if r.get('상태') != '수금 완료' and d and d <= end:
            n += 1
            print(f'- {d}{" ← 지남" if d < today else ""} {r.get("고객명")} · {r.get("건명")} · {r.get("회차")} {won(num(r.get("금액(원)")))} · {r.get("상태")} (수금 행 {i})')
    print('  없음' if not n else '', end='')
    _, os_ = rows('영업기회')
    m1, m2 = today.strftime('%Y-%m'), end.strftime('%Y-%m')
    print(f'\n[계약 예정({m1} ~ {m2}) 진행 중 영업기회]')
    n = 0
    OPEN = open_stages()
    for i, r in os_:
        if r.get('단계') in OPEN and m1 <= str(r.get('예상 계약월', '')) <= m2:
            n += 1
            print(f'- {r.get("예상 계약월")} {r.get("고객명")} · {r.get("건명")} · {r.get("단계")} · {won(num(r.get("금액(원)")))} · {r.get("담당 영업")} · 다음: {r.get("다음 할 일")}')
    print('  없음' if not n else '')


def recent(a):
    today = dt.date.fromisoformat(g.today_kst())
    since = today - dt.timedelta(days=a.days)
    _, rs = rows('영업활동')
    x = [r for _, r in rs if (parse_date(r.get('날짜')) or dt.date.min) >= since and (not a.owner or norm(r.get('담당 영업')) == norm(a.owner))]
    print(f'최근 {a.days}일 영업활동({since} ~ {today}) {len(x)}건' + (f' — {a.owner}' if a.owner else ''))
    for r in sorted(x, key=lambda r: str(r.get('날짜'))):
        print(f'- {r.get("날짜")} {r.get("고객명")} · {r.get("담당 영업")} · {r.get("유형")}: {r.get("내용")} → 다음: {r.get("다음 할 일")}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('pipeline'); p.add_argument('--owner'); p.add_argument('--from', dest='frm'); p.add_argument('--to')
    p = sp.add_parser('customer'); p.add_argument('name')
    p = sp.add_parser('due'); p.add_argument('--days', type=int, default=45)
    p = sp.add_parser('recent'); p.add_argument('--days', type=int, default=7); p.add_argument('--owner')
    a = ap.parse_args()
    {'pipeline': pipeline, 'customer': customer, 'due': due, 'recent': recent}[a.cmd](a)
