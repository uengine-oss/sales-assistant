# 영업 비서 — 구글 시트 하나로

영업 대표가 휴대폰 웹페이지에서 묻고, 사무실 맥의 Claude Code 창이 구글 시트를 읽고 써서 답합니다. 답은 글로 먼저 오고, 몇 초 뒤 맥에서 만든 음성(Qwen3-TTS)이 드라이브를 거쳐 앱에서 재생됩니다. 고객 회의 녹음을 올리면 받아써서 고객 · 이슈 · 영업기회 · 활동을 알아서 등록하고 회의록 문서를 만듭니다.

- **데이터베이스 = 구글 시트 하나.** 고객 · 영업기회 · 영업활동 · 이슈 · 계약 · 지원이력 · 회의록 탭, 그리고 채팅이 오가는 「질문」 탭(한 줄 = 질문 + 답 + 음성).
- **서버 · 앱 키 · Apps Script 없음.** 웹페이지는 구글 로그인으로 *보는 사람 자신의 시트 권한*을 그대로 씁니다. 시트를 공유받은 사람만 들어옵니다.
- **오케스트레이터 = 열어 둔 Claude Code 창 하나 + 스킬.** 고객 등록(`customer`) · 영업활동(`activity`) · 영업현황(`status`) · 회의 녹음(`meeting`) · 영업 단계 넘기기(`pipeline`) · 단계별 문서(`proposal` 제안서 · `quote` 견적서 · `contract` 계약서 · `billing` 계산서 요청 · `maintenance` 유지보수 안내 · `renewal` 갱신 안내).
- **영업 단계 칸반.** 리드 → 제안 → 협상 → 계약 → 수금 → 유지보수 → 갱신 — 휴대폰 「보드」에서 카드의 「▸ 다음 단계」를 누르면 그 단계의 문서를 스킬이 만들고 단계 · 단계기록을 남깁니다. 단계표는 시트 「단계」 탭(회사마다 바꿈).
- **음성 · 받아쓰기는 맥 안에서.** Whisper(MLX)로 받아쓰고 Qwen3-TTS로 말합니다 — 음성이 외부 서비스로 나가지 않습니다.

```text
[휴대폰 웹페이지] ── 구글 로그인(내 시트 권한) ──▶ 구글 시트 ◀── 질문을 맡고 답을 적음 ── [맥의 Claude Code 창 = 영업 에이전트]
   채팅 · 🎙 회의 녹음 · 장부 · 🔊 답 음성           「질문」 탭: 질문 | … | 답 | 음성         ├ poll.py wait · answer
        ▲                                                                                    ├ poll.py voiced(Qwen3-TTS)
        └──────── 드라이브 「영업 음성」 ◀────────────────────────────────────────────────────┘ └ CLAUDE.md + 스킬
```

## 설치 — 한 줄로

```bash
git clone https://github.com/uengine-oss/sales-assistant.git && cd sales-assistant && claude "영업 에이전트 열어 줘"
```

저장소를 내려받고 해당 폴더에서 Claude Code를 연 뒤, 「영업 에이전트 열어 줘」라는 요청까지 한 번에 보냅니다. 직접 할 일은 두 가지뿐입니다.

1. Claude Code가 「이 폴더를 믿습니까?」라고 물으면 **Yes, I trust this folder**(시트 도구 몇 개를 별도 확인 없이 사용할 수 있도록 미리 허용해 둔 폴더입니다).
2. 처음 실행하면 네 가지에 답합니다 — 회사 · 제품 · 영업 대표, 기존 엑셀(없으면 빈 장부 · 표준 양식 · 시연용 가상 데이터), 에이전트 구글 계정(로그인 창에서 「허용」 한 번), 휴대폰 웹페이지 주소. 시연만 해 보려면 「③ 가나소프트 시연용, 나머지는 기본값」.

다음부터는 그 폴더에서 `claude "영업 에이전트 열어 줘"`(또는 창에서 `/init-sales-agent`) — 설정이 있으면 추가 질문 없이 바로 실행합니다.

