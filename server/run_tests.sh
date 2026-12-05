#!/usr/bin/env bash
# wf_v5.5 S2 + S3 (diary Dec 3); wf_v5.6: prompt cache off by default (env.sh CACHE), unguided rows kept and counted (see run_main.sh).
# bash server/run_tests.sh   (inside tmux; about 1-1.5 h on 8 x P40, estimate)
# S2: guided smoke test on all 8 servers; repeatability with the cache off (20 probe prompts on GPU 0 twice, target 20/20, logged as PASS / CHECK,
#     never fails the script; GPU 0 vs GPU 5), prompt cache on vs off (CACHE=on explicit); speed per server (3 probe prompts each).
# S3: v5.0 Step 3 (run a: R3 off, R4 off) on dev50 on all 8 servers -> results/wf_v55/s4/a/dev50/step3 (reused by run_main.sh).
# Outputs + logs: step1a/results/wf_v55/{s2,s4/a,logs}. A rerun skips what is done. Ends with "done" or "failed".
source "$(dirname "$0")/lib.sh"
trap finish EXIT
N=20; [ "${TINY:-0}" = 1 ] && N=2
GPUS=(0 1 2 3 4 5 6 7)
start_servers "${GPUS[@]}"
ALL=$(eps "${GPUS[@]}")

log "S2 guided smoke test"
v55 smoke --endpoints "$ALL" --out "$OUT/s2"

# verdict A B : compare two probe folders (printed by `v55 compare`) and log identical/total with PASS (all identical) or CHECK; never fails
verdict() {
  local n
  n=$("$PY" -c "import json,sys; r=json.load(open(sys.argv[1])); print(f\"{r['identical']}/{r['compared']}\", 'PASS' if r['identical']==r['compared']==int(sys.argv[2]) else 'CHECK')" "$2/compare_$(basename "$1").json" "$N") || n="unreadable CHECK"
  log "repeatability $(basename "$1") vs $(basename "$2"): $n (target $N/$N)"
}

log "S2 repeatability, prompt cache off ($CACHE): probe on GPU 0 twice, on GPU 5"
v55 probe --endpoints "${EP[0]}" --out "$OUT/s2/rep/gpu0_cacheoff_run1" --n $N
v55 probe --endpoints "${EP[0]}" --out "$OUT/s2/rep/gpu0_cacheoff_run2" --n $N
v55 probe --endpoints "${EP[5]}" --out "$OUT/s2/rep/gpu5_cacheoff_run1" --n $N
v55 compare "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu0_cacheoff_run2"
verdict "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu0_cacheoff_run2"
v55 compare "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu5_cacheoff_run1"
verdict "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu5_cacheoff_run1"
if [ -z "${ENDPOINTS:-}" ]; then
  log "S2 prompt cache on (CACHE=on explicit) vs off"
  CACHE=on v55 probe --endpoints "${EP[0]}" --out "$OUT/s2/rep/gpu0_cacheon" --n $N
  v55 compare "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu0_cacheon"
  verdict "$OUT/s2/rep/gpu0_cacheoff_run1" "$OUT/s2/rep/gpu0_cacheon"
fi

log "S2 speed per server (3 prompts each, in parallel)"
SP=()
for g in "${GPUS[@]}"; do
  [ -n "${ENDPOINTS:-}" ] && [ "$g" != 0 ] && continue
  v55 probe --endpoints "${EP[$g]}" --out "$OUT/s2/speed/gpu$g" --n 3 > /dev/null &
  SP+=($!)
done
for p in "${SP[@]}"; do wait "$p"; done

log "S3 v5.0 Step 3 (run a) on dev50, all servers"
v55 step3 --run a --sets dev50 --endpoints "$ALL" $(fake_flag)
v55 cost --run a > /dev/null
