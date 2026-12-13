#!/bin/bash
# Running this command with the full master SHA is the operator's release approval.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=ElderEvil/celestial-insight
sha=${1:?Usage: deploy/publish.sh FULL_MASTER_SHA}
[[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "Expected a full commit SHA" >&2; exit 1; }
check_head() {
  [[ $(gh api "repos/$repo/commits/master" --jq .sha) == "$sha" ]] || {
    echo "Approval does not match current master" >&2
    exit 1
  }
}
check_head
git diff --exit-code "$sha" -- deploy
run=$(gh api "repos/$repo/actions/workflows/ci.yml/runs?head_sha=$sha&branch=master" \
  --jq '[.workflow_runs[] | select(.event == "push" or .event == "workflow_dispatch")][0] | select(.conclusion == "success") | .id')
[[ $run =~ ^[0-9]+$ ]] || { echo "No successful current CI run for $sha" >&2; exit 1; }
echo "Deploying $sha from https://github.com/$repo/actions/runs/$run"
temp=$(mktemp -d)
cleanup() {
  if [[ -n ${tunnel:-} ]]; then kill "$tunnel" 2>/dev/null || true; fi
  rm -rf -- "$temp"
}
trap cleanup EXIT
gh run download "$run" --repo "$repo" --name "celestial-$sha" --dir "$temp"
podman load --input "$temp/celestial.tar.gz"
image="localhost/celestial:$sha"
[[ $(podman image inspect --format '{{ index .Labels "org.opencontainers.image.revision" }}' "$image") == "$sha" ]]
opts=(-o BatchMode=yes -o StrictHostKeyChecking=yes)
ssh -N "${opts[@]}" -o ExitOnForwardFailure=yes -L 127.0.0.1:15231:127.0.0.1:15230 hetzner &
tunnel=$!
for _ in {1..15}; do
  kill -0 "$tunnel"
  if curl -fsS --max-time 2 http://127.0.0.1:15231/v2/ >/dev/null 2>&1; then break; fi
  sleep 1
done
kill -0 "$tunnel"
podman push --tls-verify=false --digestfile "$temp/digest" "$image" "127.0.0.1:15231/celestial:$sha"
digest=$(cat "$temp/digest")
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
sed "s/IMAGE_DIGEST/$digest/" deploy/web.yaml.in > "$temp/web.yaml"
check_head
release=".local/share/celestial-ops/releases/$sha-$run"
# shellcheck disable=SC2029  # Release path consists only of the validated SHA and numeric run ID.
ssh "${opts[@]}" hetzner "mkdir -p '$release'"
scp -q "${opts[@]}" "$temp/web.yaml" deploy/rollout.sh "hetzner:$release/"
# shellcheck disable=SC2029  # Release path consists only of the validated SHA and numeric run ID.
ssh "${opts[@]}" hetzner "bash '$release/rollout.sh'"
echo "Released $sha at $digest"
