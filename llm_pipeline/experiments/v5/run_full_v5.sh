#!/bin/bash
# Full run: prompt v5 (4-class, 19 few-shot examples) + thinking on all 2,353 issues.
set -u
cd /home/qfbqt/repo/SE-Rust-Migration-Analysis/llm_pipeline/experiments/v5
export HF_HOME=/home/qfbqt/8TB/hfcache HF_HUB_OFFLINE=1 CUDA_HOME=/usr/local/cuda-13.0 PATH=/usr/local/cuda-13.0/bin:$PATH
PY=/home/qfbqt/miniconda3/envs/general-fixed/bin; PORT=8774
$PY/vllm serve Qwen/Qwen3.5-9B --served-model-name qwen3.5-9b --port $PORT --max-model-len 16384 --gpu-memory-utilization 0.85 --limit-mm-per-prompt '{"image":0,"video":0}' > vllm_server_all.log 2>&1 &
SP=$!
trap 'kill $SP 2>/dev/null; wait $SP 2>/dev/null' EXIT
for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null && break; kill -0 $SP 2>/dev/null || { echo "vLLM server died"; exit 1; }; sleep 5; done
curl -sf http://127.0.0.1:$PORT/v1/models >/dev/null || { echo "vLLM not ready"; exit 1; }
python3 ../run_variants.py --base-url http://127.0.0.1:$PORT/v1 --model qwen3.5-9b --input ../../inputs_all.jsonl --workers 48 --scheme 4 \
  --variant all_v5_fewshot_think:prompt_v5_rules4_fewshot.txt:think
echo DONE
