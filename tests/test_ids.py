"""고객 · 영업기회 · 이슈 ID — 이전 도구(계획 · 적용) · 새 행 자동 번호 · 지우지 않음. 지어낸 시트(가짜 구글)로만."""
import io, os, sys, unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakesheets import FakeGoogle, g
from fixture import sales_book
import ids, sheet


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.fg = sales_book(FakeGoogle()).install()

    def tearDown(self):
        self.fg.uninstall()

    def run_migrate(self, apply):
        buf = io.StringIO()
        with redirect_stdout(buf):
            res = ids.migrate('SALES', apply=apply)
        return res, buf.getvalue()

    def snapshot(self):
        return {t: [list(r) for r in rows] for t, rows in self.fg.books['SALES'].items()}

    def test_dry_run_changes_nothing(self):
        before = self.snapshot()
        (added, changes, skipped), out = self.run_migrate(False)
        self.assertEqual(self.snapshot(), before)                    # 시트는 그대로
        self.assertIn('계획(시트를 고치지 않음)', out)
        self.assertGreater(len(changes), 10)
        self.assertIn('건너뜀 「영업기회」 4행 — 같은 이름의 고객이 둘 이상', out)
        self.assertIn('건너뜀 「이슈」 4행 — 고객 탭에 같은 이름이 없음', out)
        self.assertTrue(any(v for v in added.values()))              # 칸 추가 계획은 보이되 쓰지 않음
        self.assertFalse(any(k == 'put' for k, *_ in self.fg.log))

    def test_apply_fills_only_empty_id_cells_and_deletes_nothing(self):
        before = self.snapshot()
        (added, changes, skipped), out = self.run_migrate(True)
        after = self.snapshot()
        # 1) 있던 칸은 하나도 바뀌지 않았다(머리글 뒤에 칸이 붙고, 새 칸만 채워짐)
        for tab, rows in before.items():
            self.assertEqual(len(after[tab]) - len(rows), 1 if tab == '변경기록' else 0, tab)
            for r0, r1 in zip(rows, after[tab]):
                self.assertEqual(r1[:len(r0)], r0, tab)
        # 2) ID 가 매겨졌다
        cust = self.fg.table('SALES', '고객')
        self.assertEqual([c['고객 ID'] for c in cust], ['CU-0001', 'CU-0002', 'CU-0003', 'CU-0004', 'CU-0005'])
        ops = self.fg.table('SALES', '영업기회')
        self.assertEqual([(o['영업기회 ID'], o['고객 ID']) for o in ops], [('OP-0001', 'CU-0001'), ('OP-0002', 'CU-0002'), ('OP-0003', '')])
        iss = self.fg.table('SALES', '이슈')
        self.assertEqual([(i['이슈 ID'], i['고객 ID']) for i in iss], [('IS-0001', 'CU-0001'), ('IS-0002', 'CU-0002'), ('IS-0003', '')])
        self.assertEqual(self.fg.table('SALES', '계약')[0]['고객 ID'], 'CU-0001')
        self.assertEqual(self.fg.table('SALES', '지원이력')[0]['고객 ID'], 'CU-0001')
        self.assertEqual(self.fg.table('SALES', '영업활동')[0]['고객 ID'], 'CU-0005')    # 빈칸이 달라도 같은 글자
        # 3) 변경기록에 한 줄
        self.assertEqual(self.fg.table('SALES', '변경기록')[-1]['탭'], 'ID')

    def test_rerun_is_idempotent_and_keeps_existing_ids(self):
        self.run_migrate(True)
        mid = self.snapshot()
        (added, changes, skipped), _ = self.run_migrate(True)
        self.assertEqual(changes, [])
        self.assertEqual(added, {})
        self.assertEqual(self.snapshot()['고객'], mid['고객'])
        # 손으로 매긴 ID 는 건드리지 않고, 다음 번호는 가장 큰 번호 + 1
        self.fg.add('SALES', '고객', {'고객명': '새 고객', '고객 ID': 'CU-0100'})
        self.fg.add('SALES', '고객', {'고객명': '또 새 고객'})
        (_, changes, _), _ = self.run_migrate(True)
        self.assertEqual([c for c in changes if c[0] == '고객'], [('고객', 8, '고객 ID', 'CU-0101')])

    def test_plan_matches_names_by_letters_only(self):
        tabs = {'고객': (['고객명', '고객 ID'], [(2, {'고객명': 'Gana Co', '고객 ID': 'CU-0001'})]),
                '이슈': (['고객명', '이슈', '이슈 ID', '고객 ID'], [(2, {'고객명': ' gana  co ', '이슈': 'x'}), (3, {'고객명': 'Gana', '이슈': 'y'})])}
        changes, skipped, _ = ids.plan(tabs)
        self.assertIn(('이슈', 2, '고객 ID', 'CU-0001'), changes)
        self.assertEqual([s[:2] for s in skipped], [('이슈', 3)])      # 비슷해 보여도 글자가 다르면 추측하지 않는다


