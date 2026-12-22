#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
BIN="$HOME/.local/bin"
UNIT="$HOME/.config/systemd/user"
mkdir -p "$BIN" "$UNIT"
install -m 0755 "$ROOT/pipewire-spectrogram.py" "$BIN/net-terminal-spectrogram.py"
cat > "$UNIT/net-terminal-spectrogram.service" <<EOF
[Unit]
Description=Net Terminal Spectrogram PipeWire bridge
After=pipewire.service pipewire-pulse.service
Wants=pipewire-pulse.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/.local/bin/net-terminal-spectrogram.py
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=%h/.local

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now net-terminal-spectrogram.service
printf '\nHelper installed and started. Status:\n'
systemctl --user --no-pager --full status net-terminal-spectrogram.service || true
