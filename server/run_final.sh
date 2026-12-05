#!/usr/bin/env bash
# wf_v5.6 K4 (diary Dec 5): the final runs. bash server/run_final.sh [--part ours|dev50c|tear|ablation|n300]   (inside tmux; about 2-3 h on 8 x P40, estimate)
# Settings: R4 naming_context on, R3 name_clash off (final_v56.py --r4/--r3), prompt cache off ($CACHE, env.sh), unguided rows kept and counted.
# Output: step1a/results/wf_v56/ (new root, never wf_v55). A rerun skips what is done. Prints "part <name>: done|failed" and ends with "done" or "failed".
#   ours      Step 3 -> rename -> loop 2 (replay) -> Step 4 seeds 0-2, dev50 + dev50b          -> ours/<set>/
#   ablation  no worked examples (noex, dev50 + dev50b) and loop 1 only (Step 4 on ours' loop-1 columns, needs ours) -> ablation/{noex,loop1}/<set>/
#   n300      Step 4 at 300 dialogues, seeds 0-2                                                -> n300/step4/
#   tear      TEAR level 3 + recommendation, dev50, dev50b, dev50c (needs tear data, README)    -> tear/
#   dev50c    names + prompts, Step 3, loop 2 (real), rename, Step 4 on dev50c (needs the laptop Step 1a-2 of dev50c) -> dev50c/ours/
# GPUs. One part alone: ours dev50 on 0-3 + dev50b on 4-7; ablation noex dev50 0-2, dev50b 3-5, loop1 6, 7; n300 0-7; tear one GPU per set (0,1,2);
# dev50c 0-7. All parts (no --part): wave 1 = tear 0,1,2 | ours dev50 3, dev50b 4 | noex dev50 5, dev50b 6 | n300 7; when ours is done: loop1 on 3, 4;
# when everything but tear is done: dev50c on GPUs 3-7 (its Step 3 spreads over them).
OUT="${OUT:-$(cd "$(dirname "$0")/.." && pwd)/step1a/results/wf_v56}"
source "$(dirname "$0")/lib.sh"
PART=all
while [ $# -gt 0 ]; do case "$1" in --part) PART="$2"; shift 2;; *) echo "usage: run_final.sh [--part ours|dev50c|tear|ablation|n300]"; exit 2;; esac; done
case "$PART" in all|ours|dev50c|tear|ablation|n300) ;; *) echo "unknown part $PART"; exit 2;; esac
if [ "${FAKE:-0}" = 1 ] && [ -z "${ENDPOINTS:-}" ]; then ENDPOINTS=fake://local; fi    # laptop test: no server started
if [ -z "${ENDPOINTS:-}" ]; then export V56_DEV50C_OK=1; fi                              # a server run may touch dev50c; ENDPOINTS (laptop) may not
# wf_v5.7 M5 laptop test hooks (step1a/scripts/m5_hooks_v57.py; README "laptop test"): refused on a server run, no effect when unset
if [ "${V56_DEV50C_OK:-}" = 1 ]; then
  for h in TEAR_ENDPOINTS TEAR_MODEL TEAR_FAKE_SCORER TEAR_CAP DEV50C_SANDBOX; do
    [ -z "${!h:-}" ] || { echo "$h is a laptop test hook: refused on a server run (ENDPOINTS unset)"; exit 2; }
  done
fi
trap finish EXIT
case "$PART" in
  all) start_servers 0 1 2 3 4 5 6 7;;
  ours|dev50c|n300|ablation) start_servers 0 1 2 3 4 5 6 7;;
  tear) start_servers 0 1 2;;
esac

