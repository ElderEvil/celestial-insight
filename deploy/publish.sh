#!/bin/bash
# Build locally. Only the SSH tunnel can reach the node's loopback registry.
set -euo pipefail
cd "$(dirname "$0")/.."
tag="release-$(date -u +%Y%m%dT%H%M%SZ)"
temp=$(mktemp -d)
podman build --format docker -t "localhost/celestial:$tag" .
ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes -L 127.0.0.1:15231:127.0.0.1:15230 hetzner &
tunnel=$!
trap 'kill "$tunnel" 2>/dev/null || true; rm -f "$temp/digest"; rmdir "$temp"' EXIT
sleep 2
kill -0 "$tunnel"
podman push --tls-verify=false --digestfile "$temp/digest" "localhost/celestial:$tag" "127.0.0.1:15231/celestial:$tag"
digest=$(cat "$temp/digest")
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
sed -i "s#celestial@sha256:[a-f0-9]*#celestial@$digest#" deploy/web.yaml
scp -q deploy/*.yaml deploy/rollout.sh hetzner:.local/share/celestial-ops/releases/
ssh -o BatchMode=yes hetzner 'bash ~/.local/share/celestial-ops/releases/rollout.sh'
