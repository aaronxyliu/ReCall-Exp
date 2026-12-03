#!/bin/bash
set -eu
export PATH=/root/miniconda3/bin:$PATH
cd /root/mellum-obfuscated-min1
llama=/root/autodl-tmp/funcpair/llama.cpp/build/bin/llama-server
chat=/root/autodl-tmp/funcpair/mellum.gguf
emb=/root/recall-dec2/embed-ms.gguf
printf '%s  %s\n' 38bddfb1d61e8a57cb2b8c6a5abd0b5ea01f0402c664f06925cdacbe0e1d6183 "$chat" 06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439 "$emb" | sha256sum -c -
"$llama" -m "$chat" -ngl all -c 32768 -np 1 --reasoning off --no-cache-prompt --cache-ram 0 --host 127.0.0.1 --port 18421 >chat.log 2>&1 &
chatpid=$!
"$llama" -m "$emb" -ngl all --embedding --pooling last -c 32768 -ub 8192 -b 8192 -np 1 --host 127.0.0.1 --port 18422 >embedding.log 2>&1 &
embpid=$!
python3 -u adapter.py >adapter.log 2>&1 &
adpid=$!
trap 'kill "$chatpid" "$embpid" "$adpid" 2>/dev/null || true' EXIT
for port in 18421 18422; do
 until curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1; do kill -0 "$chatpid" "$embpid" "$adpid"; sleep 2; done
done
nvidia-smi > hardware.txt
find runtime/src runtime/components runtime/bin -type f -print0 | sort -z | xargs -0 sha256sum >runtime.sha256
python3 -u run.py