# v56 ARGS... : the final runner with the model flags (stdout + stderr to run.log), as v55 in lib.sh
v56() {
  (cd "$REPO/step1a" && "$PY" scripts/final_v56.py "$@" --root "$OUT" --gguf "$GGUF" --gguf-sha "$GGUF_SHA" --cache-prompt "$CACHE" --ctx "$CTX") 2>&1 | tee -a "$LOGS/run.log"
  return "${PIPESTATUS[0]}"
}
declare -A PID PARTOF
# job NAME PART ARGS... (endpoints: the GPUs in $GPUS): runs in the background, log in $LOGS/job_NAME.log
# laptop test: with TEAR_ENDPOINTS the tear jobs use that endpoint (LM Studio, optional --model $TEAR_MODEL) and never --fake (tear has no fake model)
job() {
  local name=$1 part=$2; shift 2
  if [ "$part" = tear ] && [ -n "${TEAR_ENDPOINTS:-}" ]; then
    v56 "$@" --endpoints "$TEAR_ENDPOINTS" ${TEAR_MODEL:+--model "$TEAR_MODEL"} > "$LOGS/job_$name.log" 2>&1 &
  else
    v56 "$@" --endpoints "$(eps $GPUS)" $(fake_flag) > "$LOGS/job_$name.log" 2>&1 &
  fi
  PID[$name]=$!; PARTOF[$name]=$part
}
FAILED_PARTS=()
declare -A BAD
collect() {   # collect NAME... : wait for the jobs, remember failed parts
  for n in "$@"; do if wait "${PID[$n]}"; then log "job $n done"; else log "job $n failed: see $LOGS/job_$n.log"; BAD[${PARTOF[$n]}]=1; fi; done
}
report() {    # report PART... : print the status of the parts
  for p in "$@"; do if [ -n "${BAD[$p]:-}" ]; then log "part $p: failed"; FAILED_PARTS+=("$p"); else log "part $p: done"; fi; done
}

run_one() {
  case "$1" in
    ours)
      GPUS="0 1 2 3" job ours_dev50 ours ours --sets dev50
      GPUS="4 5 6 7" job ours_dev50b ours ours --sets dev50b
      collect ours_dev50 ours_dev50b;;
    ablation)
      GPUS="0 1 2" job noex_dev50 ablation noex --sets dev50
      GPUS="3 4 5" job noex_dev50b ablation noex --sets dev50b
      GPUS="6" job loop1_dev50 ablation loop1 --sets dev50
      GPUS="7" job loop1_dev50b ablation loop1 --sets dev50b
      collect noex_dev50 noex_dev50b loop1_dev50 loop1_dev50b;;
    n300) GPUS="0 1 2 3 4 5 6 7" job n300 n300 n300; collect n300;;
    tear)
      GPUS="0" job tear_dev50 tear tear --sets dev50
      GPUS="1" job tear_dev50b tear tear --sets dev50b
      GPUS="2" job tear_dev50c tear tear --sets dev50c
      collect tear_dev50 tear_dev50b tear_dev50c;;
    dev50c) GPUS="0 1 2 3 4 5 6 7" job dev50c dev50c dev50c; collect dev50c;;
  esac
  report "$1"
}

if [ "$PART" != all ]; then
  run_one "$PART"
else
  log "all parts: wave 1 (tear 0-2, ours 3-4, noex 5-6, n300 7)"
  GPUS="0" job tear_dev50 tear tear --sets dev50
  GPUS="1" job tear_dev50b tear tear --sets dev50b
  GPUS="2" job tear_dev50c tear tear --sets dev50c
  GPUS="3" job ours_dev50 ours ours --sets dev50
  GPUS="4" job ours_dev50b ours ours --sets dev50b
  GPUS="5" job noex_dev50 ablation noex --sets dev50
  GPUS="6" job noex_dev50b ablation noex --sets dev50b
  GPUS="7" job n300 n300 n300
  collect ours_dev50 ours_dev50b
  report ours
  if [ -z "${BAD[ours]:-}" ]; then
    GPUS="3" job loop1_dev50 ablation loop1 --sets dev50
    GPUS="4" job loop1_dev50b ablation loop1 --sets dev50b
  else
    log "loop1 not started: ours failed"; BAD[ablation]=1
  fi
  collect noex_dev50 noex_dev50b n300
  [ -z "${PID[loop1_dev50]:-}" ] || collect loop1_dev50 loop1_dev50b
  report ablation n300
  GPUS="3 4 5 6 7" job dev50c dev50c dev50c
  collect dev50c
  report dev50c
  collect tear_dev50 tear_dev50b tear_dev50c
  report tear
fi
[ ${#FAILED_PARTS[@]} -eq 0 ] || { log "failed parts: ${FAILED_PARTS[*]}"; exit 1; }
