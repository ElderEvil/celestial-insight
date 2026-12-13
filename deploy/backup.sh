#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/.local/share/celestial-ops"
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
mkdir -p encrypted
target="encrypted/live-$(date -u +%Y%m%dT%H%M%SZ).cms"
trap 'rm -f "$target.tmp"' EXIT
kubectl -n default exec deployment/celestial-web -c web -- python -B -c '
import sqlite3, sys
source = sqlite3.connect("file:/data/db.sqlite3?mode=ro", uri=True)
snapshot = sqlite3.connect(":memory:")
source.backup(snapshot)
if snapshot.execute("pragma integrity_check").fetchall() != [("ok",)] or snapshot.execute("pragma foreign_key_check").fetchone():
    sys.exit("SQLite verification failed")
sys.stdout.buffer.write(snapshot.serialize())
' | openssl cms -encrypt -binary -aes-256-gcm -outform DER -out "$target.tmp" recipient.crt
test -s "$target.tmp"
mv "$target.tmp" "$target"
find encrypted -name 'live-*.cms' -mtime +30 -delete
