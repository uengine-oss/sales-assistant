"""마크다운 파일 → 구글 문서(드라이브가 바로 변환). 제안서 · 응대 자료를 문서로 남길 때 쓴다.

    python3 tools/doc.py out/제안서-한결정밀.md --title "한결정밀 DRM 확장 제안서(초안)"

문서는 에이전트 계정 드라이브의 「영업 문서」 폴더에 생기고, 질문한 사람(환경 변수 SALES_ASKER_EMAIL)이
에이전트 계정과 다르면 그 사람에게 편집 권한을 준다(알림 메일은 보내지 않음). 출력: 문서 링크.
"""
import argparse, json, os, sys, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g

DRIVE = 'https://www.googleapis.com/drive/v3/files'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'


def folder():
    cfg = g.config()
    if cfg.get('docs_folder'):
        return cfg['docs_folder']
    f = g.call('POST', DRIVE, body={'name': '영업 문서', 'mimeType': 'application/vnd.google-apps.folder'})
    cfg['docs_folder'] = f['id']
    json.dump(cfg, open(g.CONFIG, 'w'), ensure_ascii=False, indent=1)
    return f['id']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--title', required=True)
    a = ap.parse_args()
    md = open(a.md, encoding='utf-8').read()
    meta = {'name': a.title, 'mimeType': 'application/vnd.google-apps.document', 'parents': [folder()]}
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta, ensure_ascii=False)}\r\n'
            f'--{b}\r\nContent-Type: text/markdown; charset=UTF-8\r\n\r\n{md}\r\n--{b}--\r\n').encode()
    f = g.call('POST', UPLOAD, params={'uploadType': 'multipart', 'fields': 'id,webViewLink'}, raw=body,
               headers={'Content-Type': f'multipart/related; boundary={b}'})
    who = os.environ.get('SALES_ASKER_EMAIL', '').strip()
    me = g.call('GET', 'https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'})['user']['emailAddress']
    if who and who.lower() != me.lower():
        g.call('POST', f'{DRIVE}/{f["id"]}/permissions', params={'sendNotificationEmail': 'false'},
               body={'type': 'user', 'role': 'writer', 'emailAddress': who})
    print(f['webViewLink'])


if __name__ == '__main__':
    main()
