---
name: sales-assistant-setup
description: 구글 시트 하나로 도는 영업 비서(휴대폰 웹페이지 채팅 + 이 맥의 폴링 에이전트 + 회의 녹음 자동 등록)를 설치하거나 다른 회사로 옮긴다. 기존 영업 엑셀을 시트로 옮기고, 팀원을 추가하는 일도 한다. 「영업 비서 깔아 줘」, 「우리 회사 엑셀로 영업 비서 만들어 줘」, 「영업 비서를 ○○에 옮겨 줘」, 「팀원 추가해 줘」, 「영업 비서 안 돼」 같은 요청에 쓴다. 폴링 에이전트가 넘긴 채팅 질문에는 쓰지 않는다.
---

# 영업 비서 설치 · 옮기기

이 폴더(저장소)가 곧 영업 비서다. 설치는 아래 순서대로 하고, 단계마다 무엇을 했는지 사용자에게 한 줄씩 알린다. 사람이 해야 하는 일(구글 로그인 허용 · 콘솔)은 무엇을 어디서 누르는지 정확히 말하고 기다린다.

**지킬 것**: 토큰 · 클라이언트 비밀 파일 · `config.json` 내용을 화면에 출력하지 않는다. 팀원에게 권한을 주거나 메일을 쓰는 일은 사용자가 준 메일 주소로만, 하기 전에 확인받는다. 엑셀 값이 애매하면 고치지 말고 목록으로 묻는다.

## 1. 준비물 확인

`python3 --version` · `uv --version` · `claude --version` · `ffmpeg -version` — 없으면 `brew install uv ffmpeg` 를 안내한다. 이 맥은 Apple Silicon 이어야 한다(받아쓰기가 MLX).

받아쓰기 · 엑셀 읽기 환경: `uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python mlx-whisper openpyxl`
(첫 받아쓰기 때 Whisper 모델 약 1.6GB 를 받는다.)

## 2. 에이전트 계정 로그인(한 번)

폴링 에이전트가 시트를 읽고 쓰는 구글 계정이다(회사 공용 계정을 권함). 구글 OAuth **데스크톱** 클라이언트 JSON 이 필요하다.
- 없으면 사람에게 안내: Google Cloud 콘솔 → 프로젝트 만들기 → 「API 및 서비스」에서 Google Sheets API · Google Drive API 사용 → OAuth 동의 화면(회사 Workspace 면 「내부」) → 사용자 인증 정보 → OAuth 클라이언트 ID → 애플리케이션 유형 「데스크톱 앱」 → JSON 다운로드.
- `python3 tools/auth.py --client-secret <JSON 경로>` → 브라우저가 열리면 사람이 계정을 고르고 「허용」. 창이 안 보이면 출력된 주소를 브라우저에 붙여 넣으라고 알린다.
- 이 맥에 이미 로그인해 둔 토큰(`~/.config/sales-simple/token.json`)이 있으면 이 단계는 건너뛴다(같은 에이전트 계정을 씀 — 확인은 `python3 -c "import sys; sys.path.insert(0, 'tools'); import g; g.access_token(); print('ok')"`).
- 다른 도구의 같은 계정 토큰을 옮겨 쓰려면 `python3 tools/auth.py --copy <token.json>`(client_id · client_secret · refresh_token 이 든 파일).

## 3. 시트 만들기

- 새로: `python3 tools/sheet.py init --title "<회사> 영업 관리"` (시연이면 `--seed` — 가상 회사 가나소프트 데이터)
- 이미 있으면(다시 설치 · 판 올림): `python3 tools/sheet.py migrate` — 빠진 탭 · 칸만 더하고 데이터는 건드리지 않는다.
- 이때 드라이브에 「영업 회의록」 폴더(회의 녹음을 올리는 곳)가 생기고 「설정」 탭에 적힌다.

## 4. 회사에 맞추기

`CLAUDE.md` 첫 문단의 회사 이름과 하는 일, 스킬들의 예시 제품 이름(가나 DRM 등)을 사용자에게 받은 사실로 바꾼다. 제품 소개 · 가격표 자료가 있으면 읽고 제품 이름만 맞춘다(없는 사실을 보태지 않음).

## 5. 기존 엑셀 옮기기(있으면)

