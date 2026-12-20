"""소프트웨어 공장 연결 — 「개발로 보내기」 · 「반영 알림」. 공장(change 보드)이 없는 회사는 이 파일을 쓰지 않아도 된다.

    python3 tools/link.py setup <공장 시트 주소 또는 ID> [--repo <저장소 약칭>]   # 연결 켜기(sales-agent.json 에 적음 · 창에서만)
    python3 tools/link.py send IS-0001 --text "<공장에 보낼 요청 글(고객 이름 없이)>" [--kind 개발|조사|데모]
    python3 tools/link.py sync [--dry-run]       # 공장 「연결」 탭을 읽어 이슈 칸을 맞추고 반영된 건에 [반영] 줄 + 고객 안내 초안
    python3 tools/link.py status [IS-0001]       # 이슈의 개발 상태

원칙
- 공장 시트에는 「영업 받은 사건」 탭에 propose 한 줄 덧붙이기만 한다(약속 v1.22 — 공장 「받은 사건」 탭은 쓰지 않는다. 수집기가 이 탭의 줄을 영업 권한으로만 처리: propose · feedback). 그 밖의 탭은 읽기만 한다 — 영업 비서가 공장 장부를 고치지 않는다.
- 요청 글에는 고객 이름 · 연락처를 쓰지 않는다(공장 문서는 git 에 남는다). 고객은 ID 로만 — 고객 탭의 이름이 글자 그대로 들어 있으면 보내지 않는다.
- 「누가」 칸은 질문한 영업 담당의 메일이다. 공장 「역할」 탭에 그 사람이 sales 역할로 있어야 공장이 받는다(수집기가 검사). 이 에이전트 계정도 「역할」 탭에 sales 로 있으면 「영업 받은 사건」 탭 편집자가 된다.
- 안내는 초안까지다. 고객에게 보내는 것은 사람이 한다.
"""
import argparse, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g

EVENTS_TAB = '영업 받은 사건'   # 공장 시트의 영업 전용 우편함 — 영업 담당 · 에이전트는 이 탭만 편집한다(공장 「받은 사건」은 쓰지 않음)
LINKS_TAB = '연결'
LINKS_HEAD = ['이슈 ID', '고객 ID', '영업기회 ID', 'key', '제목', '단계', '상태', '반영 시각', '영상', '바뀐 때']   # 공장 links.HEADER 와 같다
KINDS = ('개발', '조사', '데모')
ISSUE_RE = re.compile(r'^IS-\d{4,}$')
SENT_STATES = ('개발 요청됨', '개발 중', '반영됨')
NOTICER = '공장 연결'


def sheet_mod():
    import sheet
    return sheet


def cfg():
    return g.config()


def factory_id(required=True):
    fid = (cfg().get('factory_sheet_id') or '').strip()
    if not fid and required:
        g.die('공장 연결이 꺼져 있습니다 — 에이전트 창에서 `python3 tools/link.py setup <공장 시트 주소>` 로 켜 주세요')
    return fid


def sheet_id_from(s):
    m = re.search(r'/d/([A-Za-z0-9_-]{20,})', s or '')
    if m:
        return m.group(1)
    return s.strip() if re.fullmatch(r'[A-Za-z0-9_-]{20,}', (s or '').strip()) else ''


def iso_kst(t=None):
    return time.strftime('%Y-%m-%dT%H:%M:%S+09:00', time.gmtime((t or time.time()) + 9 * 3600))


def read_factory(tab, rng='A1:Z'):
    fid = factory_id()
    r = g.call('GET', f'{g.SHEETS}/{fid}/values/{g.q(tab, rng)}', params={'valueRenderOption': 'UNFORMATTED_VALUE', 'dateTimeRenderOption': 'FORMATTED_STRING'})
    return r.get('values', [])


def factory_links():
    """공장 「연결」 탭 → [dict]. 머리글 이름으로 읽는다(칸 순서가 늘어도 안 깨짐)."""
    v = read_factory(LINKS_TAB)
    if not v:
        return []
    head = [str(h).strip() for h in v[0]]
    missing = [h for h in ('이슈 ID', 'key', '상태') if h not in head]
    if missing:
        g.die(f'공장 「연결」 탭 머리글이 약속과 다릅니다(없는 칸: {missing}) — 공장 약속 판(v1.22 이상)을 확인하세요')
    out = []
    for r in v[1:]:
        if not any(str(c).strip() for c in r):
            continue
        out.append({h: (r[j] if j < len(r) else '') for j, h in enumerate(head) if h})
    return out


