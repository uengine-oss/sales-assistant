---
name: init-sales-agent
description: 영업 에이전트(영업 비서)를 연다 — 설치돼 있으면 곧바로 실행하고, 처음이면 몇 가지만 물어 설치한 뒤 실행한다. 실행하면 이 Claude 창이 곧 에이전트가 되어 구글 시트 「질문」 탭을 지켜보며 휴대폰 웹페이지의 질문 · 회의 녹음에 답한다. 「영업 에이전트 열어 줘」, 「영업 에이전트 켜 줘」, 「영업 비서 시작」, 「/init-sales-agent」, 「영업 비서 깔아 줘」, 「우리 회사 엑셀로 영업 에이전트 만들어 줘」, 「영업 에이전트 멈춰」, 「팀원 추가해 줘」에 쓴다.
---

# 영업 에이전트 열기 — 설치와 실행이 하나

설치와 실행을 따로 하지 않는다. 설정 파일 `sales-agent.json`이 있으면 확인만 하고 바로 실행하고, 없으면 몇 가지를 물어 설치한 뒤 실행한다. 실행하면 **이 창이 오케스트레이터**다. 질문이 오면 `CLAUDE.md`와 스킬들(customer · activity · status · proposal · meeting)로 처리하고, 답을 시트에 적는다.

**지킬 것**: 토큰 · 클라이언트 비밀 파일 · `sales-agent.json` 내용을 그대로 화면에 찍지 않는다(시트 링크는 알려 줘도 된다). 팀원 공유는 사용자가 준 메일로만, 하기 전에 확인받는다. 엑셀 값이 애매하면 고치지 말고 목록으로 묻는다.

## 0. 설치돼 있나

```bash
python3 -c "import sys, os; sys.path.insert(0, 'tools'); import g; print('설정', os.path.exists(g.CONFIG), '· 토큰', os.path.exists(g.TOKEN))"
```

- 둘 다 True → 이미 설치됨. 실행 전에 두 가지만 맞춘다(묻지 않음):
  - 환경: `.venv/bin/python -c "import mlx_whisper, mlx_audio, soundfile, openpyxl"` 가 실패하면 1-2의 설치 명령을 돌린다(예전 판에서 올라온 경우).
  - 시트 형식: `python3 tools/sheet.py migrate` — 빠진 탭 · 칸 · 드라이브 폴더만 더하고 데이터는 건드리지 않는다.
  그다음 **2. 실행**
- 아니면 → **1. 설치**

## 1. 설치(처음 한 번)

### 1-1. 물을 것 — 한 번에 묻는다(이미 말한 것은 다시 묻지 않음)

1. 회사 이름, 하는 일 한 줄, 주요 제품 이름, 영업 대표 이름들
2. 기존 영업 엑셀이 있나? 있으면 파일 경로. 없으면 ① 빈 장부로 시작 ② 표준 양식(`templates/영업관리_양식.xlsx`)을 받아 채운 뒤 다시 ③ 시연용 가상 데이터(가상 회사 가나소프트)
3. 에이전트가 쓸 구글 계정(회사 공용 계정 권장) — 로그인 창에서 고른다
4. 휴대폰 웹페이지: 유엔진이 올려 둔 페이지(uengine.org 계정만 로그인) / 우리 회사 주소에 따로 올림

### 1-2. 준비물

`python3 --version` · `uv --version` · `claude --version` · `ffmpeg -version`, Apple Silicon 맥인지(`uname -m` → arm64). 없으면 `brew install uv ffmpeg` 를 안내한다.
받아쓰기 · 음성 · 엑셀 환경: `uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python mlx-whisper mlx-audio==0.6.10 soundfile openpyxl`
(처음 받아쓰기 · 음성 때 모델을 받는다 — Whisper 약 1.6GB, Qwen3-TTS 약 4GB.)

### 1-3. 에이전트 계정 로그인

