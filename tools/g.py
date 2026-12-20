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
    '고객': ['고객명', '업종', '지역', '담당 영업', '고객 담당자', '연락처', '메모', '등록일', '고객 ID'],
    '영업기회': ['고객명', '건명', '제품', '금액(원)', '단계', '확률(%)', '예상 계약월', '담당 영업', '다음 할 일', '수정일', '단계 변경일', '문서', '영업기회 ID', '고객 ID'],
    '영업활동': ['날짜', '고객명', '담당 영업', '유형', '내용', '다음 할 일', '고객 ID'],
    '계약': ['고객명', '계약명', '제품', '계약금액(원)', '계약일', '검수일', '무상 종료일', '유지보수 금액(원/년)', '청구 주기', '다음 수금일', '메모', '고객 ID'],
    '지원이력': ['날짜', '고객명', '요청 내용', '조치', '담당', '고객 ID', '이슈 ID'],
    '이슈': ['등록일', '고객명', '이슈', '구분', '담당', '상태', '출처', '이슈 ID', '고객 ID', '영업기회 ID', 'change', '개발 상태'],
    '회의록': ['날짜', '고객명', '제목', '요약', '녹음', '회의록 문서', '등록 결과', '올린 사람', '고객 ID'],
    '수금': ['고객명', '건명', '회차', '금액(원)', '청구 예정일', '수금일', '상태', '문서'],
    '단계': ['순서', '단계', '구분', '확률(%)', '넘어갈 때 만들 문서', '스킬', '설명'],
    '단계기록': ['시각', '고객명', '건명', '영업기회 행', '이전 단계', '다음 단계', '만든 문서', '요청자'],
    '변경기록': ['시각', '요청자', '탭', '행', '내용'],
    '설정': ['항목', '값'],
}
WIDE = ('질문', '답변', '내용', '요청 내용', '조치', '메모', '다음 할 일', '이슈', '요약', '등록 결과', '문서', '만든 문서', '설명')
# 영업 단계 — 시트 「단계」 탭이 정본(회사마다 바꿈). 탭이 비었을 때 넣는 기본값.
#   구분: 영업(아직 수주 전 — 파이프라인 합계에 들어감) · 수주(계약 이후) · 종료
STAGE_TABLE = [
    [1, '리드', '영업', 10, '', '', '처음 알게 된 고객 · 건 — 회의 · 전화로 과제를 듣는다'],
    [2, '제안', '영업', 30, '제안서', 'proposal', '고객 과제에 맞춘 제안서를 보낸다'],
    [3, '협상', '영업', 60, '견적서', 'quote', '범위 · 수량 · 금액 · 조건을 맞춘다'],
    [4, '계약', '수주', 100, '계약서 초안', 'contract', '계약서를 날인하고 계약 탭에 올린다'],
    [5, '수금', '수주', 100, '세금계산서 발행 요청', 'billing', '계약금 · 중도금 · 잔금을 회차별로 청구한다'],
    [6, '유지보수', '수주', 100, '유지보수 안내', 'maintenance', '검수 뒤 무상 · 유상 유지보수를 안내한다'],
    [7, '갱신', '수주', 100, '갱신 안내 · 견적', 'renewal', '유지보수 만료 전에 갱신을 제안한다'],
    [8, '실주', '종료', 0, '', '', '경쟁사 선정 · 보류 등으로 끝난 건'],
]
STAGES = [r[1] for r in STAGE_TABLE]
# ID(약속 — 공장 연결 v1.22): 고객 CU-0001 · 영업기회 OP-0001 · 이슈 IS-0001(네 자리 이상 숫자). 이름 대신 ID 로 가리키고, git · 공장 문서에는 ID 만 쓴다.
ID_COLS = {'고객': ('고객 ID', 'CU'), '영업기회': ('영업기회 ID', 'OP'), '이슈': ('이슈 ID', 'IS')}
ID_FORMAT = r'^(CU|OP|IS)-\d{4,}$'
DEV_STATES = ['개발 요청됨', '개발 중', '반영됨', '버려짐']   # 이슈 「개발 상태」 칸 값
OLD_STAGES = {'발굴': '리드', '견적': '협상'}  # (예전 판 단계 이름 → 새 이름, migrate 가 바꿈)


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


def call(method, url, body=None, params=None, raw=None, headers=None, tries=5):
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
                # 429 = 분당 읽기 · 쓰기 한도(사용자 · 프로젝트마다) — 한도가 1분 단위라 길게 쉬고 다시
                time.sleep(min(60, 8 * 2 ** i) if e.code == 429 else 2 ** i)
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
