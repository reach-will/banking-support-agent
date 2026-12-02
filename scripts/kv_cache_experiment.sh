#!/usr/bin/env bash
# Step 0 follow-up: speed with flash attention and a quantized KV cache.
# Starts a separate Ollama server on port 11435 per setting, so the installed app's settings stay untouched.
set -u
OLLAMA="$LOCALAPPDATA/Programs/Ollama/ollama.exe"
cd "$(dirname "$0")/.."
"$OLLAMA" stop qwen3:1.7b 2>/dev/null; "$OLLAMA" stop qwen3:4b 2>/dev/null
for cfg in "fa:1:f16" "fa-q8:1:q8_0" "fa-q4:1:q4_0"; do
  IFS=: read -r label fa kv <<<"$cfg"
  echo "=== $label (OLLAMA_FLASH_ATTENTION=$fa OLLAMA_KV_CACHE_TYPE=$kv)"
  OLLAMA_HOST=127.0.0.1:11435 OLLAMA_FLASH_ATTENTION=$fa OLLAMA_KV_CACHE_TYPE=$kv "$OLLAMA" serve >"runs/serve-$label.log" 2>&1 &
  pid=$!
  for i in $(seq 1 30); do curl -s http://127.0.0.1:11435/api/version >/dev/null && break; sleep 1; done
  OLLAMA_URL=http://127.0.0.1:11435 OLLAMA_FLASH_ATTENTION=$fa OLLAMA_KV_CACHE_TYPE=$kv \
    PYTHONUTF8=1 python -I scripts/measure_models.py --speed-only --label=$label qwen3:1.7b qwen3:4b
  kill $pid; wait $pid 2>/dev/null; sleep 3
done
