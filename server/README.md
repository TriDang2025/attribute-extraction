# wf_v5.5 server runs

Do `SETUP.md` first, once. Then run two commands, one after the other, inside `tmux` so you can log out:

```bash
tmux new -s v55
cd ~/attribute-extraction
bash server/run_tests.sh      # S2 + S3: smoke test, repeatability, speed, v5.0 Step 3 on dev50 (about 0.5-1.5 h)
bash server/run_main.sh       # S4 + S5: runs a / b / c on dev50 + dev50b, Step 4 at 300 dialogues (about 1-3 h)
```

- Detach with `Ctrl-b d`. Come back with `tmux attach -t v55`.
- Each script ends with `done` or `failed`. On `failed`, send `step1a/results/wf_v55/logs/` (all of it).
- Running a script again skips the finished parts. It never reruns a model call that already has an answer.
- The times are estimates from the laptop's token counts. The speed check in `run_tests.sh` gives the real P40 speed.

| script | GPUs | what it writes (under `step1a/results/wf_v55/`) |
|---|---|---|
| `run_tests.sh` | 0-7 | `s2/smoke.json`; `s2/rep/` (probe runs and `compare_*.json`); `s2/speed/gpu<i>/probe.json`; `s4/a/dev50/step3` |
| `run_main.sh` | 0-6 | `s4/{a,b,c}/` (Step 3, rename, loop 2, `cost.json`, `calls.csv`); `s5/step4/` |

Send the outputs back with:

```bash
cd ~/attribute-extraction
tar czf wf_v55_out.tgz step1a/results/wf_v55
ls -l wf_v55_out.tgz
```

Notes:
- The scripts start one `llama-server` per GPU, on ports 8080-8087, and stop them at the end. Server logs: `logs/server_gpu<i>.log`.
- A stage stops on purpose if a call loses guided decoding (an answer that is not guided JSON). Send the logs, and don't edit anything.
- Nothing here runs on dev50c.

## wf_v5.6 final runs (`run_final.sh`)

Prompt cache is off by default (`CACHE=on` turns it on; with it on, only 16/20 probe answers matched the cache-off ones). `run_tests.sh` repeats the 20 probe prompts on GPU 0 twice with the cache off and logs `N/20 PASS|CHECK` (target 20/20, not fatal).
An unguided row is kept, warned about once and counted in `cost.json` under `"unguided"`. A stage stops only on `finish_reason` error or when more than 2% of its rows are unguided. `STRICT_GUIDED=1` restores the old stop; `ALLOW_UNGUIDED` is ignored.

```bash
bash server/run_final.sh                  # all parts, 8 GPUs, about 2-3 h (estimate), output step1a/results/wf_v56/
bash server/run_final.sh --part ours      # or: ablation | n300 | tear | dev50c   (each alone, skips what is done)
```

Settings: R4 on, R3 off, prompt cache off, unguided rows kept. Each part prints `part <name>: done` or `failed`; logs in `step1a/results/wf_v56/logs/` (`job_<name>.log`). The root is new on purpose: the response cache key ignores the GPU, the endpoint and `cache_prompt`, so no wf_v55 folder is reused.

| part | what | GPUs alone / in "all" | estimate (1 P40 per job, not measured) |
|---|---|---|---|
| ours | Step 3, loop 2 (real since wf_v5.7: Step 1b, evidence check with GLiNER, naming), rename + fixes F1-F4, Step 4 seeds 0-2 on dev50 and dev50b -> `ours/<set>/` | 0-3 + 4-7 / 3, 4 | about 1 h per set |
| ablation | `noex` = no worked examples (same pipeline) -> `ablation/noex/<set>/`; `loop1` = Step 4 on the loop-1 columns only, needs `ours` -> `ablation/loop1/<set>/` | 0-2, 3-5, 6, 7 / 5, 6 (noex), 3, 4 (loop1) | noex about 1 h; loop1 10-20 min |
| n300 | Step 4 at 300 dialogues, seeds 0-2 -> `n300/step4/` | 0-7 / 7 | 30-60 min |
| tear | TEAR level 3 + recommendation, dev50, dev50b, dev50c -> `tear/results/` | 0, 1, 2 / 0, 1, 2 | 1.5-2 h per set (the longest part) |
| dev50c | corpus + Step 1a-2 (eigengap k, CPU), names, Step 3, loop 2 (real), rename, Step 4 -> `dev50c/ours/` | 0-7 / 3-7 | 40-60 min |

Estimates: Step 3 is about 400K prompt + 35K output tokens per set; at about 700 prompt tok/s and 22 output tok/s that is 35 min per set, plus Step 4 and rename. TEAR is 109 calls and 399K / 9.4K tokens per set plus the coherence calls (the wf_v5.2 estimate was 85 min per set on an L4). `run_tests.sh` gives the real P40 speed. "All" = about 2-3 h because TEAR (1 GPU per set) is the longest job.

