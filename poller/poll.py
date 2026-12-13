"""폴링 에이전트 — 「질문」 탭을 몇 초마다 보고, 답이 없는 질문을 오케스트레이터(Claude Code)에게 넘겨 답을 그 행 오른쪽에 적는다.

    python3 poller/poll.py            # 계속 돈다(launchd 가 띄움 — poller/install.sh)
    python3 poller/poll.py --once     # 한 바퀴만(시험)

질문 행: 시각 · 질문자 · 질문 · 상태 · 답변 · 답변 시각 · 메일 · 첨부
상태: (빈칸) 접수 대기 → 받아쓰는 중(회의 녹음) → 처리 중 → 완료 | 오류
첨부에 드라이브 파일 링크가 있으면 회의 녹음으로 보고 이 맥에서 받아쓴 뒤 meeting 스킬로 넘긴다.
"""
import argparse, fcntl, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import g
from sheet import rows, sid

INTERVAL = int(os.environ.get('POLL_SECONDS', '5'))
CLAUDE = os.environ.get('CLAUDE_BIN', '/opt/homebrew/bin/claude')
MODEL = os.environ.get('SALES_MODEL', 'sonnet')
LOG = os.path.join(ROOT, 'logs', 'poll.log')
HEAD = g.TABS['질문']


def log(*a):
    line = time.strftime('%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def set_cells(row, d):
    data = [{'range': f"'질문'!{g.col(HEAD.index(k))}{row}", 'values': [[v]]} for k, v in d.items()]
    g.call('POST', f'{g.SHEETS}/{sid()}/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': data})


def drive_id(link):
    m = re.search(r'/d/([A-Za-z0-9_-]{20,})|[?&]id=([A-Za-z0-9_-]{20,})', str(link))
    return (m.group(1) or m.group(2)) if m else None


def download(fid, dest_dir):
    meta = g.call('GET', f'https://www.googleapis.com/drive/v3/files/{fid}', params={'fields': 'name,size,mimeType', 'supportsAllDrives': 'true'})
    name = re.sub(r'[^\w.\- 가-힣]', '_', meta['name'])
    path = os.path.join(dest_dir, name)
    req = urllib.request.Request(f'https://www.googleapis.com/drive/v3/files/{fid}?alt=media&supportsAllDrives=true',
                                 headers={'Authorization': 'Bearer ' + g.access_token()})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    return path, meta['name']


def transcribe(audio, out_txt):
    py = os.path.join(ROOT, '.venv', 'bin', 'python')
    r = subprocess.run([py, os.path.join(ROOT, 'tools', 'transcribe.py'), audio, out_txt], capture_output=True, text=True, timeout=3600,
                       env={**os.environ, 'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'})
    if r.returncode != 0:
        raise RuntimeError('받아쓰기 실패: ' + (r.stderr or r.stdout)[-300:])
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''


def history(all_rows, me_row, asker):
    """같은 사람의 바로 앞 질문 · 답 세 개(세 시간 안) — 「그 고객은?」 같은 이어지는 질문을 알아듣게."""
    out = []
    for i, r in all_rows:
        if i >= me_row or r.get('질문자') != asker or r.get('상태') != '완료':
            continue
        out.append(r)
    out = out[-3:]
    return '\n'.join(f'- 질문: {r.get("질문")}\n  답: {str(r.get("답변"))[:600]}' for r in out)


def run_claude(prompt, asker, email, timeout):
    env = {**os.environ, 'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin', 'SALES_ASKER': asker, 'SALES_ASKER_EMAIL': email}
    # 허용 · 금지 목록은 .claude/settings.json 하나에 두고 여기서 그대로 넘긴다(처음 쓰는 폴더는 신뢰 전이라 설정 파일을 읽지 않으므로)
    perm = json.load(open(os.path.join(ROOT, '.claude', 'settings.json'), encoding='utf-8'))['permissions']
    cmd = [CLAUDE, '-p', prompt, '--model', MODEL, '--output-format', 'json',
           '--setting-sources', 'project,local', '--strict-mcp-config',
           '--allowedTools', *perm['allow'], '--disallowedTools', *perm['deny']]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    try:
        j = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError('Claude 응답을 읽지 못함: ' + (r.stderr or r.stdout)[-300:])
    if j.get('is_error') or not str(j.get('result', '')).strip():
        raise RuntimeError('Claude 오류: ' + str(j.get('result') or j.get('subtype'))[:300])
    return j['result'].strip(), j.get('total_cost_usd'), j.get('num_turns')


