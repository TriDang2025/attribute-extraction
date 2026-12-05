#!/usr/bin/env bash
# wf_v5.7 M5: all-parts wave mode on the laptop (fake model, TEAR on LM Studio 1B, dev50c sandbox), then a rerun that must skip everything.
cd "$(dirname "$0")/../../../.."
export CHK_MODELS=C:/Users/nguye/models FAKE=1 TEAR_ENDPOINTS=http://localhost:1234 TEAR_MODEL=llama-3.2-1b-instruct TEAR_FAKE_SCORER=1 TEAR_N=1 TEAR_CAP=1024 DEV50C_SANDBOX=dev50b OUT=C:/Users/nguye/AppData/Local/Temp/claude/s/708362371089/scratchpad/m5_run1 PY=C:/Users/nguye/venvs/chunking/Scripts/python.exe
for r in 1 2; do
  echo "[$(date '+%F %T')] M5 run $r start"; s=$SECONDS
  bash server/run_final.sh; rc=$?
  echo "[$(date '+%F %T')] M5 run $r exit $rc in $((SECONDS-s)) s"
done
echo "[$(date '+%F %T')] M5 all done"
