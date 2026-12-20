"""폴링 에이전트 — 「질문」 탭을 몇 초마다 보고, 답이 없는 질문을 오케스트레이터(Claude Code)에게 넘겨 답을 그 행 오른쪽에 적는다.

    창 에이전트(기본 — init-sales-agent 스킬이 그 Claude 창에서 돌림):
      python3 poller/poll.py voiced                      # 답 음성 담당(배경, 음성 모델을 올려 둔 채)
      python3 poller/poll.py wait [--timeout 540]        # 다음 질문을 맡고 할 일을 찍고 끝남(없으면 「없음」)
      python3 poller/poll.py answer <행> --file <답.md>   # 답을 그 행 오른쪽에(음성은 voiced 가)
      python3 poller/poll.py fail <행> "까닭"
    창 없는 판(선택 — 창을 닫아도 늘 돌게):
      python3 poller/poll.py run [--once]                # launchd 가 띄움(poller/install.sh), 질문마다 claude -p

질문 행: 시각 · 질문자 · 질문 · 상태 · 답변 · 답변 시각 · 메일 · 첨부
상태: (빈칸) 접수 대기 → 받아쓰는 중(회의 녹음) → 처리 중 → 완료 | 오류
첨부에 드라이브 파일 링크가 있으면 회의 녹음으로 보고 이 맥에서 받아쓴 뒤 meeting 스킬로 넘긴다.
답 끝의 「[음성]」 아래 한두 문장은 이 맥의 Qwen3-TTS(tools/speak.py, 띄워 둔 채로)가 음성으로 만들어 드라이브 「영업 음성」 폴더에 올리고
그 링크를 「음성」 칸에 적는다 — 화면 답을 먼저 적고, 음성은 몇 초 뒤에(웹페이지가 받아 틀어 준다).
"""
import argparse, fcntl, json, os, re, select, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import g
from sheet import rows, sid, ensure_folder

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


# ---------- 답 음성(이 맥의 Qwen3-TTS) ----------
SPEAK = None


def _line(p, timeout):
    """speak.py 가 돌려준 JSON 한 줄(그 밖의 줄은 건너뜀)."""
    end = time.time() + timeout
    while time.time() < end:
        r, _, _ = select.select([p.stdout], [], [], max(0.1, end - time.time()))
        if not r:
            break
        line = p.stdout.readline()
        if not line:
            raise RuntimeError('음성 서버가 멈춤')
        try:
            j = json.loads(line)
            if isinstance(j, dict) and 'ok' in j:
                return j
        except json.JSONDecodeError:
            continue
    raise RuntimeError('음성 서버가 답하지 않음')


def speaker():
    global SPEAK
    if SPEAK and SPEAK.poll() is None:
        return SPEAK
    py = os.path.join(ROOT, '.venv', 'bin', 'python')
    if not os.path.exists(py):
        raise RuntimeError('.venv 가 없음(설치 스킬 1단계)')
    SPEAK = subprocess.Popen([py, os.path.join(ROOT, 'tools', 'speak.py'), '--serve'], cwd=ROOT, text=True, bufsize=1,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(os.path.join(ROOT, 'logs', 'speak.err'), 'a'),
                             env={**os.environ, 'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'})
    log('음성 서버 띄움:', _line(SPEAK, 300).get('ready'))
    return SPEAK


def split_answer(ans):
    """화면에 보일 답 · 귀로 들을 한두 문장. 「[음성]」 이 없으면 답 첫 줄을 다듬어 읽는다."""
    k = ans.rfind('[음성]')
    if k >= 0:
        return ans[:k].rstrip(), ans[k + len('[음성]'):].strip()
    first = next((l for l in ans.splitlines() if l.strip()), '')
    return ans, re.sub(r'https?://\S+|[*#`>\[\]「」]', '', first).strip()[:200]


VOICE_FOLDER = None


