"""소프트웨어 공장 연결 — 「개발로 보내기」(send) · 「반영 알림」(sync). 시트 둘(영업 · 공장)은 가짜 구글. 실제 시트에 닿지 않는다."""
import io, json, os, sys, unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakesheets import FakeGoogle, g
from fixture import sales_book
import ids, link, sheet

CFG = {'sheet_id': 'SALES', 'factory_sheet_id': 'FACT'}


def factory_book(fg):
    b = fg.books.setdefault('FACT', {})
    b['영업 받은 사건'] = [['시각', '누가', 'key', '종류', '글', '처리 시각', '처리 결과']]
    b['연결'] = [list(link.LINKS_HEAD)]
    return fg


def A(**k):
    class X: pass
    x = X()
    x.again = False; x.dry_run = False; x.kind = '개발'; x.text = None
    for a, b in k.items():
        setattr(x, a, b)
    return x


class Base(unittest.TestCase):
    def setUp(self):
        self.fg = factory_book(sales_book(FakeGoogle(), legacy=False)).install(config=CFG)
        with redirect_stdout(io.StringIO()):
            ids.migrate('SALES', apply=True)

    def tearDown(self):
        self.fg.uninstall()

    def issue(self, iid):
        return [i for i in self.fg.table('SALES', '이슈') if i['이슈 ID'] == iid][0]

    def send(self, **k):
        with redirect_stdout(io.StringIO()) as buf:
            link.cmd_send(A(**k))
        return buf.getvalue()


class SendTest(Base):
    def test_send_writes_propose_row_with_link_block(self):
        self.send(issue='IS-0001', text='모바일 브라우저에서 문서 열람이 되지 않는다. 열리도록 고쳐 달라.')
        ev = self.fg.books['FACT']['영업 받은 사건']
        self.assertEqual(len(ev), 2)
        at, who, key, kind, text = ev[1][:5]
        self.assertEqual((who, key, kind), ('sales-b@example.com', 'auto', 'propose'))
        self.assertTrue(at.endswith('+09:00'))
        self.assertTrue(text.startswith('review=none\n\n'))
        self.assertTrue(text.endswith('\n\n연결:\n- 고객=CU-0001 이슈=IS-0001 유형=개발'))      # 이 이슈에는 영업기회 ID 가 없음
        self.assertNotIn('가나정밀', json.dumps(ev, ensure_ascii=False))                       # 고객 이름은 한 글자도 안 나감
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '개발 요청됨')

    def test_kind_demo_and_opportunity_id(self):
        sheet.update_issue(2, {'영업기회 ID': 'OP-0001'})
        self.send(issue='IS-0001', text='제안 데모를 준비해 달라', kind='데모')
        self.assertTrue(self.fg.books['FACT']['영업 받은 사건'][1][4].endswith('연결:\n- 고객=CU-0001 이슈=IS-0001 영업기회=OP-0001 유형=데모'))

    def test_refuses_customer_name_in_text(self):
        with self.assertRaises(SystemExit):
            with redirect_stdout(io.StringIO()):
                link.cmd_send(A(issue='IS-0001', text='가나 정밀 쪽에서 요청했어요'))      # 빈칸이 달라도 같은 글자
        self.assertEqual(len(self.fg.books['FACT']['영업 받은 사건']), 1)           # 아무것도 안 나감
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '')

    def test_refuses_without_sender_mail_or_second_send_or_factory(self):
        self.fg.uninstall(); self.fg.install(config=CFG, asker=('영업B', ''))
        with self.assertRaises(SystemExit):
            link.cmd_send(A(issue='IS-0001', text='글'))
        self.fg.uninstall(); self.fg.install(config=CFG)
        self.send(issue='IS-0001', text='글')
        with self.assertRaises(SystemExit):
            link.cmd_send(A(issue='IS-0001', text='글'))                      # 이미 개발 요청됨
        self.send(issue='IS-0001', text='다시', again=True)
        self.assertEqual(len(self.fg.books['FACT']['영업 받은 사건']), 3)
        self.fg.uninstall(); self.fg.install(config={'sheet_id': 'SALES'})      # 연결을 켜지 않은 회사
        with self.assertRaises(SystemExit):
            link.cmd_send(A(issue='IS-0002', text='글'))

    def test_refuses_issue_without_customer_id_and_bad_ids(self):
        with self.assertRaises(SystemExit):
            link.cmd_send(A(issue='IS-0003', text='글'))                      # 이름이 안 맞는 이슈 → 고객 ID 없음
        for bad in ('가나정밀', 'is-1', 'IS-9999'):
            with self.assertRaises(SystemExit):
                link.cmd_send(A(issue=bad, text='글'))
        with self.assertRaises(SystemExit):
            link.cmd_send(A(issue='IS-0001', text='글', kind='아무거나'))

    def test_dry_run_writes_nothing(self):
        self.send(issue='IS-0001', text='글', dry_run=True)
        self.assertEqual(len(self.fg.books['FACT']['영업 받은 사건']), 1)
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '')

    def test_build_propose_shape_matches_factory_contract(self):
        t = link.build_propose('  글  ', {'customer': 'CU-0001', 'issue': 'IS-0002'}, '개발')
        self.assertEqual(t, 'review=none\n\n글\n\n연결:\n- 고객=CU-0001 이슈=IS-0002 유형=개발')


