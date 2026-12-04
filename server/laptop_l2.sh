#!/usr/bin/env bash
# wf_v5.5 L2 on the laptop (diary Dec 3), LM Studio on CPU with Llama-3.1-8B-Instruct Q4_K_M (debugging only; server uses Q8_0).
# bash server/laptop_l2.sh  -> step1a/results/wf_v55/l2/ (log: l2/l2.log). Reruns skip answered calls.
#  L2.1 guided JSON: the 20 probe prompts (probe_run1/probe.json: parse errors, guided, finish)
#  L2.2 repeatability: the same 20 again (probe_run2) + compare. LM Studio has no prompt-cache switch: cache on/off is S2 on the server.
#  L2.3 Step 3 of dev50 run a (v5.0) with the real model for ONE entity (accommodation, all orders), fakes for the others,
#       dev50b fake, then rename + loop 2 + cost. Proves the chain with real answers; its scores mean nothing.
set -euo pipefail
cd "$(dirname "$0")/../step1a"
PY="${PY:-C:/Users/nguye/venvs/chunking/Scripts/python.exe}"
OUT=results/wf_v55/l2
mkdir -p "$OUT"
M=(--endpoints http://localhost:1234 --model meta-llama-3.1-8b-instruct --gguf Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
   --gguf-sha f2be3e1a239c12c9f3f01a962b11fb2807f8032fdb63b0a5502ea42ddef55e44)
run() { echo "[$(date '+%F %T')] $*"; "$PY" scripts/gpu_v55.py "$@"; }
{
  run probe "${M[@]}" --out "$OUT/probe_run1"
  run probe "${M[@]}" --out "$OUT/probe_run2"
  run compare "$OUT/probe_run1" "$OUT/probe_run2"
  run step3 --run a --sets dev50 --real-entities accommodation --root "$OUT" "${M[@]}"
  run step3 --run a --sets dev50b --fake --root "$OUT"
  run post --run a --real-entities accommodation --root "$OUT" "${M[@]}"
  run cost --run a --root "$OUT"
  echo "[$(date '+%F %T')] L2 done"
} 2>&1 | tee -a "$OUT/l2.log"
