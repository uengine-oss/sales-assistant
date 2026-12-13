"""가져올 엑셀 · CSV 들여다보기 — 시트(탭)마다 머리글 후보 · 앞쪽 행 · 행 수. 옮기기 전에 칸을 맞춰 보려고 쓴다.
    .venv/bin/python tools/peek.py <파일.xlsx|.csv> [--rows 8] [--sheet 이름] [--jsonl 출력.jsonl --header-row N]
--jsonl 을 주면 그 시트를 머리글(N행) 기준 {"머리글": 값} 줄들로 뽑는다(날짜는 YYYY-MM-DD) — 칸 맞추기는 그다음 Claude 가 한다.
"""
import argparse, csv, datetime as dt, json, os, sys


def cell(v):
    if isinstance(v, dt.datetime):
        return v.strftime('%Y-%m-%d') if not (v.hour or v.minute) else v.strftime('%Y-%m-%d %H:%M')
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return '' if v is None else v


def sheets(path):
    if path.lower().endswith('.csv'):
        with open(path, encoding='utf-8-sig') as f:
            yield os.path.basename(path), [list(r) for r in csv.reader(f)]
        return
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    for ws in wb.worksheets:
        yield ws.title, [[cell(c) for c in r] for r in ws.iter_rows(values_only=True)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file'); ap.add_argument('--rows', type=int, default=8); ap.add_argument('--sheet')
    ap.add_argument('--jsonl'); ap.add_argument('--header-row', type=int, default=1)
    a = ap.parse_args()
    for name, rows in sheets(a.file):
        if a.sheet and name != a.sheet:
            continue
        rows = [r for r in rows if any(str(c).strip() for c in r)]
        if a.jsonl:
            head = [str(h).strip() for h in rows[a.header_row - 1]]
            with open(a.jsonl, 'w', encoding='utf-8') as f:
                for r in rows[a.header_row:]:
                    f.write(json.dumps({h: cell(v) for h, v in zip(head, r) if h and str(v).strip() != ''}, ensure_ascii=False) + '\n')
            print(f'「{name}」 {len(rows) - a.header_row}행 → {a.jsonl}')
            return
        print(f'■ 시트 「{name}」 — 내용 있는 행 {len(rows)}개')
        for i, r in enumerate(rows[:a.rows], start=1):
            while r and str(r[-1]).strip() == '':
                r = r[:-1]
            print(f'  {i}: ' + ' | '.join(str(c) for c in r))
        print()


if __name__ == '__main__':
    main()
