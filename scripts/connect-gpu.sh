#!/usr/bin/env bash
# Run in a local terminal; Ctrl+C stops both the tunnel and reconnect loop.
set -o pipefail
if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo 'Usage: bash scripts/connect-gpu.sh USER@HOST SSH_PORT [IDENTITY_FILE]' >&2
  exit 2
fi
target="$1"
port="$2"
if [[ "$target" == -* || ! "$port" =~ ^[0-9]+$ ]] || ((port < 1 || port > 65535)); then
  echo 'Provide USER@HOST and a valid SSH port.' >&2
  exit 2
fi
identity=()
if [[ $# -eq 3 ]]; then
  [[ -r "$3" ]] || { echo 'SSH identity file is not readable.' >&2; exit 2; }
  identity=(-i "$3" -o IdentitiesOnly=yes)
fi
trap 'exit 130' INT
trap 'exit 143' TERM
echo 'Studio: http://localhost:3000 — keep this terminal open. Ctrl+C to stop.'
while true; do
  ssh -NT "${identity[@]}" -p "$port" \
    -o ConnectTimeout=15 -o ExitOnForwardFailure=yes \
    -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    -L 3000:127.0.0.1:3000 -L 8000:127.0.0.1:8000 "$target"
  status=$?
  [[ "$status" == 255 ]] || exit "$status"
  echo 'SSH disconnected. Check the host/key or press Ctrl+C; reconnecting in 5 seconds.' >&2
  sleep 5
done