- `~/.config/sales-simple/token.json` 이 이미 있으면 건너뛴다(`python3 -c "import sys; sys.path.insert(0, 'tools'); import g; g.access_token(); print('ok')"`).
- 없으면 구글 OAuth **데스크톱** 클라이언트 JSON 이 필요하다. 없으면 사람에게 안내: Google Cloud 콘솔 → 프로젝트 만들기 → 「API 및 서비스」에서 Google Sheets API · Google Drive API 사용 → OAuth 동의 화면(회사 Workspace 면 「내부」) → 사용자 인증 정보 → OAuth 클라이언트 ID → 「데스크톱 앱」 → JSON 다운로드.
- `python3 tools/auth.py --client-secret <JSON 경로>` → 브라우저에서 사람이 계정을 고르고 「허용」. 창이 안 보이면 찍힌 주소를 브라우저에 붙여 넣으라고 알린다.

### 1-4. 회사 정보와 설정 파일

- `company.md` — `templates/company_양식.md` 틀에 1-1에서 들은 것만 채운다(오케스트레이터와 제안서 스킬이 읽음).
- `sales-agent.json` — 설치하면서 정해진 것을 적는다. 시트를 만들면 `sheet_id` · `url` · `sheet_title` 이 저절로 더해지고, 제안서를 처음 만들 때 `docs_folder` 가 더해진다.

```json
{
  "company": "가나소프트",
  "web_url": "https://www.uengine.org/sales-assistant/",
  "voice": {"ref_audio": "<기준 녹음 wav — 없으면 이 칸을 빼고 기본 목소리>", "ref_text_file": "<그 대본 txt>"}
}
```

### 1-5. 시트 만들기

`python3 tools/sheet.py init --title "<회사> 영업 관리"` (시연용 가상 데이터면 `--seed`). 장부 탭 · 「질문」 탭 · 「설정」 탭, 드라이브 「영업 회의록」(웹페이지가 녹음을 올림) · 「영업 음성」(답 음성) 폴더가 생긴다.

### 1-5b. ID 칸 · 소프트웨어 공장 연결(선택)

- 새로 만든 시트는 고객 · 영업기회 · 이슈 ID 칸이 이미 있고 새 행에 저절로 번호가 붙는다. **예전에 만든 시트**는 `python3 tools/sheet.py migrate`(칸만 더함) → `python3 tools/ids.py migrate`(계획만 보여 줌, 시트를 고치지 않음)를 보여 주고, 사람이 확인하면 `python3 tools/ids.py migrate --apply`(빈 ID 칸만 채움 — 이미 있는 값 · 다른 칸은 그대로, 지우는 것 없음). 같은 이름의 고객이 둘이거나 이름이 맞지 않는 행은 비워 두고 보고한다.
- **소프트웨어 공장(change 보드)을 쓰는 회사만** 물어본다: 공장 시트 주소와 이 에이전트 계정이 그 시트를 볼 수 있는지. 켜기: `python3 tools/link.py setup <공장 시트 주소> [--repo <저장소 약칭>]`(`sales-agent.json` 에 `factory_sheet_id` 를 적고 「설정」 탭 「공장 연결」=켬 — 웹페이지가 이것을 보고 「개발로 보내기」 단추를 보인다).
- 공장 쪽에서 할 일(공장 주인에게 전한다): ① 공장 시트 「역할」 탭에 영업 담당 메일마다 한 줄 + `sales` 칸 체크(`sales` 는 새 요청 · 피드백만 된다) ② 이 에이전트 계정도 「역할」 탭에 `sales` 로 넣는다(공장의 `domain_edit` 가 켜져 있으면 그 사람들이 「영업 받은 사건」 탭만 편집자가 된다 — 공장 「받은 사건」 탭은 편집하지 못한다) ③ 공장 약속 판 v1.22 이상(「연결」 탭을 수집기가 만든다). 에이전트 계정에는 공장 시트 보기 권한이 필요하다.
- 끄려면 `sales-agent.json` 에서 `factory_sheet_id` 를 지운다.

### 1-6. 엑셀 옮기기(있으면)

