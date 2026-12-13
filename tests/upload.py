"""시험용 — 웹페이지가 하듯 녹음 파일을 「영업 회의록」 폴더에 올리고 링크를 찍는다(에이전트 계정으로).
    python3 tests/upload.py <파일>
"""
import json, mimetypes, os, sys, uuid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import g
from sheet import setting
path = sys.argv[1]
meta = {'name': os.path.basename(path), 'parents': [setting('회의록 폴더')]}
b = uuid.uuid4().hex
body = (f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta, ensure_ascii=False)}\r\n'
        f'--{b}\r\nContent-Type: {mimetypes.guess_type(path)[0] or "audio/mp4"}\r\n\r\n').encode() + open(path, 'rb').read() + f'\r\n--{b}--\r\n'.encode()
f = g.call('POST', 'https://www.googleapis.com/upload/drive/v3/files', params={'uploadType': 'multipart', 'fields': 'id,webViewLink'}, raw=body,
           headers={'Content-Type': f'multipart/related; boundary={b}'})
print(f['webViewLink'])