# ---------- 개발로 보내기 ----------
def build_propose(text, ids, kind='개발', repo='auto'):
    """공장 「영업 받은 사건」 propose 줄의 글(약속 v1.22): 첫 줄 review=none · 요청 글 · `연결:` 묶음."""
    bits = []
    for k, f in (('고객', 'customer'), ('이슈', 'issue'), ('영업기회', 'opportunity')):
        if ids.get(f):
            bits.append(f'{k}={ids[f]}')
    bits.append(f'유형={kind}')
    return 'review=none\n\n' + text.strip() + '\n\n연결:\n- ' + ' '.join(bits)


def find_issue(issue_id):
    sheet = sheet_mod()
    head, rs = sheet.rows('이슈')
    if '이슈 ID' not in head:
        g.die('이슈 탭에 「이슈 ID」 칸이 없습니다 — `python3 tools/sheet.py migrate` 뒤 `python3 tools/ids.py migrate` 가 먼저입니다')
    hit = [(i, r) for i, r in rs if str(r.get('이슈 ID', '')).strip() == issue_id]
    if not hit:
        g.die(f'{issue_id} 이슈가 없습니다')
    return head, hit[0]


def customer_of(issue_row):
    """이슈 행 → (고객 ID, 고객 이름). 이름은 보내는 글에 들어가면 안 되는지 가릴 때만 쓴다."""
    sheet = sheet_mod()
    cid = str(issue_row.get('고객 ID', '')).strip()
    _, cs = sheet.rows('고객')
    name = ''
    for _, c in cs:
        if cid and str(c.get('고객 ID', '')).strip() == cid:
            name = str(c.get('고객명', '')).strip()
    return cid, name or str(issue_row.get('고객명', '')).strip()


def leaks_name(text, names):
    """요청 글에 고객 이름이 글자 그대로 들어 있는가(빈칸 · 대소문자 무시) — 뜻을 읽지 않는 글자 비교."""
    t = sheet_mod().norm(text)
    return [n for n in names if n and sheet_mod().norm(n) in t]


def cmd_send(a):
    sheet = sheet_mod()
    iid = a.issue.strip().upper()
    if not ISSUE_RE.match(iid):
        g.die('이슈 ID 꼴이 아닙니다(IS-0001)')
    if a.kind not in KINDS:
        g.die('유형은 개발 · 조사 · 데모 가운데 하나입니다')
    factory_id()
    head, (row_no, issue) = find_issue(iid)
    state = str(issue.get('개발 상태', '')).strip()
    if state in SENT_STATES and not a.again:
        g.die(f'{iid} 은 이미 「{state}」 입니다 — 다시 보내려면 --again(같은 요청이 둘 생깁니다)')
    cid, name = customer_of(issue)
    if not cid:
        g.die(f'{iid} 에 고객 ID 가 없습니다 — 「고객 ID」 를 먼저 채워 주세요(ids.py migrate)')
    text = (a.text or '').strip()
    if not text:
        g.die('요청 글(--text)이 비었습니다 — 고객 이름 없이 무엇이 문제인지 · 무엇을 바라는지 적어 주세요')
    bad = leaks_name(text, [name, str(issue.get('고객명', ''))])
    if bad:
        g.die('요청 글에 고객 이름이 들어 있습니다 — 공장 문서(git)에는 ID 만 씁니다. 이름을 빼고 다시 보내세요')
    who, email = g.asker()
    if not email:
        g.die('보낸 사람의 메일을 모릅니다 — 공장 「역할」 탭의 sales 역할은 메일로 확인합니다(질문의 메일 칸이 비었음)')
    ids = {'customer': cid, 'issue': iid, 'opportunity': str(issue.get('영업기회 ID', '')).strip()}
    body = build_propose(text, ids, a.kind, cfg().get('factory_repo') or 'auto')
    line = [iso_kst(), email, cfg().get('factory_repo') or 'auto', 'propose', body]
    if a.dry_run:
        print('보낼 줄(영업 받은 사건):'); print('  ' + ' | '.join(line[:4])); print(body)
        return
    g.call('POST', f'{g.SHEETS}/{factory_id()}/values/{g.q(EVENTS_TAB, "A1")}:append',
           params={'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'}, body={'values': [line]})
    sheet.update_issue(row_no, {'개발 상태': '개발 요청됨'}, head)
    print(f'{iid} 을 공장 「영업 받은 사건」 탭에 올렸습니다(propose · 유형 {a.kind}). 공장 수집기가 1분 안에 받아 PO 의 proposal 승인을 기다립니다.')


