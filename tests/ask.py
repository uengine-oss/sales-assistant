"""시험용 — 웹페이지가 하듯 「질문」 탭에 한 줄을 넣는다(변경기록 없이).
    python3 tests/ask.py "질문" [--name 장진영] [--attach <드라이브 링크>]
"""
import argparse, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import g
from sheet import sid
ap = argparse.ArgumentParser(); ap.add_argument('text'); ap.add_argument('--name', default='김도윤'); ap.add_argument('--email', default=''); ap.add_argument('--attach', default='')
a = ap.parse_args()
r = g.call('POST', f'{g.SHEETS}/{sid()}/values/{g.q("질문", "A1")}:append', params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'},
           body={'values': [[g.now_kst(), a.name, a.text, '', '', '', a.email, a.attach]]})
print(r['updates']['updatedRange'])
