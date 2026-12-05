# wf_v5.5 server settings, read by the run scripts. Edit the four paths once (SETUP.md step 6).
# Python of the venv made in SETUP.md step 5
PY="${PY:-$HOME/venvs/v55/bin/python}"
# llama-server built in SETUP.md step 3 (llama.cpp tag b11139, commit 42916d83)
LLAMA_SERVER="${LLAMA_SERVER:-$HOME/llama.cpp/build/bin/llama-server}"
# GGUF downloaded in SETUP.md step 4
GGUF="${GGUF:-$HOME/models/Meta-Llama-3.1-8B-Instruct-Q8_0.gguf}"
GGUF_SHA="${GGUF_SHA:-332bcabfdcdb2c2e957b1c3dda6fe7832a814450df1f1393e0f50fd2fe5e3d90}"
# first port; GPU i listens on BASE_PORT + i
BASE_PORT="${BASE_PORT:-8080}"
# context per server: prompts are capped at 30000 tokens (+ answer)
CTX="${CTX:-32768}"
# laptop test only: ENDPOINTS=http://localhost:1234 uses an already running server (LM Studio) and starts nothing;
# FAKE=1 runs Step 3 / post / Step 4 with the fake model; TINY=1 runs only 2 probe prompts per check.
# llama-server prompt cache per request (cache_prompt): off by default since wf_v5.6 (cache on changed answers: 16/20 identical probe answers on vs off).
# on = send true, unset = send nothing (server default). With ENDPOINTS set (LM Studio, not tested with cache_prompt: false) the default is unset.
CACHE="${CACHE:-$([ -n "${ENDPOINTS:-}" ] && echo unset || echo off)}"
# wf_v5.7: GLiNER (loop 2 evidence check, dev50c Step 1a-2) and bge-m3 are looked up in $CHK_MODELS (read at import by chunking/chk/config.py and
# s1a/spans.py: set it before python starts, as here). The data package puts gliner_medium-v2.1 + deberta-v3-base in models/ (SETUP.md step 8).
export CHK_MODELS="${CHK_MODELS:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/models}"
