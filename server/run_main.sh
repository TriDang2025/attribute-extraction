#!/usr/bin/env bash
# wf_v5.5 S4 + S5 (diary Dec 3); wf_v5.6: prompt cache off by default (env.sh CACHE), a row that is not guided (unguided retry) is kept and
# counted (cost.json "unguided"; the stage stops above 2% of its rows or on finish_reason error; STRICT_GUIDED=1 = old rule; ALLOW_UNGUIDED is ignored). bash server/run_main.sh   (inside tmux; about 1.5-3 h on 7 x P40, estimate). Run after run_tests.sh.
# S4: runs a (R3 off, R4 off), b (R4 on), c (R3 + R4 on): Step 3 in full, then rename + column clash + loop 2 (frozen), on dev50 and dev50b.
#     Each run gets 2 GPUs (a: 0-1, b: 2-3, c: 4-5) -> results/wf_v55/s4/<run>/. Run a reuses the S3 dev50 Step 3.
# S5: Step 4 v5.0 seed 0 with --p1-batch 40 --pair-cols 25 on the wf_v4.5 n300 Step 3 output, GPU 6 -> results/wf_v55/s5/step4.
# A rerun skips what is done. Ends with "done" or "failed" (each job's log: results/wf_v55/logs/job_<name>.log).
source "$(dirname "$0")/lib.sh"
trap finish EXIT
start_servers 0 1 2 3 4 5 6

job_run() {   # job_run RUN GPU GPU
  local run=$1; shift
  local ep; ep=$(eps "$@")
  v55 step3 --run "$run" --endpoints "$ep" $(fake_flag) && v55 post --run "$run" --endpoints "$ep" $(fake_flag) && v55 cost --run "$run" > /dev/null
}

declare -A JOBS
log "S4 runs a, b, c and S5 in parallel"
job_run a 0 1 > "$LOGS/job_a.log" 2>&1 & JOBS[a]=$!
job_run b 2 3 > "$LOGS/job_b.log" 2>&1 & JOBS[b]=$!
job_run c 4 5 > "$LOGS/job_c.log" 2>&1 & JOBS[c]=$!
v55 s5 --endpoints "${EP[6]}" $(fake_flag) > "$LOGS/job_s5.log" 2>&1 & JOBS[s5]=$!

FAILED=()
for name in a b c s5; do
  if wait "${JOBS[$name]}"; then log "job $name done"; else log "job $name failed: see $LOGS/job_$name.log"; FAILED+=("$name"); fi
done
[ ${#FAILED[@]} -eq 0 ] || { log "failed jobs: ${FAILED[*]}"; exit 1; }