Order in "all": wave 1 = tear on GPUs 0-2, ours 3-4, noex 5-6, n300 7. When ours is done: loop1 on 3-4. When all but tear are done: dev50c on 3-7.

What to unpack first (`v55_data.tgz` as before, plus `v56_data.tgz` from `bash server/pack_final.sh` on the laptop; then SETUP.md step 8 for GLiNER):
- `tear` needs `v56_data.tgz` (pool, SFR embedding cache, the three `conversation_<set>.jsonl`, the three `previews_<set>.jsonl`).
- `ours` / `noex` / `dev50c` need GLiNER (`models/gliner_medium-v2.1`, `server/setup_gliner.sh`): loop 2 is real since wf_v5.7 (evidence check = bge-m3 + GLiNER on the CPU).
- `dev50c` builds its own corpus (from `tear/data/conversation/pool.jsonl`) and Step 1a-2 on the server CPU (about 20-40 min, estimate; GLiNER + bge-m3), k by the eigengap rule (`results/graph_v22_dev50c/k_select.json`). Real runs are refused on the laptop and without `V56_DEV50C_OK=1` (the script sets it on a server run). Score with `dev50c_score_v57.score_dev50c(root)` (called by `score_final.py`).

Send back: `tar czf wf_v56_out.tgz step1a/results/wf_v56 step1a/results/graph_v22_dev50c` (and `ls -l`). On `failed`, send `step1a/results/wf_v56/logs/`.

## wf_v5.7 model switch: Q8 or F16 (M4)

- The model comes only from `GGUF` and `GGUF_SHA` (env.sh, or on the command line). Every part, TEAR included, uses the servers started with that file, so one final run uses one GGUF.
- `CTX` follows the file name: a GGUF with `F16` in its name gets `CTX=16384` (16 GB of weights plus the KV cache in 24 GB); any other gets 32768. Override with `CTX=...`. The runners cap prompts at `CTX - 2768` and answers at `CTX - prompt - 64` (unchanged for Q8).
- Longest prompt + answer seen per stage (`step1a/results/wf_v57/m4/ctx_check.csv`): Step 3 3,411; rename 3,483; loop 2 3,734 (Step 1b 3,120); Step 4 10,879 (dev50, ARMg); Step 4 at 300 dialogues 5,524; TEAR prompts were built for 8K. All fit 16,384.

```bash
# F16 final run (example path; use the sha256 that f16_test.sh printed)
GGUF=$HOME/models/Meta-Llama-3.1-8B-Instruct-F16.gguf GGUF_SHA=<sha256> bash server/run_final.sh
```
- Time with F16 on P40: an estimate of 2.5-4x the Q8 times (decode reads ~1.9x more bytes; prompt processing loses the int8 kernels and P40 FP16 is slow). Use the s/call ratio of your F16 test (262 calls) for the real factor.

## wf_v5.7 laptop test of the whole script (M5)

`run_final.sh` with no `--part` runs end to end on the laptop with the fake model for our parts and LM Studio for TEAR. Load the 1B model first (`lms load llama-3.2-1b-instruct --context-length 32768 --gpu off --ttl 259200 --yes`; 32K because LM Studio splits the context over its 4 parallel slots and the 3 TEAR jobs run at once). Laptop only: every hook below is refused when `ENDPOINTS` is unset (a server run) and does nothing when unset.

```bash
CHK_MODELS=C:/Users/nguye/models FAKE=1 TEAR_ENDPOINTS=http://localhost:1234 TEAR_MODEL=llama-3.2-1b-instruct TEAR_FAKE_SCORER=1 TEAR_N=1 TEAR_CAP=1024 DEV50C_SANDBOX=dev50b \
  OUT=<scratch> PY=C:/Users/nguye/venvs/chunking/Scripts/python.exe bash server/run_final.sh
```
- `TEAR_ENDPOINTS` / `TEAR_MODEL`: the tear jobs use this endpoint and no `--fake`. `TEAR_FAKE_SCORER=1` (needs `TEAR_ENDPOINTS`): fake coherence scorer (LM Studio has no `/tokenize`). `TEAR_N` = texts per set; `TEAR_CAP` = cap on every TEAR answer (unset = TEAR unchanged). A `TEAR_N` run never writes `DONE_tear`; its steps still skip on a rerun.
- `DEV50C_SANDBOX=dev50b`: the `dev50c` part and `tear dev50c` use the dev50b texts, previews and gold under the dev50c names. Everything goes under `$OUT/dev50c/sandbox`: while the job runs `step1a/results/graph_v22_dev50c` is a directory junction to `$OUT/dev50c/sandbox/graph_v22_dev50c` (removed afterwards; a real folder there makes the run refuse), and the bge-m3 cache is a copy in the sandbox. The Step 1a-2 part runs for real on the CPU (about 5 min, chunking venv).
- A rerun skips everything done. Score the sandbox with `DEV50C_SANDBOX=dev50b python -c "import dev50c_score_v57 as S; S.score_dev50c('<OUT>')"` (reads dev50b gold only).
