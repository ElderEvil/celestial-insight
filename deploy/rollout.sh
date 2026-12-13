#!/bin/bash
# Run on the single k3s node. A release directory contains the exact rendered manifest.
set -euo pipefail
cd "$(dirname "$0")"
root=$HOME/.local/share/celestial-ops/releases
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
exec 9>"$root/rollout.lock"
flock -n 9 || { echo 'Another rollout is active' >&2; exit 1; }
image=$(awk '/^ +image: / {print $2; exit}' web.yaml)
[[ $image =~ ^127\.0\.0\.1:15230/celestial@sha256:[a-f0-9]{64}$ ]]
check="celestial-pull-$(date +%s)"
kubectl -n default run "$check" --image="$image" --restart=Never --overrides='{"spec":{"serviceAccountName":"celestial"}}' --command -- python --version
trap 'kubectl -n default delete pod "$check" --wait=false' EXIT
kubectl -n default wait pod/"$check" --for=jsonpath='{.status.phase}'=Succeeded --timeout=90s
kubectl -n default apply -f web.yaml --dry-run=server
systemctl --user start celestial-backup.service
kubectl -n default apply -f web.yaml
kubectl -n default rollout status deploy/celestial-web --timeout=150s
base=https://celestial-insight.evillab.tech
for path in health ready; do
  code=$(curl --retry 5 --retry-all-errors --retry-delay 2 -fsS --max-time 10 -o /dev/null -w '%{http_code}' "$base/$path/")
  test "$code" = 204
done
curl --retry 5 --retry-all-errors --retry-delay 2 -fsS --max-time 10 "$base/" | grep 'journey-form' >/dev/null
cp web.yaml ~/k3s-manifests/default/deployments/celestial-insight-deployment.yaml
ln -sfn "$PWD" "$root/current"
printf '%s %s %s\n' "$(date -u +%FT%TZ)" "${PWD##*/}" "$image" >> "$root/history.log"