class SyncTest(Base):
    def put_links(self, *rows):
        for r in rows:
            self.fg.books['FACT']['연결'].append(r)

    def row(self, iid, key, state, stage, done=''):
        return [iid, 'CU-0001', '', key, '문서 열람 고치기', stage, state, done, '', '2026-12-20T11:00:00+09:00']

    def sync(self, dry=False):
        buf = io.StringIO()
        with redirect_stdout(buf):
            n = link.sync(dry)
        return n, buf.getvalue()

    def test_in_progress_updates_issue_cells_only(self):
        self.put_links(self.row('IS-0001', 'board/fix-doc', '진행 중', '구현 중'))
        n, _ = self.sync()
        self.assertEqual(n, 0)
        i = self.issue('IS-0001')
        self.assertEqual((i['change'], i['개발 상태'], i['상태']), ('board/fix-doc', '개발 중', '열림'))
        self.assertEqual([q for q in self.fg.table('SALES', '질문')], [])

    def test_done_writes_notice_support_history_and_is_idempotent(self):
        self.put_links(self.row('IS-0001', 'board/fix-doc', '반영됨', '종료', '2026-12-20T13:05:00+09:00'))
        n, _ = self.sync()
        self.assertEqual(n, 1)
        q = self.fg.table('SALES', '질문')
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]['질문'], '[반영] IS-0001 · board/fix-doc · 2026-12-20 13:05 · 문서 열람 고치기')
        self.assertEqual((q[0]['질문자'], q[0]['상태']), ('공장 연결', '완료'))
        self.assertIn('고객 안내 초안', q[0]['답변'])
        self.assertIn('보내기는 담당자가 합니다', q[0]['답변'])           # 자동 발송은 없다
        h = self.fg.table('SALES', '지원이력')[-1]
        self.assertEqual((h['이슈 ID'], h['고객 ID']), ('IS-0001', 'CU-0001'))
        self.assertIn('[반영] board/fix-doc', h['조치'])
        i = self.issue('IS-0001')
        self.assertEqual((i['상태'], i['개발 상태'], i['change']), ('반영됨', '반영됨', 'board/fix-doc'))
        # 두 번째 돌림: 같은 건은 다시 쓰지 않는다
        n, _ = self.sync()
        self.assertEqual(n, 0)
        self.assertEqual(len(self.fg.table('SALES', '질문')), 1)
        self.assertEqual(len(self.fg.table('SALES', '지원이력')), 2)

    def test_two_changes_one_issue_notice_per_change(self):
        self.put_links(self.row('IS-0001', 'board/a', '반영됨', '종료', '2026-12-20T10:00:00+09:00'),
                       self.row('IS-0001', 'lite/b', '진행 중', '구현 중'))
        n, _ = self.sync()
        self.assertEqual(n, 1)                                              # 끝난 change 하나만
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '개발 중')       # 아직 하나가 남음
        self.assertEqual(self.issue('IS-0001')['change'], 'board/a, lite/b')
        self.assertEqual(self.issue('IS-0001')['상태'], '열림')

    def test_dropped_and_unknown_issue(self):
        self.put_links(self.row('IS-0002', 'board/x', '버림', '버림'), self.row('IS-0999', 'board/y', '반영됨', '종료', 't'))
        n, _ = self.sync()
        self.assertEqual(n, 0)
        self.assertEqual(self.issue('IS-0002')['개발 상태'], '버려짐')
        q = self.fg.table('SALES', '질문')
        self.assertEqual([x['질문'] for x in q], ['[개발 안 함] IS-0002 · board/x'])       # 알림 한 줄 · 모르는 이슈는 건너뜀
        self.sync()
        self.assertEqual(len(self.fg.table('SALES', '질문')), 1)                          # 한 번만
        self.send(issue='IS-0002', text='다시 보냄')                                       # 버려진 건은 다시 보낼 수 있다
        self.assertEqual(self.issue('IS-0002')['개발 상태'], '개발 요청됨')

    def test_dry_run_writes_nothing_and_never_writes_factory(self):
        self.put_links(self.row('IS-0001', 'board/fix-doc', '반영됨', '종료', '2026-12-20T13:05:00+09:00'))
        n, out = self.sync(dry=True)
        self.assertEqual(n, 1)
        self.assertEqual(self.fg.table('SALES', '질문'), [])
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '')
        self.fg.log.clear()
        self.sync()
        self.assertFalse([l for l in self.fg.log if l[1] == 'FACT'])        # 공장 시트는 읽기만(이 호출에서 쓴 것 없음)

    def test_header_mismatch_stops(self):
        self.fg.books['FACT']['연결'] = [['이슈', '단계']]
        with self.assertRaises(SystemExit):
            link.factory_links()

    def test_rejected_request_marks_issue_and_allows_resend(self):
        self.send(issue='IS-0001', text='글')
        ev = self.fg.books['FACT']['영업 받은 사건']
        ev[1] += ['2026-12-20T10:01:00+09:00', '거절: 역할 없음(po 또는 uiux 또는 architect)']
        n, out = self.sync()
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '요청 실패')
        q = self.fg.table('SALES', '질문')
        self.assertEqual(len(q), 1)
        self.assertTrue(q[0]['질문'].startswith('[개발 요청 실패] IS-0001 · 거절: 역할 없음'))
        self.sync()                                                          # 두 번째는 다시 쓰지 않음
        self.assertEqual(len(self.fg.table('SALES', '질문')), 1)
        self.send(issue='IS-0001', text='다시 보냄')                          # 요청 실패는 다시 보낼 수 있다(--again 없이)
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '개발 요청됨')

    def test_accepted_request_is_not_a_failure(self):
        self.send(issue='IS-0001', text='글')
        self.fg.books['FACT']['영업 받은 사건'][1] += ['t', '접수 — change 로 만드는 중']
        self.sync()
        self.assertEqual(self.issue('IS-0001')['개발 상태'], '개발 요청됨')

    def test_setup_creates_missing_sales_tab_and_never_writes_main_events_tab(self):
        del self.fg.books['FACT']['영업 받은 사건']
        self.assertTrue(link.ensure_events_tab('FACT'))
        self.assertEqual(self.fg.books['FACT']['영업 받은 사건'][0][:2], ['시각', '누가'])
        self.fg.books['FACT']['받은 사건'] = [['시각']]
        self.send(issue='IS-0001', text='글')
        self.assertEqual(self.fg.books['FACT']['받은 사건'], [['시각']])         # 공장 「받은 사건」은 건드리지 않는다
        self.assertEqual(len(self.fg.books['FACT']['영업 받은 사건']), 2)

    def test_setup_extracts_id_and_notice_has_no_send(self):
        self.assertEqual(link.sheet_id_from('https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/edit#gid=0'),
                         '1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789')
        self.assertEqual(link.sheet_id_from('가나정밀'), '')
        self.assertNotIn('보냈', link.draft_notice('가나', '문서', '제목', '2026-12-20T13:05:00+09:00'))


if __name__ == '__main__':
    unittest.main()
