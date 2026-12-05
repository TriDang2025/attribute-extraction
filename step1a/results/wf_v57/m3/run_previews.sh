#!/usr/bin/env bash
# wf_v5.7 M3: BART surrogate previews for dev50, dev50b, dev50c (laptop CPU, ~85 min estimate). Skips a set whose previews file has 50 lines.
cd "$(dirname "$0")/../../../../tear"
for s in dev50 dev50b dev50c; do
  out=data/conversation/previews_$s.jsonl
  if [ -f "$out" ] && [ "$(wc -l < "$out")" -eq 50 ]; then echo "[$(date '+%F %T')] $s: done before, skipped"; continue; fi
  echo "[$(date '+%F %T')] $s: start"
  python -m surrogate.predict --model C:/Users/nguye/tear_models/surrogate_conversation_cont2 --input data/conversation_$s.jsonl --out "$out" || { echo "[$(date '+%F %T')] $s: FAILED"; exit 1; }
  echo "[$(date '+%F %T')] $s: done, $(wc -l < "$out") rows, $(stat -c %s "$out") bytes"
done
echo "[$(date '+%F %T')] all previews done"