1. `.venv/bin/python tools/peek.py <파일>` — 시트마다 머리글 · 앞 행을 본다.
2. 엑셀 시트 → 장부 탭 맞춤표를 만들어 사용자에게 보여 주고 확인받는다(예: 「고객현황」 → 고객, 「영업기회」 → 영업기회, 「계약」 + 「유지보수」 → 계약, CS 내보내기 → 지원이력). 맞는 탭이 없는 내용은 버리지 말고 「메모」 칸으로 갈지 묻는다.
3. `.venv/bin/python tools/peek.py <파일> --sheet <시트> --header-row <N> --jsonl out/import/<시트>.jsonl` 로 뽑고, `out/import/convert.py` 를 써서 칸 이름을 탭 머리글로 바꾸고 값을 정리한다 — 날짜 `YYYY-MM-DD`, 예상 계약월 `YYYY-MM`, 금액은 원 단위 숫자(「1.5억」 · 「85,000,000」 → 숫자), 확률은 0~100(「0.3」 · 「30%」 → 30), 단계는 발굴 · 제안 · 견적 · 협상 · 계약 · 실주 중 하나(다른 이름은 사용자에게 어디로 보낼지 묻는다). 정리하지 못한 값은 `out/import/확인필요.md` 에 원본 그대로 모은다.
4. `python3 tools/sheet.py add-many <탭> out/import/<탭>.jsonl`
5. 대조해 보고한다: 원본 행 수 = 들어간 행 수, 금액 칸 합계(원본 vs 시트 — `sheet.py read <탭> --json` 으로 코드가 더한다), 확인 필요 목록.

## 6. 폴링 에이전트 켜기

`sh poller/install.sh` → launchd 가 로그인할 때마다 띄우고 멈추면 다시 띄운다. 확인:
`python3 tests/ask.py "담당자별 영업 현황 알려줘"` → 30초 뒤 `python3 tools/sheet.py read 질문 --limit 1` 에 답이 달렸는지. 안 되면 `logs/poll.log` 를 본다. 시험한 줄은 사용자가 원하면 시트에서 지우라고 안내한다.

## 7. 웹페이지 열기

- 유엔진이 올려 둔 페이지(uengine.org 계정만 로그인): `https://www.uengine.org/sales-assistant/?sheet=<시트 ID>` — 이 링크를 팀원에게 주면 첫 화면에서 그 시트가 열린다.
- 다른 회사: `web/` 폴더를 그 회사가 쓸 주소(GitHub Pages 등)에 올리고, `web/index.html` 의 `SALES_CONFIG` 두 줄(clientId · domain)을 그 회사 OAuth **웹** 클라이언트로 바꾼다. 콘솔: OAuth 클라이언트 ID → 「웹 애플리케이션」 → 승인된 자바스크립트 원본에 페이지 주소(https://… 까지), 아이폰 홈 화면 앱으로 쓰면 승인된 리디렉션 URI 에 페이지 주소 그대로.
- 휴대폰: 페이지를 열고 공유 → 「홈 화면에 추가」(아이폰 사파리) · 메뉴 → 「앱 설치」(안드로이드 크롬).

## 8. 팀원 추가

`python3 tools/sheet.py share <메일>` — 시트와 「영업 회의록」 폴더에 편집 권한(알림 메일 없음). 그다음 7의 링크를 전한다.

## 9. 끝 보고

시트 이름 · 페이지 링크 · 폴링 에이전트 상태 · 엑셀 대조 결과(행 수 · 합계 · 확인 필요 건수) · 사람이 남은 일(팀원 공유, 휴대폰 홈 화면 추가)을 짧게.

## 안 될 때

| 증상 | 볼 곳 |
|---|---|
| 답이 안 달림 | `logs/poll.log`, `launchctl print gui/$(id -u)/org.uengine.sales-assistant.<폴더 이름>` |
| 「명령이 승인되지 않아」 답 | `poller/permissions.json` 의 allow 목록(폴링 에이전트가 claude -p 에 그대로 넘김) |
| 페이지에서 「시트를 열 수 없어요」 | 그 계정에 시트 공유가 안 됨 → 8 |
| 회의 녹음 「폴더에 올릴 권한이 없어요」 | 「영업 회의록」 폴더 공유 → 8 |
| 받아쓰기 실패 | `.venv` 에 mlx-whisper, `ffmpeg` 설치 여부 |
