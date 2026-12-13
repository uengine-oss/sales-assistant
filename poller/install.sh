#!/bin/sh
# 폴링 에이전트를 이 맥에서 늘 돌게 한다(로그인하면 저절로 시작, 멈추면 다시 띄움).
#   sh poller/install.sh            # 등록 · 시작
#   sh poller/install.sh uninstall  # 멈추고 지움
#   기록: logs/poll.log
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
LABEL="org.uengine.sales-assistant.$(basename "$ROOT")"
PL="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "$1" = "uninstall" ]; then rm -f "$PL"; echo "멈추고 지웠습니다."; exit 0; fi
PY=$(command -v python3); CL=$(command -v claude || echo /opt/homebrew/bin/claude)
mkdir -p "$ROOT/logs" "$HOME/Library/LaunchAgents"
cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$ROOT/poller/poll.py</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    <key>CLAUDE_BIN</key><string>$CL</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$ROOT/logs/launchd.out</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/launchd.err</string>
</dict></plist>
PLIST
launchctl bootstrap "gui/$(id -u)" "$PL"
echo "폴링 에이전트를 시작했습니다($LABEL). 기록: $ROOT/logs/poll.log"
