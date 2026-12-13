# 영업 비서 — 구글 시트 하나로

영업 대표가 휴대폰 웹페이지에서 묻고, 이 맥의 Claude Code가 구글 시트를 읽고 써서 답합니다. 고객 회의 녹음을 올리면 받아써서 고객 · 이슈 · 영업기회 · 활동을 알아서 등록하고 회의록 문서를 만듭니다.

- **데이터베이스 = 구글 시트 하나.** 고객 · 영업기회 · 영업활동 · 이슈 · 계약 · 지원이력 · 회의록 탭, 그리고 채팅이 오가는 「질문」 탭.
- **서버 · 앱 키 · Apps Script 없음.** 웹페이지는 구글 로그인으로 *보는 사람 자신의 시트 권한*을 그대로 씁니다. 시트를 공유받은 사람만 들어옵니다.
- **오케스트레이터 = Claude Code 하나 + 스킬.** 고객 등록(`customer`) · 영업활동(`activity`) · 영업현황(`status`) · 제안서(`proposal`) · 회의 녹음(`meeting`).
- **폴링 에이전트.** 몇 초마다 「질문」 탭을 보고, 답이 없는 질문을 Claude Code에 넘겨 그 행 오른쪽에 답을 적습니다. 회의 녹음은 이 맥에서 받아씁니다(Whisper, MLX — 음성이 밖으로 나가지 않음).

```text
[휴대폰 웹페이지] ── 구글 로그인(내 시트 권한) ──▶ 구글 시트 ◀── 5초마다 ── [이 맥의 폴링 에이전트]
   채팅 · 회의 녹음 올리기 · 장부 보기            「질문」 탭 한 줄 = 질문 + 답        └ claude -p → CLAUDE.md + 스킬
```

## 설치

이 저장소를 받은 폴더에서 Claude Code를 열고 이렇게 말하면 됩니다.

```text
영업 비서 깔아 줘. 회사 이름은 ○○, 기존 영업 엑셀은 ~/Downloads/영업관리.xlsx 야.
```

`sales-assistant-setup` 스킬이 준비물 확인 → 에이전트 계정 로그인 → 시트 만들기 → 엑셀 옮기기(대조까지) → 폴링 에이전트 켜기 → 웹페이지 링크까지 진행합니다. 자세한 순서는 [.claude/skills/sales-assistant-setup/SKILL.md](.claude/skills/sales-assistant-setup/SKILL.md).

준비물: Apple Silicon 맥, Claude Code, Python 3, `uv`, `ffmpeg`, 구글 계정(회사 공용 권장), 구글 OAuth 클라이언트(데스크톱 1개 · 웹 1개).

## 폴더

| 경로 | 하는 일 |
|---|---|
| `CLAUDE.md` · `.claude/skills/` | 오케스트레이터와 스킬 |
| `tools/sheet.py` | 시트 읽기 · 쓰기(쓸 때마다 「변경기록」 탭에 한 줄) |
| `tools/report.py` | 영업현황 숫자(합계 · 담당자별 · 다가오는 일) — 모델이 암산하지 않게 |
| `tools/doc.py` | 마크다운 → 구글 문서(제안서 · 회의록) |
| `tools/transcribe.py` | 회의 녹음 받아쓰기(이 맥에서) |
| `tools/peek.py` | 옮길 엑셀 들여다보기 · 뽑기 |
| `poller/` | 폴링 에이전트와 launchd 등록 |
| `web/` | 휴대폰 웹페이지(정적 파일 — GitHub Pages 등 아무 곳에) |
| `tests/` | 시험(`web-e2e.mjs` — 실제 시트 · 실제 에이전트로 끝까지) · 시연 되돌리기(`reset.py`) |
| `samples/` | 가상 회의 녹음(가상 회사 · 합성 음성) |

데이터 · 토큰은 이 저장소에 들어 있지 않습니다(`config.json`, `~/.config/sales-simple/`).

튜토리얼: https://www.uengine.org/docs/sales-assistant/
