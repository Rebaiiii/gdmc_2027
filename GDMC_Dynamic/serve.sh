#!/usr/bin/env bash
set -eu
exec vllm serve Qwen/Qwen3-14B --host 127.0.0.1 --port 8000 --dtype bfloat16 --max-model-len 8192 --gpu-memory-utilization 0.85
