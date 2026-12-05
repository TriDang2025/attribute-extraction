#!/usr/bin/env bash
# Laptop: bash server/pack_final.sh -> v56_data.tgz (repo root): what run_final.sh needs beyond v55_data.tgz (wf_v5.6 K4, wf_v5.7 M1/M2).
# wf_v5.7: dev50c is built on the server (corpus + Step 1a-2 inside `--part dev50c`), so the dev50c corpus and results/graph_v22_dev50c are NOT packed;
# the GLiNER model (gliner_medium-v2.1 + the deberta-v3-base config / tokenizer it points to) is packed under models/ (CHK_MODELS, env.sh).
# The dev50c gold (results/wf_v50/g0, only read by dev50c_score_v57) is in git, nothing to pack. Run after: tear/data_build/dev50.py for dev50 / dev50b,
# tear_v56.build_dev50c_input and the BART previews of the three sets (README). Missing files are listed and the pack stops.
# Untar in the repo root on the server.
set -euo pipefail
cd "$(dirname "$0")/.."
MODELS="${CHK_MODELS:-$HOME/models}"
GLINER=(gliner_medium-v2.1/gliner_config.json gliner_medium-v2.1/model.safetensors deberta-v3-base/config.json deberta-v3-base/spm.model deberta-v3-base/tokenizer_config.json)
FILES=(
  # --- wf_v5.7 M2: the TEAR pool is the source of the dev50c corpus (only id and text are read) -------------------------------------------
  tear/data/conversation/pool.jsonl
  # --- TEAR block (worker B / lead): TEAR inputs and previews ------------------------------------------------------------------------------
  tear/data/conversation/levels.json tear/data/conversation/embeddings_sfr-embedding-mistral-q4_k_m.json
  tear/data/conversation_dev50.jsonl tear/data/conversation_dev50b.jsonl tear/data/conversation_dev50c.jsonl
  tear/data/conversation/previews_dev50.jsonl tear/data/conversation/previews_dev50b.jsonl tear/data/conversation/previews_dev50c.jsonl
  # --- end of TEAR block --------------------------------------------------------------------------------------------------------------------
)
MISSING=(); for f in "${FILES[@]}"; do [ -e "$f" ] || MISSING+=("$f"); done
for f in "${GLINER[@]}"; do [ -e "$MODELS/$f" ] || MISSING+=("$MODELS/$f"); done
[ ${#MISSING[@]} -eq 0 ] || { echo "missing: ${MISSING[*]}"; exit 1; }
[ "${DRY_RUN:-0}" = 1 ] && { echo "all $((${#FILES[@]} + ${#GLINER[@]})) paths there"; exit 0; }
tar czf v56_data.tgz "${FILES[@]}" -C "$MODELS" --transform 's,^\(gliner_medium-v2\.1\|deberta-v3-base\)/,models/\1/,' "${GLINER[@]}"
ls -l v56_data.tgz
sha256sum v56_data.tgz
tar tzf v56_data.tgz | awk -F/ '{print $1"/"$2}' | sort -u   # check: tear/... and models/... only