def make_voice(row, text):
    global VOICE_FOLDER
    if not text:
        return None
    p = speaker()
    os.makedirs(os.path.join(ROOT, 'out', 'voice'), exist_ok=True)
    out = os.path.join(ROOT, 'out', 'voice', f'{row}-{int(time.time())}.m4a')
    p.stdin.write(json.dumps({'text': text, 'out': out}, ensure_ascii=False) + '\n')
    p.stdin.flush()
    r = _line(p, 300)
    if not r.get('ok'):
        raise RuntimeError(r.get('error'))
    VOICE_FOLDER = VOICE_FOLDER or ensure_folder('음성 폴더')
    f = g.upload(out, VOICE_FOLDER, 'audio/mp4', name=f'답 음성 · 질문 {row}행 · {g.now_kst()}.m4a')
    os.remove(out)
    return f['webViewLink'], r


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
    # 채팅 질문에 쓰는 허용 · 금지 목록(poller/permissions.json)을 그대로 넘긴다 — 설치 · 공유 · 로그인은 채팅으로 못 하게
    perm = json.load(open(os.path.join(ROOT, 'poller', 'permissions.json'), encoding='utf-8'))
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


def claim(i, r, all_rows):
    """질문 한 줄을 맡는다 — 상태를 바꾸고, 회의 녹음이면 받아써 둔다. → 오케스트레이터에게 넘길 글(prompt)과 정보."""
    asker = str(r.get('질문자') or '이름 없음')
    text = str(r.get('질문') or '').strip()
    attach = str(r.get('첨부') or '').strip()
    now = g.now_kst()
    fid = drive_id(attach)
    job = {'row': i, 'asker': asker, 'email': str(r.get('메일') or ''), 'question': text, 'meeting': bool(fid)}
    if fid:
        set_cells(i, {'상태': '받아쓰는 중'})
        tmp = os.path.join(ROOT, 'out', 'meetings', 'audio')
        os.makedirs(tmp, exist_ok=True)
        audio, name = download(fid, tmp)
        stem = time.strftime('%Y%m%d-%H%M', time.gmtime(time.time() + 9 * 3600))
        txt = os.path.join(ROOT, 'out', 'meetings', f'{stem}-받아쓰기.txt')
        info = transcribe(audio, txt)
        os.remove(audio)  # (녹음 원본은 드라이브에 있다 — 이 맥에는 받아쓰기만 남김)
        log(f'행 {i} 받아쓰기 {info}')
        set_cells(i, {'상태': '처리 중'})
        job['prompt'] = (f'지금: {now} (한국 시각)\n올린 사람: {asker}\n회의 녹음이 올라왔다 — meeting 스킬로 처리해.\n'
                         f'녹음 파일: {name} ({attach})\n받아쓰기: {os.path.relpath(txt, ROOT)} ({info})\n올린 사람 메모: {text or "(없음)"}')
    else:
        set_cells(i, {'상태': '처리 중'})
        hist = history(all_rows, i, asker)
        job['prompt'] = f'지금: {now} (한국 시각)\n질문자: {asker}\n' + (f'앞선 대화:\n{hist}\n' if hist else '') + f'질문: {text}'
    return job


def finish(i, answer):
    """답을 그 행 오른쪽에 — 화면 답 먼저, 들을 문장은 음성 대기열로."""
    screen, spoken = split_answer(answer)
    set_cells(i, {'답변': screen[:45000], '답변 시각': g.now_kst(), '상태': '완료'})
    if spoken:
        q = os.path.join(ROOT, 'out', 'voice', 'queue')
        os.makedirs(q, exist_ok=True)
        with open(os.path.join(q, f'{i}.txt'), 'w', encoding='utf-8') as f:
            f.write(spoken)
    return spoken


def fail(i, msg):
    set_cells(i, {'답변': f'답을 만들지 못했어요 — {str(msg)[:300]}', '답변 시각': g.now_kst(), '상태': '오류'})