class StampTest(unittest.TestCase):
    def setUp(self):
        self.fg = sales_book(FakeGoogle(), legacy=False).install()
        with redirect_stdout(io.StringIO()):
            ids.migrate('SALES', apply=True)          # 있는 행에 먼저 번호(고객 CU-0001~0005 · 이슈 IS-0001~0003)

    def tearDown(self):
        self.fg.uninstall()

    def test_add_stamps_ids(self):
        class A: pass
        a = A(); a.tab = '고객'; a.json_obj = '{"고객명": "새 회사"}'
        with redirect_stdout(io.StringIO()) as buf:
            sheet.cmd_add(a)
        self.assertIn('ID: 고객 ID=CU-0006', buf.getvalue())
        a.tab = '이슈'; a.json_obj = '{"고객명": "새 회사", "이슈": "로그인이 느려요", "구분": "요구사항"}'
        with redirect_stdout(io.StringIO()):
            sheet.cmd_add(a)
        iss = self.fg.table('SALES', '이슈')[-1]
        self.assertEqual((iss['이슈 ID'], iss['고객 ID']), ('IS-0004', 'CU-0006'))

    def test_add_rows_numbers_each_row(self):
        with redirect_stdout(io.StringIO()):
            sheet.add_items('이슈', [{'고객명': '가나정밀', '이슈': 'a'}, {'고객명': '하늘식품', '이슈': 'b'}], 't')
        iss = self.fg.table('SALES', '이슈')[-2:]
        self.assertEqual([(i['이슈 ID'], i['고객 ID']) for i in iss], [('IS-0004', 'CU-0001'), ('IS-0005', 'CU-0002')])

    def test_explicit_id_is_kept(self):
        with redirect_stdout(io.StringIO()):
            sheet.add_items('이슈', [{'고객명': '가나정밀', '이슈': 'a', '이슈 ID': 'IS-0777'}], 't')
        self.assertEqual(self.fg.table('SALES', '이슈')[-1]['이슈 ID'], 'IS-0777')

    def test_old_sheet_without_id_columns_still_adds(self):
        fg = FakeGoogle(); sales_book(fg, 'SALES', legacy=True)
        self.fg.uninstall(); fg.install()
        try:
            with redirect_stdout(io.StringIO()):
                sheet.add_items('이슈', [{'고객명': '가나정밀', '이슈': 'c'}], 't')
            self.assertEqual(fg.books['SALES']['이슈'][-1][:3], ['2026-12-20' if False else fg.books['SALES']['이슈'][-1][0], '가나정밀', 'c'])
            self.assertNotIn('이슈 ID', fg.books['SALES']['이슈'][0])
        finally:
            fg.uninstall(); self.fg.install()


if __name__ == '__main__':
    unittest.main()
