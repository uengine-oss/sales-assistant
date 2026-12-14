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


## 폴더

| 경로 | 하는 일 |
|---|---|
| `CLAUDE.md` · `.claude/skills/` | 오케스트레이터와 스킬 |
| `tools/sheet.py` | 시트 읽기 · 쓰기(쓸 때마다 「변경기록」 탭에 한 줄) |
| `tools/report.py` · `tools/stage.py` | 영업현황 숫자(합계 · 담당자별 · 다가오는 일 · 수금 회차) · 단계 넘기기 기록과 회차 금액 — 모델이 암산하지 않게 |
| `tools/doc.py` | 마크다운 → 구글 문서(제안서 · 회의록) |
| `tools/transcribe.py` · `tools/speak.py` | 회의 녹음 받아쓰기 · 답 음성 만들기(이 맥에서) |
| `tools/peek.py` | 옮길 엑셀 들여다보기 · 뽑기 |
| `poller/` | 질문 맡기 · 답 적기 · 답 음성(`poll.py wait · answer · voiced`), 창 없이 늘 돌리는 선택지(`run` · launchd) |
| `web/` | 휴대폰 웹페이지(정적 파일 — GitHub Pages 등 아무 곳에) |
| `tests/` | 시험(`web-e2e.mjs` — 실제 시트 · 실제 에이전트로 끝까지, `web-ui.mjs` — 넓은 화면 폭 · 바로 녹음해 올리기, 시트에 쓰지 않음) · 시연 되돌리기(`reset.py`) |
| `samples/` | 가상 회의 녹음(가상 회사 · 합성 음성) |

데이터 · 토큰 · 회사 정보는 이 저장소에 들어 있지 않습니다(`sales-agent.json`, `company.md`, `~/.config/sales-simple/`).

튜토리얼: https://www.uengine.org/docs/sales-assistant/ · 데모 영상(5분 53초): https://youtu.be/Ihsf9CeSWgg
