#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
MODE="${1:---gpu}"
[[ "$MODE" == '--gpu' || "$MODE" == '--cpu' ]] || { echo 'Usage: bash setup.sh [--gpu|--cpu]'; exit 2; }
if [[ ! -f .env ]]; then
  command -v openssl >/dev/null || { echo 'openssl is required to create a local database password.'; exit 1; }
  umask 077
  STUDIO_PASSWORD="$(openssl rand -hex 24)"
  sed "s/POSTGRES_PASSWORD=CHANGE_ME/POSTGRES_PASSWORD=$STUDIO_PASSWORD/" .env.example > .env
  if [[ "$MODE" == '--cpu' ]]; then sed -i.bak 's/^CPU_ONLY=false$/CPU_ONLY=true/' .env; rm -f .env.bak; fi
  chmod 600 .env
fi
if [[ "$MODE" == '--gpu' ]]; then
  sed -i.bak 's/^CPU_ONLY=true$/CPU_ONLY=false/' .env
else
  sed -i.bak 's/^CPU_ONLY=false$/CPU_ONLY=true/' .env
fi
rm -f .env.bak
source scripts/common.sh
if grep -q '^POSTGRES_PASSWORD=CHANGE_ME$' .env; then echo 'Replace the example database password before startup.'; exit 1; fi
if grep -q '^CPU_ONLY=false$' .env; then
  command -v nvidia-smi >/dev/null || { echo 'NVIDIA host driver missing. Follow GPU_SETUP.md. No privileged changes were made.'; exit 1; }
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
  docker run --rm --gpus device=0 nvidia/cuda:12.1.1-base-ubuntu22.04 nvidia-smi >/dev/null || { echo 'GPU container access failed. Install NVIDIA Container Toolkit; see GPU_SETUP.md.'; exit 1; }
fi
"${COMPOSE[@]}" config --quiet
"${COMPOSE[@]}" build
"${COMPOSE[@]}" up -d
bash scripts/wait-ready.sh