def voice_queue_once():
    """대기열(out/voice/queue/<행>.txt)의 들을 문장을 음성으로 만들어 드라이브에 올리고 「음성」 칸에 링크."""
    q = os.path.join(ROOT, 'out', 'voice', 'queue')
    if not os.path.isdir(q):
        return 0
    n = 0
    for f in sorted(os.listdir(q), key=lambda x: os.path.getmtime(os.path.join(q, x))):
        if not f.endswith('.txt'):
            continue
        path = os.path.join(q, f)
        row = int(f[:-4])
        try:
            t1 = time.time()
            made = make_voice(row, open(path, encoding='utf-8').read().strip())
            if made:
                set_cells(row, {'음성': made[0]})
                log(f'행 {row} 음성 {made[1].get("sec")}초 분량 · 만들기 {made[1].get("gen")}초 · 올리기까지 {time.time() - t1:.0f}초')
        except (Exception, SystemExit) as e:
            log(f'행 {row} 음성 실패: {e}')
        os.remove(path)
        n += 1
    return n


def handle(i, r, all_rows):
    """창 없는 판(launchd): 맡기 → claude -p → 답 → 음성."""
    t0 = time.time()
    try:
        job = claim(i, r, all_rows)
        answer, cost, turns = run_claude(job['prompt'], job['asker'], job['email'], 1200 if job['meeting'] else 600)
        finish(i, answer)
        log(f'행 {i} 완료 {time.time() - t0:.0f}초 · {turns}턴 · ${cost or 0:.3f} · {job["asker"]}: {job["question"][:50]}')
    except (Exception, SystemExit) as e:
        log(f'행 {i} 오류 {time.time() - t0:.0f}초: {e}')
        fail(i, e)
        return
    voice_queue_once()


LINK_SECONDS = int(os.environ.get('LINK_POLL_SECONDS', '180'))
_last_link = 0.0


def link_sync_maybe():
    """공장 연결이 켜져 있으면(sales-agent.json 의 factory_sheet_id) 몇 분마다 공장 「연결」 탭을 읽어 이슈 칸을 맞추고
    반영된 건에 [반영] 줄 · 고객 안내 초안을 쓴다(tools/link.py sync). 못 읽어도 질문 처리는 멈추지 않는다 — 다음 회차에 다시."""
    global _last_link
    if time.time() - _last_link < LINK_SECONDS:
        return
    _last_link = time.time()
    try:
        if not g.config().get('factory_sheet_id'):
            return
        import link
        n = link.sync()
        if n:
            log(f'공장 반영 알림 {n}건 — [반영] 줄 · 고객 안내 초안을 썼습니다(보내기는 사람)')
    except (Exception, SystemExit) as e:
        log(f'공장 연결 읽기 실패(다음 회차에 다시): {e}')


def todo_rows():
    _, rs = rows('질문')
    todo = [(i, r) for i, r in rs if str(r.get('질문') or r.get('첨부') or '').strip() and not str(r.get('상태') or '').strip()]
    # 짧은 질문을 먼저 — 긴 회의 녹음이 채팅을 오래 막지 않게
    todo.sort(key=lambda x: (bool(drive_id(x[1].get('첨부'))), x[0]))
    return todo, rs


def once():
    link_sync_maybe()
    todo, rs = todo_rows()
    for i, r in todo:
        handle(i, r, rs)
    return len(todo)


