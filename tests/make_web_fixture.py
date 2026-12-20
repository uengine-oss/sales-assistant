"""웹페이지 화면 시험용 시트 내용(JSON) — 지어낸 회사 · 사람만. 가짜 구글에서 ID 이전 · 개발로 보내기 · 반영 알림까지 거친 모습을 만든다.

    python3 tests/make_web_fixture.py <나갈 파일.json>
"""
import io, json, os, sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakesheets import FakeGoogle, g
from fixture import sales_book
import ids, link, sheet
from test_link import factory_book, CFG, A


def build():
    fg = factory_book(sales_book(FakeGoogle(), legacy=False)).install(config=CFG)
    try:
        with redirect_stdout(io.StringIO()):
            ids.migrate('SALES', apply=True)
            sheet.update_issue(2, {'영업기회 ID': 'OP-0001'})
            fg.add('SALES', '설정', {'항목': '공장 연결', '값': '켬'})
            fg.add('SALES', '설정', {'항목': '회의록 폴더', '값': 'FAKEFOLDER'})
            for r in g.STAGE_TABLE:
                fg.add('SALES', '단계', dict(zip(g.TABS['단계'], r)))
            # IS-0001: 개발 요청 → 반영 · IS-0002: 개발 중 · 새 이슈 하나는 아직 안 보냄
            link.cmd_send(A(issue='IS-0001', text='모바일 브라우저에서 문서가 열리지 않는다. 열리도록 고쳐 달라.'))
            link.cmd_send(A(issue='IS-0002', text='감사 기록을 내려받을 수 있게 해 달라.'))
            sheet.add_items('이슈', [{'고객명': '가나정밀', '이슈': '보고서 인쇄 글꼴이 깨져요', '구분': '불만', '담당': '영업B', '상태': '열림'}], 't')
            fg.books['FACT']['연결'] += [
                ['IS-0001', 'CU-0001', 'OP-0001', 'lite/mobile-doc-open', '모바일에서 문서 열람', '종료', '반영됨', '2026-12-20T13:05:00+09:00', '', '2026-12-20T13:05:00+09:00'],
                ['IS-0002', 'CU-0002', '', 'board/audit-export', '감사 기록 내려받기', '구현 중', '진행 중', '', '', '2026-12-20T12:00:00+09:00']]
            link.sync()
        return {t: rows for t, rows in fg.books['SALES'].items()}
    finally:
        fg.uninstall()


if __name__ == '__main__':
    json.dump(build(), open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False)