1. `.venv/bin/python tools/peek.py <파일>` — 시트마다 머리글과 앞 행을 본다. 표준 양식(`templates/영업관리_양식.xlsx`)과 머리글이 같으면 그대로 옮긴다.
2. 다르면 엑셀 시트 → 장부 탭 맞춤표를 보여 주고 확인받는다(예: 「고객현황」 → 고객, 「계약」 + 「유지보수」 → 계약). 맞는 칸이 없는 값은 버리지 말고 「메모」로 갈지 묻는다.
3. `.venv/bin/python tools/peek.py <파일> --sheet <시트> --header-row <N> --jsonl out/import/<시트>.jsonl` 로 뽑고, `out/import/convert.py` 를 써서 칸 이름을 장부 머리글로 바꾸고 값을 정리한다 — 날짜 `YYYY-MM-DD`, 예상 계약월 `YYYY-MM`, 금액은 원 단위 숫자, 확률 0~100, 단계는 발굴 · 제안 · 견적 · 협상 · 계약 · 실주 중 하나(다른 이름은 묻는다). 정리하지 못한 값은 `out/import/확인필요.md` 에 원본 그대로.
4. `python3 tools/sheet.py add-many <탭> out/import/<탭>.jsonl`
5. 대조해 보고한다: 원본 행 수 = 들어간 행 수, 금액 칸 합계(원본 vs `sheet.py read <탭> --json` — 코드로 더함), 확인 필요 건수.

엑셀이 없고 ②를 골랐으면 `cp .claude/skills/init-sales-agent/templates/영업관리_양식.xlsx ~/Downloads/` 로 건네고, 채운 뒤 「영업 에이전트 열어 줘, 엑셀은 ~/Downloads/영업관리_양식.xlsx」라고 하면 된다고 알린다.

### 1-7. 설치 끝 보고 → 곧바로 2. 실행

시트 이름과 링크, 웹페이지 링크(`<web_url>?sheet=<sheet_id>`), 엑셀 대조 결과, 사람이 남은 일(팀원 공유 · 휴대폰 홈 화면 추가)을 짧게. 다른 회사 주소에 올릴 때는 `web/` 폴더를 그 주소(GitHub Pages 등)에 올리고 `web/index.html` 의 `SALES_CONFIG`(clientId · domain)를 그 회사 OAuth **웹** 클라이언트로 바꾼다(승인된 자바스크립트 원본 = 페이지 주소, 아이폰 홈 화면 앱이면 승인된 리디렉션 URI 에도 같은 주소).

## 2. 실행 — 이 창이 곧 에이전트

1. **한 시트에 에이전트 하나.** 이 폴더의 창 없는 판(launchd)만 본다: `launchctl list | grep "org.uengine.sales-assistant.$(basename "$PWD")$"` — 있으면 알리고 `sh poller/install.sh uninstall` 로 끈다. 다른 폴더(다른 회사 · 다른 시트)의 에이전트는 건드리지 않는다. 없으면 「껐다」고 말하지 않는다.
2. **음성 담당을 배경으로 띄운다**: Bash `run_in_background` 로 `python3 poller/poll.py voiced` — 답 음성(이 맥의 Qwen3-TTS)을 만들어 드라이브 「영업 음성」에 올리고 「음성」 칸에 링크를 적는다. 이미 돌고 있으면 바로 끝난다(괜찮다).
3. **첫 보고(한 번)**: 시트 이름, 웹페이지 링크, 「이 창을 열어 두는 동안 답합니다 — 창을 닫거나 맥이 잠들면 멈춥니다. 멈추려면 『멈춰』」.
4. **반복**
   1. Bash `run_in_background` 로 `python3 poller/poll.py wait --timeout 540` — 다음 질문을 기다렸다가 맡고(상태 「처리 중」, 회의 녹음이면 받아쓰기까지) 할 일을 찍고 끝난다.
   2. 끝났다는 알림이 오면 출력을 읽는다.
      - 「없음」 → 1로.
      - 「=== 질문 행 N ===」 → 그 아래가 질문이다. `CLAUDE.md` 대로 스킬을 골라 처리하고, 답(맨 끝 `[음성]` 포함)을 `out/answers/N.md` 에 쓴 뒤 `python3 poller/poll.py answer N --file out/answers/N.md`. 막히면 `python3 poller/poll.py fail N "까닭"`. (시트에 쓰는 기록의 요청자는 wait 가 적어 둔 질문자로 저절로 남는다.)
      - 「멈춤: 창 없는 …」 → 1번으로.
   3. 채팅에 한 줄: `행 N · 질문자 · 질문 앞부분 → 한 일(등록 · 문서) · 걸린 시간`.
   4. 1로 돌아간다. 사람이 「멈춰」라고 하기 전에는 끝내지 않는다.
