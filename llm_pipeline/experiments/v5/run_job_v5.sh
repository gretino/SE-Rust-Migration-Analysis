#!/bin/bash
# Prompt v5 (4-class codebook, rules from the adjudicated gold set) with and without 19 few-shot examples, on the 100 sample issues.
set -u
cd "$(dirname "$(readlink -f "$0")")"
# Machine-specific settings come from the environment (see README "Running the LLM jobs").
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}" HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"; export PATH="$CUDA_HOME/bin:$PATH"
PY="${PY_BIN:-$(dirname "$(command -v python3)")}"; PORT="${PORT:-8773}"
$PY/vllm serve Qwen/Qwen3.5-9B --served-model-name qwen3.5-9b --port $PORT --max-model-len 16384 --gpu-memory-utilization 0.85 --limit-mm-per-prompt '{"image":0,"video":0}' > vllm_server.log 2>&1 &
SP=$!
trap 'kill $SP 2>/dev/null; wait $SP 2>/dev/null' EXIT
for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null && break; kill -0 $SP 2>/dev/null || { echo "vLLM server died"; exit 1; }; sleep 5; done
curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null || { echo "vLLM not ready"; exit 1; }
python3 ../run_variants.py --base-url http://127.0.0.1:$PORT/v1 --model qwen3.5-9b --input ../../inputs_sample100.jsonl --workers 16 --scheme 4 \
  --variant v5_rules4:prompt_v5_rules4.txt:nothink \
  --variant v5_fewshot:prompt_v5_rules4_fewshot.txt:nothink \
  --variant v5_rules4_think:prompt_v5_rules4.txt:think \
  --variant v5_fewshot_think:prompt_v5_rules4_fewshot.txt:think
echo DONE
