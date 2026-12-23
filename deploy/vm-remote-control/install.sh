#!/usr/bin/env bash
# Usage (on the VM, as ubuntu): bash install.sh prepare | start
# Never touches c22-* or mt5-* units, releases, state or review files.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=/home/ubuntu/claude-ops/XAUUSD_Scalper
claude=/home/ubuntu/.local/bin/claude
repo=https://github.com/Piti9427/XAUUSD_Scalper.git
die() { echo "STOP: $*" >&2; exit 1; }

[ "$(id -un)" = ubuntu ] || die "run as ubuntu"

case "${1:-}" in
prepare)
  [ "$(df --output=avail -BG / | tail -1 | tr -dc 0-9)" -ge 10 ] || die "less than 10 GB free on /"
  sudo -n true || die "passwordless sudo is not available"
  if [ ! -x "$claude" ]; then
    tmp=$(mktemp)
    curl -fsSL https://claude.ai/install.sh -o "$tmp"
    bash "$tmp"
    rm -f "$tmp"
  fi
  "$claude" --version
  [ -d "$work/.git" ] || git clone --branch develop "$repo" "$work"
  sudo install -d -m 755 /etc/claude-rc
  sudo install -m 644 "$here/settings.json" /etc/claude-rc/settings.json
  sudo install -m 644 "$here/claude-rc.service" /etc/systemd/system/claude-rc.service
  sudo systemctl daemon-reload
  cat <<M
PREPARED (service not started). The owner now runs these two commands and signs in:
  $claude auth login
  cd $work && $claude remote-control --settings /etc/claude-rc/settings.json
Answer y to the trust and Remote Control questions, then press Ctrl+C. Then: bash install.sh start
M
  ;;
start)
  "$claude" auth status >/dev/null || die "not signed in: run '$claude auth login' first"
  [ -f /etc/systemd/system/claude-rc.service ] || die "run prepare first"
  sudo systemctl enable --now claude-rc.service
  # "active" is not enough: the server can stay up while it waits to exit on an error.
  # A server that was just closed by hand can hold the folder until the 120 s restart.
  since=$(systemctl show claude-rc -p ActiveEnterTimestamp --value)
  for _ in $(seq 1 40); do
    grep -q 'Ready$' < <(journalctl -u claude-rc --since "$since" --no-pager) && ready=1 && break
    sleep 5
  done
  [ "${ready:-}" = 1 ] || { journalctl -u claude-rc -n 30 --no-pager; die "claude-rc did not report Ready"; }
  echo STARTED
  systemctl is-active c22-selected-execution.service c22-selected-terminal.service
  ;;
*) die "usage: bash install.sh prepare|start" ;;
esac
