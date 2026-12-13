#!/bin/bash
# Keep samples on the host. No application secrets or reading data are collected.
set -euo pipefail
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
sample=$(kubectl -n default top pods -l app=celestial-web --no-headers)
disk=$(df -P "$HOME" | awk 'NR == 2 {print $5}')
echo "Root filesystem usage: $disk"
echo "$sample"
awk '
  NF != 3 || $2 !~ /^[0-9]+m$/ || $3 !~ /^[0-9]+Mi$/ {exit 1}
  $2+0 >= 800 || $3+0 >= 410 {exit 1}
  END {if (NR != 1) exit 1}
' <<< "$sample"
(( ${disk%\%} < 85 ))
