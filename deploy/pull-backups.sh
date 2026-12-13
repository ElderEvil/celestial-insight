#!/bin/bash
set -euo pipefail
umask 077
mkdir -p "$HOME/.local/share/celestial-backups"
cd "$HOME/.local/share/celestial-backups"
rsync --timeout=90 -rt --include='*.cms' --exclude='*' -e 'ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=yes' hetzner:.local/share/celestial-ops/encrypted/ ./
latest=$(find . -name 'live-*.cms' -mmin -2160 | sort | tail -1)
test -n "$latest"
"$HOME/.config/celestial-backups/restore-check.sh" "$latest"
find "$HOME/.local/share/celestial-backups" -name 'live-*.cms' -mtime +90 -delete