준비물: Apple Silicon 맥, [Claude Code](https://claude.com/claude-code), git, Python 3, `uv` · `ffmpeg`(`brew install uv ffmpeg`), 구글 계정(회사 공용 권장), 구글 OAuth 클라이언트(데스크톱 1개 · 웹 1개 — 스킬이 콘솔에서 누를 곳을 안내).

## 시작하기 — 설치와 실행이 하나

이미 받은 폴더라면 Claude Code 창을 열고 이렇게 말합니다.

```text
영업 에이전트 열어 줘
```

(또는 `/init-sales-agent`.) 처음이면 몇 가지(회사 · 제품 · 영업 대표, 기존 엑셀, 에이전트 구글 계정, 웹페이지 주소)만 묻고 설치한 뒤 바로 실행하고, 이미 설치돼 있으면 묻지 않고 실행합니다. 실행하면 **그 창이 곧 에이전트**입니다 — 창을 열어 두는 동안 「질문」 탭을 지켜보며 답합니다(「멈춰」로 멈춤). 설치하면서 정해진 것은 `sales-agent.json`(회사 · 시트 · 드라이브 폴더 · 목소리 · 웹페이지)과 `company.md`(회사 · 제품)에 남습니다. 자세한 순서는 [.claude/skills/init-sales-agent/SKILL.md](.claude/skills/init-sales-agent/SKILL.md).

스킬 안 양식(`.claude/skills/init-sales-agent/templates/`): 표준 영업관리 엑셀(`영업관리_양식.xlsx` — 엑셀이 없는 회사는 여기에 채움), 제안서 양식, 회의록 양식, 회사 정보 틀.


## 고객 · 이슈 ID와 소프트웨어 공장 연결(선택)

- **ID**: 고객 `CU-0001` · 영업기회 `OP-0001` · 이슈 `IS-0001`. 새 행에는 `sheet.py add` 가 저절로 번호를 붙이고(여러 탭의 「고객 ID」 가 같은 고객을 가리킴), 웹페이지 카드에 ID 칩으로 보입니다. 이름 글자로 잇던 것을 ID 로 바꿔 같은 이름의 고객도 구분하고, 개발 쪽(공장 문서 · git)에는 이름 없이 ID 만 나가게 합니다.
- **예전 시트에 ID 매기기** — 지우는 것 없이 빈 ID 칸만 채웁니다.
  ```bash
  python3 tools/sheet.py migrate               # ID 칸 머리글만 더함(있는 칸 · 데이터는 그대로)
  python3 tools/ids.py migrate                 # 계획만 — 시트를 고치지 않고 채울 칸 · 건너뛸 행(같은 이름의 고객이 둘이거나 이름이 안 맞는 행)을 보여 줌
  python3 tools/ids.py migrate --apply         # 확인한 뒤 빈 ID 칸만 채움(변경기록 탭에 한 줄)
  python3 tools/ids.py migrate --sheet <시험용 복사본 ID> [--apply]   # 먼저 복사본에 해 보기
  ```
- **개발로 보내기**(공장 연결을 켠 회사만): 웹 「이슈」 보기의 「🛠 개발로 보내기」(또는 채팅 「IS-0001 개발팀에 넘겨 줘」)로 이슈를 소프트웨어 공장 요청으로 보냅니다. `dev-send` 스킬이 고객 이름을 뺀 요청 글을 쓰고, `tools/link.py send` 가 공장 시트 「영업 받은 사건」 탭(영업 전용 우편함 — 공장 「받은 사건」 탭은 쓰지 않음)에 propose 한 줄(`연결:` 묶음에 고객 · 이슈 ID)을 덧붙입니다. 공장은 영업 담당을 `sales` 역할로 받고 PO 가 proposal 을 승인한 뒤 만듭니다.
- **반영 알림**: 공장이 그 change 를 반영하면(공장 시트 「연결」 탭), 폴러가 몇 분마다 읽어 이슈의 「change」 · 「개발 상태」 칸을 맞추고 **`[반영]` 줄 + 고객 안내 초안**을 채팅에, 「지원이력」에 한 줄을 씁니다. 초안까지만 — 고객에게 보내는 것은 담당자입니다(`support` 스킬이 초안 다듬기 · 안내 기록을 도움).
- **켜기**: `python3 tools/link.py setup <공장 시트 주소>`(에이전트 창에서). 공장 쪽에서 영업 담당 메일을 「역할」 탭에 `sales` 로 등록해야 합니다. 설정 · 약속은 공장 저장소 `docs/CONTRACT.md` 「영업 연결」. 공장이 없는 회사는 아무것도 바뀌지 않습니다(`factory_sheet_id` 가 없으면 꺼짐).

## 폴더

| 경로 | 하는 일 |
|---|---|
| `CLAUDE.md` · `.claude/skills/` | 오케스트레이터와 스킬 |
| `tools/sheet.py` | 시트 읽기 · 쓰기(쓸 때마다 「변경기록」 탭에 한 줄) |
| `tools/ids.py` · `tools/link.py` | 고객 · 영업기회 · 이슈 ID(이전 · 새 행 번호) · 소프트웨어 공장 연결(개발로 보내기 · 반영 알림) |
| `tools/report.py` · `tools/stage.py` | 영업현황 숫자(합계 · 담당자별 · 다가오는 일 · 수금 회차) · 단계 넘기기 기록과 회차 금액 — 모델이 암산하지 않게 |
| `tools/doc.py` | 마크다운 → 구글 문서(제안서 · 회의록) |
| `tools/transcribe.py` · `tools/speak.py` | 회의 녹음 받아쓰기 · 답 음성 만들기(이 맥에서) |
| `tools/peek.py` | 옮길 엑셀 들여다보기 · 뽑기 |
| `poller/` | 질문 맡기 · 답 적기 · 답 음성(`poll.py wait · answer · voiced`), 창 없이 늘 돌리는 선택지(`run` · launchd) |
| `web/` | 휴대폰 웹페이지(정적 파일 — GitHub Pages 등 아무 곳에) |
| `tests/` | 단위 시험(`python3 -m unittest discover -s tests` — 가짜 구글 시트, 실제 시트에 닿지 않음 · `web-link.mjs` ID · 개발로 보내기 · 반영 알림 화면) · 시험(`web-e2e.mjs` — 실제 시트 · 실제 에이전트로 끝까지, `web-ui.mjs` — 넓은 화면 폭 · 바로 녹음해 올리기, 시트에 쓰지 않음) · 시연 되돌리기(`reset.py`) |
| `samples/` | 가상 회의 녹음(가상 회사 · 합성 음성) |

데이터 · 토큰 · 회사 정보는 이 저장소에 들어 있지 않습니다(`sales-agent.json`, `company.md`, `~/.config/sales-simple/`).

튜토리얼: https://www.uengine.org/docs/sales-assistant/ · 데모 영상(5분 53초): https://youtu.be/Ihsf9CeSWgg
