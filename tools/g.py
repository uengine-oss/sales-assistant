"""Google API 공통 — 토큰 · 호출 · 설정. 표준 라이브러리만 쓴다(설치할 것 없음).

토큰: ~/.config/sales-simple/token.json (0600, 이 PC 의 「에이전트 계정」 — 시트를 편집할 수 있는 구글 계정).
설정: <폴더>/sales-agent.json — 설치할 때 정해진 것(회사 · 시트 · 드라이브 폴더 · 목소리 · 웹페이지). init-sales-agent 스킬이 만든다.
      (예전 이름 config.json 도 읽는다)
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, 'sales-agent.json')
if not os.path.exists(CONFIG) and os.path.exists(os.path.join(ROOT, 'config.json')):
    CONFIG = os.path.join(ROOT, 'config.json')
TOKEN = os.environ.get('SALES_TOKEN') or os.path.expanduser('~/.config/sales-simple/token.json')
SHEETS = 'https://sheets.googleapis.com/v4/spreadsheets'
SCOPES = 'https://www.googleapis.com/auth/spreadsheets https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/drive.readonly openid email profile'

# 탭과 머리글 — 시트의 「형식」. 순서가 곧 칸 순서다.
TABS = {
    '질문': ['시각', '질문자', '질문', '상태', '답변', '답변 시각', '메일', '첨부', '음성'],
    '고객': ['고객명', '업종', '지역', '담당 영업', '고객 담당자', '연락처', '메모', '등록일'],
    '영업기회': ['고객명', '건명', '제품', '금액(원)', '단계', '확률(%)', '예상 계약월', '담당 영업', '다음 할 일', '수정일'],
    '영업활동': ['날짜', '고객명', '담당 영업', '유형', '내용', '다음 할 일'],
    '계약': ['고객명', '계약명', '제품', '계약금액(원)', '계약일', '검수일', '무상 종료일', '유지보수 금액(원/년)', '청구 주기', '다음 수금일', '메모'],
    '지원이력': ['날짜', '고객명', '요청 내용', '조치', '담당'],
    '이슈': ['등록일', '고객명', '이슈', '구분', '담당', '상태', '출처'],
    '회의록': ['날짜', '고객명', '제목', '요약', '녹음', '회의록 문서', '등록 결과', '올린 사람'],
    '변경기록': ['시각', '요청자', '탭', '행', '내용'],
    '설정': ['항목', '값'],
}
WIDE = ('질문', '답변', '내용', '요청 내용', '조치', '메모', '다음 할 일', '이슈', '요약', '등록 결과')
STAGES = ['발굴', '제안', '견적', '협상', '계약', '실주']


def die(msg):
    print('오류: ' + msg, file=sys.stderr)
    sys.exit(1)


def config():
    if not os.path.exists(CONFIG):
        die('sales-agent.json 이 없습니다 — 아직 설치 전입니다(/init-sales-agent)')
    return json.load(open(CONFIG, encoding='utf-8'))


def _save_token(t):
    os.makedirs(os.path.dirname(TOKEN), exist_ok=True)
    tmp = TOKEN + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(t, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, TOKEN)


def access_token():
    if not os.path.exists(TOKEN):
        die('토큰이 없습니다 — python3 tools/auth.py 로 이 PC 의 에이전트 계정을 한 번 로그인하세요')
    t = json.load(open(TOKEN))
    if t.get('access_token') and t.get('expires_at', 0) > time.time() + 120:
        return t['access_token']
    body = urllib.parse.urlencode({'client_id': t['client_id'], 'client_secret': t['client_secret'],
                                   'refresh_token': t['refresh_token'], 'grant_type': 'refresh_token'}).encode()
    with urllib.request.urlopen('https://oauth2.googleapis.com/token', body, timeout=30) as r:
        n = json.load(r)
    t['access_token'] = n['access_token']
    t['expires_at'] = int(time.time()) + int(n.get('expires_in', 3600))
    _save_token(t)
    return t['access_token']


def call(method, url, body=None, params=None, raw=None, headers=None, tries=4):
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params, doseq=True)
    for i in range(tries):
        h = {'Authorization': 'Bearer ' + access_token()}
        data = None
        if raw is not None:
            data = raw
        elif body is not None:
            data = json.dumps(body).encode()
            h['Content-Type'] = 'application/json'
        h.update(headers or {})
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = r.read().decode()
                return json.loads(txt) if txt else {}
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:400]
            if e.code in (429, 500, 502, 503) and i < tries - 1:
                time.sleep(2 ** i)
                continue
            die(f'{method} {url.split("?")[0]} → {e.code} {msg}')
        except urllib.error.URLError as e:
            if i < tries - 1:
                time.sleep(2 ** i)
                continue
            die(f'연결 실패: {e}')


def q(tab, rng=''):
    """'탭'!A1:F 꼴(탭 이름에 공백 · 한글이 있어도 되게 따옴표)."""
    return urllib.parse.quote(f"'{tab}'" + (f'!{rng}' if rng else ''), safe='')


def col(n):
    s = ''
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


CURRENT = os.path.join(ROOT, 'out', '.current.json')  # 창 에이전트가 지금 맡은 질문(poll.py wait 가 적고 answer · fail 이 지움)


def asker():
    """지금 질문한 사람 → (이름, 메일). 창 없는 판은 환경 변수(SALES_ASKER · SALES_ASKER_EMAIL), 창 에이전트는 out/.current.json."""
    if os.environ.get('SALES_ASKER'):
        return os.environ['SALES_ASKER'], os.environ.get('SALES_ASKER_EMAIL', '')
    try:
        c = json.load(open(CURRENT, encoding='utf-8'))
        return c.get('asker') or '직접', c.get('email') or ''
    except (FileNotFoundError, json.JSONDecodeError):
        return '직접', ''


def now_kst():
    return time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 9 * 3600))


def today_kst():
    return now_kst()[:10]


def upload(path, folder_id, mime='application/octet-stream', name=None):
    """파일 하나를 드라이브 폴더에 올린다(에이전트 계정, drive.file). → {'id', 'webViewLink'}"""
    import uuid
    meta = {'name': name or os.path.basename(path), 'parents': [folder_id]}
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta, ensure_ascii=False)}\r\n'
            f'--{b}\r\nContent-Type: {mime}\r\n\r\n').encode() + open(path, 'rb').read() + f'\r\n--{b}--\r\n'.encode()
    return call('POST', 'https://www.googleapis.com/upload/drive/v3/files', params={'uploadType': 'multipart', 'fields': 'id,webViewLink'},
                raw=body, headers={'Content-Type': f'multipart/related; boundary={b}'})
