#!/usr/bin/env bash
# Removes the service and its settings. Leaves the bot, the clone and the claude binary alone.
set -euo pipefail
sudo systemctl disable --now claude-rc.service || true
sudo rm -f /etc/systemd/system/claude-rc.service /etc/claude-rc/settings.json
sudo rmdir /etc/claude-rc 2>/dev/null || true
sudo systemctl daemon-reload
# KillMode=process leaves session processes behind on purpose; list them so a running deploy is never killed blindly.
pgrep -u ubuntu -af '[c]laude' || echo "no claude process left"
echo "REMOVED. To revoke the login too: /home/ubuntu/.local/bin/claude auth logout"
