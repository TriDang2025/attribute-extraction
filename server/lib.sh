# Shared functions of run_tests.sh / run_main.sh (sourced, not run).
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO/server/env.sh"
OUT="${OUT:-$REPO/step1a/results/wf_v55}"   # laptop tests: OUT=/tmp/x keeps fake output out of results/
LOGS="$OUT/logs"
mkdir -p "$LOGS"
PIDS=()

log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOGS/run.log"; }

# start_servers GPU... : one llama-server per GPU (or none when ENDPOINTS is set); sets the global URL list EP (index = GPU)
start_servers() {
  EP=()
  if [ -n "${ENDPOINTS:-}" ]; then
    for g in "$@"; do EP[$g]="$ENDPOINTS"; done
    log "using ENDPOINTS=$ENDPOINTS (no server started)"
    return
  fi
  for g in "$@"; do
    local port=$((BASE_PORT + g))
    CUDA_VISIBLE_DEVICES=$g "$LLAMA_SERVER" -m "$GGUF" --host 127.0.0.1 --port "$port" -c "$CTX" -np 1 -ngl 99 \
      > "$LOGS/server_gpu$g.log" 2>&1 &
    PIDS+=($!)
    EP[$g]="http://127.0.0.1:$port"
  done
  log "started ${#PIDS[@]} llama-server(s) on GPUs $*"
}

stop_servers() {
  if [ ${#PIDS[@]} -gt 0 ]; then
    kill "${PIDS[@]}" 2>/dev/null || true
    wait "${PIDS[@]}" 2>/dev/null || true
    log "stopped ${#PIDS[@]} server(s)"
  fi
  PIDS=()
}

# eps GPU... : comma-joined endpoints of those GPUs (each once: with ENDPOINTS set they are all the same)
eps() { local s=""; for g in "$@"; do case ",$s," in *",${EP[$g]},"*) ;; *) s="$s${s:+,}${EP[$g]}";; esac; done; echo "$s"; }

# v55 ARGS... : the runner with the model flags (stdout + stderr to run.log)
v55() {
  (cd "$REPO/step1a" && "$PY" scripts/gpu_v55.py "$@" --root "$OUT" --gguf "$GGUF" --gguf-sha "$GGUF_SHA" --cache-prompt "$CACHE" --ctx "$CTX") 2>&1 | tee -a "$LOGS/run.log"
  return "${PIPESTATUS[0]}"
}

fake_flag() { if [ "${FAKE:-0}" = 1 ]; then echo "--fake"; fi; }

finish() {
  local rc=$?
  stop_servers
  if [ $rc -eq 0 ]; then log "done"; else log "failed (exit $rc): send $LOGS/run.log"; fi
}
