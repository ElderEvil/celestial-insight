#!/bin/bash
# Run on the single k3s node after copying the manifests into releases/.
set -euo pipefail
cd "$HOME/.local/share/celestial-ops/releases"
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
image=$(awk '/^ +image: / {print $2; exit}' web.yaml)
test -n "$image"
check="celestial-pull-$(date +%s)"
kubectl -n default run "$check" --image="$image" --restart=Never --overrides='{"spec":{"serviceAccountName":"celestial"}}' --command -- python --version
trap 'kubectl -n default delete pod "$check" --wait=false' EXIT
kubectl -n default wait pod/"$check" --for=jsonpath='{.status.phase}'=Succeeded --timeout=90s
kubectl -n default apply -f web.yaml --dry-run=server
systemctl --user start celestial-backup.service
kubectl -n default apply -f web.yaml
kubectl -n default rollout status deploy/celestial-web --timeout=150s
curl --retry 5 --retry-all-errors --retry-delay 2 -fsS --max-time 10 https://celestial-insight.evillab.tech/ready/
curl --retry 5 --retry-all-errors --retry-delay 2 -fsS --max-time 10 https://celestial-insight.evillab.tech/ | grep 'journey-form' >/dev/null
cp web.yaml ~/k3s-manifests/default/deployments/celestial-insight-deployment.yaml
