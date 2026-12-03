#!/bin/bash
set -eu
export PATH=/root/miniconda3/bin:$PATH
cd /root/recall-dec2
llama=/root/autodl-tmp/funcpair/llama.cpp/build/bin/llama-server
until [ "$(stat -c %s embed-ms.gguf 2>/dev/null || true)" = 639150592 ]; do sleep 5; done
printf '%s  %s\n' 06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439 embed-ms.gguf 1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529 /root/autodl-tmp/funcpair/qwen.gguf | sha256sum -c -
"$llama" -m embed-ms.gguf -ngl all --embedding --pooling last -c 32768 -ub 8192 -b 8192 -np 1 --port 18422 --host 127.0.0.1 >embedding-server.log 2>&1 &
emb=$!
python3 -u experiment/adapter.py >adapter.log 2>&1 &
adapter=$!
trap 'kill "$emb" "$adapter" 2>/dev/null || true' EXIT
until curl -fsS http://127.0.0.1:18422/health >/dev/null 2>&1; do kill -0 "$emb"; sleep 2; done
curl -fsS http://127.0.0.1:18421/health
{
 date -u
 git -C /root/autodl-tmp/funcpair/llama.cpp rev-parse HEAD
 "$llama" --version
 nvidia-smi
 sha256sum experiment/*.py experiment/*.mjs experiment/config.json ReCall/src/analysis/validator-system-prompt.txt
} > experiment/runtime.txt 2>&1
until test -f first-upload-complete; do sleep 3; done
python3 -u experiment/cohort.py