def headless_running():
    """창 없는 판(launchd)이 돌고 있으면 True — 같은 시트를 둘이 맡지 않게."""
    lock = open(os.path.join(ROOT, 'logs', 'poll.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(lock, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True


# ---------- 창 에이전트(init-sales-agent 스킬 — 그 Claude 창이 오케스트레이터) ----------
def cmd_wait(a):
    """다음 질문이 올 때까지 기다렸다가 맡고, 오케스트레이터가 할 일을 찍고 끝난다(없으면 「없음」)."""
    if headless_running():
        print('멈춤: 창 없는 폴링 에이전트(launchd)가 이 시트를 맡고 있습니다 — `sh poller/install.sh uninstall` 로 끈 뒤 다시.')
        sys.exit(2)
    end = time.time() + a.timeout
    while time.time() < end:
        link_sync_maybe()
        try:
            todo, rs = todo_rows()
        except SystemExit:
            time.sleep(15)
            continue
        if todo:
            i, r = todo[0]
            try:
                job = claim(i, r, rs)
            except (Exception, SystemExit) as e:
                log(f'행 {i} 맡기 실패: {e}')
                fail(i, e)
                continue
            os.makedirs(os.path.dirname(g.CURRENT), exist_ok=True)
            json.dump({'row': i, 'asker': job['asker'], 'email': job['email']}, open(g.CURRENT, 'w', encoding='utf-8'), ensure_ascii=False)
            log(f'행 {i} 맡음(창) · {job["asker"]}: {job["question"][:50]}')
            print(f'=== 질문 행 {i} ===')
            print(job['prompt'])
            print(f'=== 할 일: CLAUDE.md 대로 처리하고, 답(맨 끝 [음성] 포함)을 out/answers/{i}.md 에 써서 '
                  f'`python3 poller/poll.py answer {i} --file out/answers/{i}.md` (실패면 `python3 poller/poll.py fail {i} "까닭"`). '
                  f'그다음 다시 wait. ===')
            return
        time.sleep(INTERVAL)
    print('없음 — 새 질문이 없었습니다. 다시 기다리세요.')


def cmd_answer(a):
    answer = open(a.file, encoding='utf-8').read().strip()
    if not answer:
        g.die('답 파일이 비었습니다')
    spoken = finish(a.row, answer)
    if os.path.exists(g.CURRENT):
        os.remove(g.CURRENT)
    log(f'행 {a.row} 완료(창)')
    print(f'행 {a.row} 에 답을 적었습니다.' + (' 음성은 음성 담당(voiced)이 곧 만듭니다.' if spoken else ' (들을 문장 없음)'))


def cmd_voiced(a):
    """답 음성 담당 — 음성 모델을 올려 둔 채 대기열을 2초마다 본다(창 에이전트가 배경으로 띄움)."""
    lock = open(os.path.join(ROOT, 'logs', 'voiced.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('음성 담당이 이미 돌고 있습니다.')
        return
    speaker()
    print('음성 담당 준비됨 — 답 음성을 만들어 드라이브 「영업 음성」 폴더에 올립니다.', flush=True)
    while True:
        voice_queue_once()
        time.sleep(2)


def cmd_run(a):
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
    try:
        speaker()  # 음성 모델을 미리 올려 둔다(첫 답이 늦지 않게)
    except Exception as e:
        log('음성 서버를 못 띄움 — 답은 글로만:', e)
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


def main():
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    ap = argparse.ArgumentParser(description='영업 비서 폴링 에이전트')
    ap.add_argument('--once', action='store_true')  # (예전 꼴: 인자 없이 = run)
    sp = ap.add_subparsers(dest='cmd')
    p = sp.add_parser('run', help='창 없이 늘 돌기(launchd)'); p.add_argument('--once', action='store_true')
    p = sp.add_parser('wait', help='창 에이전트: 다음 질문 맡기'); p.add_argument('--timeout', type=int, default=540)
    p = sp.add_parser('answer', help='창 에이전트: 답 적기'); p.add_argument('row', type=int); p.add_argument('--file', required=True)
    p = sp.add_parser('fail', help='창 에이전트: 실패 적기'); p.add_argument('row', type=int); p.add_argument('msg')
    sp.add_parser('voiced', help='답 음성 담당(배경)')
    a = ap.parse_args()
    if a.cmd == 'wait':
        cmd_wait(a)
    elif a.cmd == 'answer':
        cmd_answer(a)
    elif a.cmd == 'fail':
        fail(a.row, a.msg)
        if os.path.exists(g.CURRENT):
            os.remove(g.CURRENT)
        print(f'행 {a.row} 에 실패를 적었습니다.')
    elif a.cmd == 'voiced':
        cmd_voiced(a)
    else:
        cmd_run(a)


if __name__ == '__main__':
    main()