def handle(i, r, all_rows):
    asker = str(r.get('질문자') or '이름 없음')
    email = str(r.get('메일') or '')
    text = str(r.get('질문') or '').strip()
    attach = str(r.get('첨부') or '').strip()
    t0 = time.time()
    now = g.now_kst()
    hist = history(all_rows, i, asker)
    fid = drive_id(attach)
    try:
        if fid:
            set_cells(i, {'상태': '받아쓰는 중'})
            os.makedirs(os.path.join(ROOT, 'out', 'meetings'), exist_ok=True)
            tmp = os.path.join(ROOT, 'out', 'meetings', 'audio')
            os.makedirs(tmp, exist_ok=True)
            audio, name = download(fid, tmp)
            stem = time.strftime('%Y%m%d-%H%M', time.gmtime(time.time() + 9 * 3600))
            txt = os.path.join(ROOT, 'out', 'meetings', f'{stem}-받아쓰기.txt')
            info = transcribe(audio, txt)
            os.remove(audio)  # (녹음 원본은 드라이브에 있다 — 이 맥에는 받아쓰기만 남김)
            log(f'행 {i} 받아쓰기 {info}')
            set_cells(i, {'상태': '처리 중'})
            prompt = (f'지금: {now} (한국 시각)\n올린 사람: {asker}\n회의 녹음이 올라왔다 — meeting 스킬로 처리해.\n'
                      f'녹음 파일: {name} ({attach})\n받아쓰기: {os.path.relpath(txt, ROOT)} ({info})\n올린 사람 메모: {text or "(없음)"}')
            timeout = 1200
        else:
            set_cells(i, {'상태': '처리 중'})
            prompt = f'지금: {now} (한국 시각)\n질문자: {asker}\n' + (f'앞선 대화:\n{hist}\n' if hist else '') + f'질문: {text}'
            timeout = 600
        answer, cost, turns = run_claude(prompt, asker, email, timeout)
        set_cells(i, {'답변': answer[:45000], '답변 시각': g.now_kst(), '상태': '완료'})
        log(f'행 {i} 완료 {time.time() - t0:.0f}초 · {turns}턴 · ${cost or 0:.3f} · {asker}: {text[:50]}')
    except (Exception, SystemExit) as e:
        log(f'행 {i} 오류 {time.time() - t0:.0f}초: {e}')
        set_cells(i, {'답변': f'답을 만들지 못했어요 — {str(e)[:300]}', '답변 시각': g.now_kst(), '상태': '오류'})


def once():
    _, rs = rows('질문')
    todo = [(i, r) for i, r in rs if str(r.get('질문') or r.get('첨부') or '').strip() and not str(r.get('상태') or '').strip()]
    # 짧은 질문을 먼저 — 긴 회의 녹음이 채팅을 오래 막지 않게
    todo.sort(key=lambda x: (bool(drive_id(x[1].get('첨부'))), x[0]))
    for i, r in todo:
        handle(i, r, rs)
    return len(todo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--once', action='store_true')
    a = ap.parse_args()
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    lock = open(os.path.join(ROOT, 'logs', 'poll.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('이미 다른 폴링 에이전트가 돌고 있습니다.')
        return
    if a.once:
        log('한 바퀴:', once(), '건')
        return
    log(f'시작 — {INTERVAL}초마다 「질문」 탭 확인')
    while True:
        try:
            once()
        except SystemExit as e:  # g.die — 시트 · 네트워크 오류는 잠깐 쉬고 다시
            log('읽기 실패, 30초 뒤 다시:', e)
            time.sleep(30)
        except Exception as e:
            log('예상 못한 오류, 30초 뒤 다시:', repr(e)[:300])
            time.sleep(30)
        time.sleep(INTERVAL)


if __name__ == '__main__':
    main()