# ---------- 반영 알림 ----------
DEV_BY_STATE = {'진행 중': '개발 중', '반영됨': '반영됨', '버림': '버려짐'}


def draft_notice(customer, issue_text, title, done_at):
    """고객 안내 초안(고정 꼴 — 글을 다듬는 것은 support 스킬에서 사람이 시킬 때). 보내는 것은 사람이다."""
    who = (customer or '고객').strip()
    return (f'[고객 안내 초안 — 보내기 전에 확인해 주세요 · 보내기는 담당자가 합니다]\n'
            f'안녕하세요, {who} 담당자님.\n'
            f'문의 주신 「{str(issue_text).strip()[:80]}」 건이 {str(done_at or "").replace("T", " ")[:16]} 에 반영되었습니다'
            f'{" — " + title if title else ""}.\n'
            f'사용 중 달라진 점이나 궁금한 점이 있으면 편하게 말씀해 주세요.')


FAIL_MARKS = ('거절', '실패', '모르는')   # 공장 「영업 받은 사건」 처리 결과의 머리 낱말(약속 CONTRACT 처리 결과 표)


def request_failures():
    """공장 「영업 받은 사건」에서 우리가 올린 propose 줄(`연결:` 묶음에 이슈=IS-… 낱말)의 처리 결과가 거절 · 실패인 것 → {이슈 ID: 결과 글}.
    이슈 ID 는 정확히 같은 낱말로만 맞춘다. 같은 이슈를 다시 보낸 줄이 뒤에 있으면 마지막 줄의 결과가 이긴다."""
    v = read_factory(EVENTS_TAB)
    out = {}
    for r in v[1:]:
        r = list(r) + [''] * (7 - len(r))
        if str(r[3]).strip().lower() != 'propose':
            continue
        iid = next((t.split('=', 1)[1] for t in str(r[4]).split() if t.startswith('이슈=')), '')
        if not ISSUE_RE.match(iid):
            continue
        res = str(r[6]).strip()
        out[iid] = res if res.startswith(FAIL_MARKS) else ''
    return {k: v for k, v in out.items() if v}


def sync_failures(dry=False, out=print):
    """개발 요청이 공장에서 거절 · 실패로 처리된 이슈는 「개발 상태」 = 요청 실패 로 고치고 채팅에 한 줄(한 번) — 다시 보낼 수 있다."""
    sheet = sheet_mod()
    fails = request_failures()
    if not fails:
        return 0
    ihead, irows = sheet.rows('이슈')
    _, qrows = sheet.rows('질문')
    said = {str(r.get('질문', '')) for _, r in qrows}
    n = 0
    for i, r in irows:
        iid = str(r.get('이슈 ID', '')).strip()
        if iid in fails and str(r.get('개발 상태', '')).strip() == '개발 요청됨':
            line = f'[개발 요청 실패] {iid} · {fails[iid]}'
            out('  ' + line)
            n += 1
            if not dry:
                sheet.update_issue(i, {'개발 상태': '요청 실패'}, ihead)
                if line not in said:
                    sheet.add_items('질문', [{'시각': g.now_kst(), '질문자': NOTICER, '질문': line, '상태': '완료',
                                              '답변': f'{iid} 개발 요청을 공장이 받지 않았어요 — {fails[iid]}\n공장 「역할」 탭에 sales 로 등록되어 있는지 확인한 뒤 다시 보내 주세요.',
                                              '답변 시각': g.now_kst()}], '공장 연결 요청 실패 알림')
    return n


