#!/usr/bin/env bash
# Laptop: bash server/pack_data.sh -> v55_data.tgz (repo root): the files the server needs that are not in the public git repo
# (MultiWOZ data and ids, bge-m3 vector caches, wf_v4.5 corpora, the Llama-3.1 tokenizer copy). TEAR files are not included (not today).
set -euo pipefail
cd "$(dirname "$0")/.."
FILES=(
  chunking/data/MULTIWOZ2.4.zip chunking/data/conversation_ids.txt chunking/data/conversation_texts.jsonl chunking/data/cache/bge-m3.pkl
  step1a/data/cache/bge-m3.pkl step1a/data/mwoz22_spans.csv step1a/data/wf_v45_corpora step1a/data/wf_v46_corpora
  server/tokenizer_llama31
)
tar czf v55_data.tgz "${FILES[@]}"
ls -l v55_data.tgz
sha256sum v55_data.tgz
