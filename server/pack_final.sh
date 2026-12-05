#!/usr/bin/env bash
# Laptop: bash server/pack_final.sh -> v56_data.tgz (repo root): what run_final.sh needs beyond v55_data.tgz (wf_v5.6 K4).
# Run after: final_v56.py dev50c-corpus, dev50c-1a (Step 1a-2 of dev50c), tear/data_build/dev50.py for dev50 / dev50b, tear_v56.build_dev50c_input and the
# BART previews of the three sets (README). Missing files are listed and the pack stops. Untar in the repo root on the server.
set -euo pipefail
cd "$(dirname "$0")/.."
FILES=(
  step1a/data/wf_v56_corpora/dev50c.jsonl step1a/results/graph_v22_dev50c
  tear/data/conversation/pool.jsonl tear/data/conversation/levels.json tear/data/conversation/embeddings_sfr-embedding-mistral-q4_k_m.json
  tear/data/conversation_dev50.jsonl tear/data/conversation_dev50b.jsonl tear/data/conversation_dev50c.jsonl
  tear/data/conversation/previews_dev50.jsonl tear/data/conversation/previews_dev50b.jsonl tear/data/conversation/previews_dev50c.jsonl
)
MISSING=(); for f in "${FILES[@]}"; do [ -e "$f" ] || MISSING+=("$f"); done
[ ${#MISSING[@]} -eq 0 ] || { echo "missing: ${MISSING[*]}"; exit 1; }
[ "${DRY_RUN:-0}" = 1 ] && { echo "all ${#FILES[@]} paths there"; exit 0; }
tar czf v56_data.tgz "${FILES[@]}"
ls -l v56_data.tgz
sha256sum v56_data.tgz