def sync(dry=False, out=print):
    """공장 「연결」 탭 → 이슈의 change · 개발 상태 칸 맞춤, 반영된 건마다 [반영] 질문 줄(+ 안내 초안) · 지원이력 줄 · 이슈 상태.
    같은 (이슈 · change) 는 한 번만(질문 탭의 `[반영] IS-… · key` 줄로 가린다). 쓰기는 영업 시트에만. → 쓴 [반영] 건수"""
    sheet = sheet_mod()
    failed = sync_failures(dry, out)
    links = factory_links()
    if not links:
        return failed
    ihead, irows = sheet.rows('이슈')
    if '이슈 ID' not in ihead:
        return 0
    by_issue = {str(r.get('이슈 ID', '')).strip(): (i, r) for i, r in irows if str(r.get('이슈 ID', '')).strip()}
    _, qrows = sheet.rows('질문')
    said = {str(r.get('질문', '')) for _, r in qrows}
    sent = {str(r.get('질문', '')).split(' · ')[0] + ' · ' + str(r.get('질문', '')).split(' · ')[1] for _, r in qrows
            if str(r.get('질문', '')).startswith('[반영] ') and ' · ' in str(r.get('질문', ''))}
    group = {}
    for l in links:
        iid = str(l.get('이슈 ID', '')).strip()
        if iid in by_issue:
            group.setdefault(iid, []).append(l)
    written = 0
    for iid, ls in sorted(group.items()):
        row_no, issue = by_issue[iid]
        keys = [str(l['key']) for l in ls if l.get('key')]
        states = [str(l.get('상태', '')) for l in ls]
        dev = '반영됨' if states and all(s == '반영됨' for s in states) else ('개발 중' if any(s == '진행 중' for s in states) else
              ('반영됨' if '반영됨' in states else '버려짐'))
        upd = {}
        if str(issue.get('change', '')).strip() != ', '.join(keys):
            upd['change'] = ', '.join(keys)
        if str(issue.get('개발 상태', '')).strip() != dev:
            upd['개발 상태'] = dev
        done = [l for l in ls if str(l.get('상태', '')) == '반영됨' and f'[반영] {iid} · {l.get("key")}' not in sent]
        if dev == '반영됨' and str(issue.get('상태', '')).strip() not in ('닫힘', '반영됨'):
            upd['상태'] = '반영됨'
        if upd:
            out(f'  {iid}: ' + ', '.join(f'{k}={v}' for k, v in upd.items()))
            if not dry:
                sheet.update_issue(row_no, upd, ihead, log=True)
        for l in [x for x in ls if str(x.get('상태', '')) == '버림' and f'[개발 안 함] {iid} · {x.get("key")}' not in said]:
            out(f'  [개발 안 함] {iid} · {l["key"]}')
            if not dry:
                sheet.add_items('질문', [{'시각': g.now_kst(), '질문자': NOTICER, '질문': f'[개발 안 함] {iid} · {l["key"]}', '상태': '완료',
                                          '답변': f'{iid} 요청은 공장에서 만들지 않기로 했어요(버림). 이슈는 그대로 있고, 필요하면 다시 보낼 수 있어요.', '답변 시각': g.now_kst()}], '공장 연결 버림 알림')
        for l in done:
            written += 1
            cid, name = customer_of(issue)
            draft = draft_notice(name, issue.get('이슈', ''), l.get('제목', ''), l.get('반영 시각', ''))
            line = f'[반영] {iid} · {l["key"]} · {str(l.get("반영 시각", "")).replace("T", " ")[:16]}' + (f' · {l["제목"]}' if l.get('제목') else '')
            out(f'  [반영] {iid} · {l["key"]} → 안내 초안 1건')
            if dry:
                continue
            sheet.add_items('질문', [{'시각': g.now_kst(), '질문자': NOTICER, '질문': line, '상태': '완료', '답변': draft, '답변 시각': g.now_kst()}], '공장 연결 반영 알림')
            sheet.add_items('지원이력', [{
                '날짜': g.today_kst(), '고객명': name or str(issue.get('고객명', '')), '요청 내용': str(issue.get('이슈', '')),
                '조치': f'[반영] {l["key"]} 반영됨 — 고객 안내 초안을 채팅에 올림(보내기는 담당자)', '담당': str(issue.get('담당', '')),
                '고객 ID': cid, '이슈 ID': iid}], '공장 연결 반영 알림')
    return written


