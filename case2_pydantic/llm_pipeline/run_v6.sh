#!/bin/bash
# Pydantic zero-shot run: prompt v6 (4-class) with thinking on all 2,374 issues. Same model and server as the v5 Qiskit run.
# Queue through gpuq only, after the user's go-ahead.
set -u
cd "$(dirname "$(readlink -f "$0")")"
# Machine-specific settings come from the environment (see README "Running the LLM jobs").
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}" HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"; export PATH="$CUDA_HOME/bin:$PATH"
PY="${PY_BIN:-$(dirname "$(command -v python3)")}"; PORT="${PORT:-8781}"
$PY/python -c "import llm_annotate as m; open('prompt_v6_zeroshot.txt','w',encoding='utf-8').write(m.PROMPTS['v6_zeroshot'][0])" || exit 1
$PY/vllm serve Qwen/Qwen3.5-9B --served-model-name qwen3.5-9b --port $PORT --max-model-len 16384 --gpu-memory-utilization 0.85 --limit-mm-per-prompt '{"image":0,"video":0}' > vllm_server_v6.log 2>&1 &
SP=$!
trap 'kill $SP 2>/dev/null; wait $SP 2>/dev/null' EXIT
for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null && break; kill -0 $SP 2>/dev/null || { echo "vLLM server died"; exit 1; }; sleep 5; done
curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null || { echo "vLLM not ready"; exit 1; }
$PY/python run_variants.py --base-url http://127.0.0.1:$PORT/v1 --model qwen3.5-9b --input inputs_all.jsonl --workers 48 --scheme 4 \
  --variant all_v6_zeroshot_think:prompt_v6_zeroshot.txt:think || exit 1
echo DONE