5. 사람이 이 창에 직접 말하면(질문 · 고치기 · 상태) 그것도 같은 규칙으로 처리하고, 끝나면 반복으로 돌아간다.

## 3. 멈추기 · 상태

- 「멈춰」: 배경 작업(`wait` · `voiced`)을 TaskStop 으로 멈추고 「멈췄습니다 — 다시 열려면 『영업 에이전트 열어 줘』」.
- 「상태」: 오늘 처리한 질문 수와 걸린 시간(`logs/poll.log`), 기다리는 질문(`python3 tools/sheet.py read 질문 --limit 5`).

## 4. 팀원 추가

`python3 tools/sheet.py share <메일>` — 시트 · 「영업 회의록」 폴더 편집, 「영업 음성」 폴더 보기 권한(알림 메일 없음). 그다음 웹페이지 링크를 전한다.

## 5. 창 없이 늘 돌리기(선택)

창을 닫아도, 맥을 다시 켜도 답하게 하려면 `sh poller/install.sh` — launchd 가 질문마다 `claude -p` 를 띄운다(허용 목록 `poller/permissions.json`). 끄기 `sh poller/install.sh uninstall`. 둘(창 · launchd)을 함께 켜지 않는다.

## 6. 안 될 때

| 증상 | 볼 곳 |
|---|---|
| 답이 안 달림 | 이 창이 열려 있나, `logs/poll.log` |
| 음성이 안 생김 | `logs/speak.err`, `.venv` 에 mlx-audio · soundfile |
| 페이지에서 「시트를 열 수 없어요」 | 그 계정에 시트 공유 → 4 |
| 회의 녹음 「폴더에 올릴 권한이 없어요」 | 「영업 회의록」 폴더 공유 → 4 |
| 받아쓰기 실패 | `.venv` 에 mlx-whisper, `ffmpeg` |

## 영업 단계표(시트 「단계」 탭)

설치하면 기본 단계표(리드 → 제안 → 협상 → 계약 → 수금 → 유지보수 → 갱신, 실주)가 들어간다. 회사 흐름이 다르면 사람이 시트에서 고치거나 이 창에 말로 고치게 한다(예: 「제안과 협상 사이에 PoC 단계를 넣고, 넘어갈 때 PoC 계획서를 만들어」 → 단계표 한 줄 + 문서 스킬 하나 + 양식 하나). 휴대폰 보드의 열 · `pipeline` · `report.py` 가 모두 이 표를 따른다.

## 양식(templates/)

| 파일 | 쓰임 |
|---|---|
| `영업관리_양식.xlsx` | 장부 탭과 같은 머리글 + 예시 두 줄 + 작성 안내 — 엑셀이 없는 회사가 채워 넣는 표준 양식(다시 만들기: `make_xlsx.py`) |
| `제안서_양식.md` · `견적서_양식.md` · `계약서_양식.md` · `계산서요청_양식.md` · `유지보수안내_양식.md` · `갱신안내_양식.md` | 단계마다 만드는 문서(proposal · quote · contract · billing · maintenance · renewal 스킬)가 따르는 틀 — 회사마다 고쳐 쓴다 |
| `회의록_양식.md` | 회의 녹음 스킬이 따르는 회의록 틀 |
| `company_양식.md` | 설치할 때 company.md 를 만드는 틀 |