def cmd_sync(a):
    n = sync(a.dry_run)
    print(f'[반영] {n}건' + (' (계획만 — 시트에 쓰지 않음)' if a.dry_run else ' 썼습니다') + '.')


def cmd_status(a):
    sheet = sheet_mod()
    head, rs = sheet.rows('이슈')
    for i, r in rs:
        iid = str(r.get('이슈 ID', '')).strip()
        if iid and (not a.issue or iid == a.issue.upper()):
            print(f'{iid} · 상태 {r.get("상태", "") or "-"} · 개발 {r.get("개발 상태", "") or "-"} · change {r.get("change", "") or "-"}')


def ensure_events_tab(fid):
    """공장 시트에 「영업 받은 사건」 탭이 없으면 만든다(머리글 포함). 못 만들면(보호 · 권한) 수집기(약속 v1.22)가 만들 때까지 기다리라고 알린다."""
    try:
        read_factory(EVENTS_TAB, 'A1:G1')
        return True
    except SystemExit:
        pass
    try:
        g.call('POST', f'{g.SHEETS}/{fid}:batchUpdate', body={'requests': [{'addSheet': {'properties': {'title': EVENTS_TAB, 'gridProperties': {'frozenRowCount': 1}}}}]})
        g.call('PUT', f'{g.SHEETS}/{fid}/values/{g.q(EVENTS_TAB, "A1:G1")}', params={'valueInputOption': 'RAW'},
               body={'values': [['시각', '누가', 'key', '종류', '글', '처리 시각', '처리 결과']]})
        print(f'공장 시트에 「{EVENTS_TAB}」 탭을 만들었습니다.')
        return True
    except SystemExit:
        print(f'「{EVENTS_TAB}」 탭이 없고 만들지 못했습니다 — 공장 약속 판 v1.22 이상 수집기가 한 번 돌면 만들어집니다.')
        return False


def cmd_setup(a):
    fid = sheet_id_from(a.sheet)
    if not fid:
        g.die('시트 주소(docs.google.com/spreadsheets/d/…) 또는 시트 ID 가 아닙니다')
    c = cfg()
    c['factory_sheet_id'] = fid
    ensure_events_tab(fid)
    if a.repo:
        c['factory_repo'] = a.repo
    json.dump(c, open(g.CONFIG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:
        sheet_mod().setting('공장 연결', '켬')   # 웹페이지가 「개발로 보내기」 단추를 보일지 이것으로 안다
    except SystemExit:
        pass
    # 읽을 수 있는지(에이전트 계정이 공장 시트를 볼 수 있어야 함)
    try:
        v = read_factory(LINKS_TAB, 'A1:J1')
        print('연결했습니다. 「연결」 탭 머리글: ' + (' · '.join(str(x) for x in v[0]) if v else '(아직 비어 있음 — 공장 약속 판 v1.22 이상이 한 번 돌아야 생깁니다)'))
    except SystemExit:
        print('설정은 적었지만 공장 시트를 읽지 못했습니다 — 에이전트 계정에 공장 시트 보기 권한 · 공장 「역할」 탭에 이 계정과 영업 담당 메일의 sales 등록(→ 「영업 받은 사건」 탭 편집자)을 확인하세요.')


def main():
    ap = argparse.ArgumentParser(description='소프트웨어 공장 연결')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('setup'); p.add_argument('sheet'); p.add_argument('--repo')
    p = sp.add_parser('send'); p.add_argument('issue'); p.add_argument('--text'); p.add_argument('--kind', default='개발')
    p.add_argument('--again', action='store_true'); p.add_argument('--dry-run', action='store_true')
    p = sp.add_parser('sync'); p.add_argument('--dry-run', action='store_true')
    p = sp.add_parser('status'); p.add_argument('issue', nargs='?')
    a = ap.parse_args()
    {'setup': cmd_setup, 'send': cmd_send, 'sync': cmd_sync, 'status': cmd_status}[a.cmd](a)


if __name__ == '__main__':
    main()
