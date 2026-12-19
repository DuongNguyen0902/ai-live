#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/scripts/common.sh"
"${COMPOSE[@]}" exec -T backend python -m scripts.health_report
if [[ $# -ne 2 ]]; then echo 'Usage: bash smoke_test.sh authorized-video.mp4 speech.wav'; echo 'Health checked; actual inference not executed.'; exit 2; fi
# These copies are temporary inside the API container; no external uploads.
"${COMPOSE[@]}" cp "$1" backend:/tmp/studio-smoke-video.mp4
"${COMPOSE[@]}" cp "$2" backend:/tmp/studio-smoke-audio.wav
trap '"${COMPOSE[@]}" exec -T backend rm -f /tmp/studio-smoke-video.mp4 /tmp/studio-smoke-audio.wav' EXIT
"${COMPOSE[@]}" exec -T backend python -m scripts.acceptance /tmp/studio-smoke-video.mp4 /tmp/studio-smoke-audio.wav
