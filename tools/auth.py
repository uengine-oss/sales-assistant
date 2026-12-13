"""이 PC 의 에이전트 계정(시트를 편집할 구글 계정)을 한 번 로그인한다 → ~/.config/sales-simple/token.json

    python3 tools/auth.py --client-secret <데스크톱 OAuth 클라이언트 json>   # 브라우저가 열리면 계정 고르고 허용
    python3 tools/auth.py --copy <다른 도구의 token.json>                   # 이미 있는 토큰을 옮겨 쓰기

필요한 권한: 스프레드시트 읽기 · 쓰기, 이 도구가 만든 드라이브 파일(제안서 문서).
"""
import argparse, http.server, json, os, sys, time, urllib.parse, urllib.request, webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g


def copy(path):
    t = json.load(open(os.path.expanduser(path)))
    need = ['client_id', 'client_secret', 'refresh_token']
    if not all(t.get(k) for k in need):
        g.die('그 파일에는 client_id · client_secret · refresh_token 이 모두 있어야 합니다')
    g._save_token({k: t[k] for k in need} | {'account': t.get('account'), 'scope': t.get('scope')})
    g.access_token()
    print('토큰을 옮겼습니다 →', g.TOKEN)


def login(secret_path):
    c = json.load(open(os.path.expanduser(secret_path)))
    c = c.get('installed') or c.get('web') or c
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.update(dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query)))
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write('로그인 끝 — 이 창은 닫아도 됩니다.'.encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(('127.0.0.1', 0), H)
    redirect = f'http://127.0.0.1:{srv.server_port}/'
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
        'client_id': c['client_id'], 'redirect_uri': redirect, 'response_type': 'code', 'scope': g.SCOPES,
        'access_type': 'offline', 'prompt': 'consent select_account'})
    print('브라우저에서 계정을 고르고 허용하세요:\n' + url)
    webbrowser.open(url)
    while 'code' not in got and 'error' not in got:
        srv.handle_request()
    if 'error' in got:
        g.die('로그인 거절: ' + got['error'])
    body = urllib.parse.urlencode({'code': got['code'], 'client_id': c['client_id'], 'client_secret': c['client_secret'],
                                   'redirect_uri': redirect, 'grant_type': 'authorization_code'}).encode()
    with urllib.request.urlopen('https://oauth2.googleapis.com/token', body, timeout=30) as r:
        t = json.load(r)
    g._save_token({'client_id': c['client_id'], 'client_secret': c['client_secret'], 'refresh_token': t['refresh_token'],
                   'access_token': t['access_token'], 'expires_at': int(time.time()) + int(t.get('expires_in', 3600)),
                   'scope': t.get('scope')})
    print('로그인했습니다 →', g.TOKEN)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--client-secret')
    ap.add_argument('--copy')
    a = ap.parse_args()
    if a.copy:
        copy(a.copy)
    elif a.client_secret:
        login(a.client_secret)
    else:
        ap.print_help()
