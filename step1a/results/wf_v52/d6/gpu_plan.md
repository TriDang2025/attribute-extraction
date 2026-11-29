# wf_v5.2 D6 GPU plan

One Colab (or Vast.ai) session, Llama-3.1-8B bf16, vLLM guided, temperature 0, batch-invariant, engine seed 0 (same as v5.0 / v5.1). Notebook: `step1a/colab/S1A_wf52_colab.ipynb` (made by `colab/make_nb52.py`, glue in `scripts/gpu_v52.py`). Nothing was run on a GPU; the full flow passed with fakes on the laptop.

## Cells

| Cell | What | Writes (new folders only) |
|---|---|---|
| 0-6 | GPU check (A100 40 GB+), clone `wf-v5.2`, install (restart once), data and models, model setting | - |
| 5 | load model | `results/wf_v52/gpu/model_load.json` |
| 7 | guided smoke test; stops on any `finish_reason` "error" | - |
| 8-9 | data check, encoders | - |
| 10 | record GPU name; compare with the v5.1 R5 GPU | `gpu/gpu.json` |
| 11 | Step 3 with R3 and R4 OFF (= v5.0 Step 3 prompts) | `gpu/off/<set>/step3` |
| 12 | optional control: Step 3 with R3 + R4 ON again on this GPU (RUN_CONTROL, default False) | `gpu/on_ctrl/<set>/step3` |
| 13 | rename (b09d8a15 fix, names schema v1, no regex) + column clash, on the existing R5 Step 3 | `gpu/r5re/rename/<set>`, `rename/run/<set>` |
| 14 | loop 2 frozen replay (CPU, not re-asked) | `gpu/r5re/rename/w2/<set>`, `gpu/r5re/<set>/input` |
| 15 | Step 4 v5.0 ARMg, seeds 0-2 | `gpu/r5re/<set>/step4_ARMg` |
| 16 | settings, call counts, session time, unguided check | `gpu/settings.json`, `gpu/{off,r5re}/calls.csv` |

Every LLM stage runs through the `Guarded` backend (MAX_CALLS per stage and set: Step 3 900, rename 60, Step 4 140; an unguided or error row stops the cell). `results/wf_v51/r5/` is only read. The v5.1 code writes under one root per flow, so the existing R5 Step 3 files that cells 13-15 read are copied (a few small json files) into `gpu/r5re/<set>/`; the v5.1 code paths are not changed.

## GPU decision (cell 2 of the task)

The GPU of the v5.1 R5 run is not recorded anywhere in the repo (`r5/model_load.json` has model, revision, load time only; no `settings.json` was written). The v5.1 notebook asserted an A100 40 GB+, so it was an A100 of unknown memory size. So the type is unknown: cell 10 records it and prints "unknown".

Note: the Step 3 "v5.0 baseline" and "Step 3 with R3 + R4 off" are the same computation (switches off = v5.0 Step 3 prompts; checked: 346/346 and 300/300 prompts equal). So the off run (cell 11) is the baseline on this GPU, and I did not add a second copy. What a different GPU would confound is R5 (on) vs off, so the optional cell 12 repeats R3 + R4 ON on this GPU. Run it only if the GPU is not the R5 one (or is unknown and you want a clean pair): it costs about the same as cell 11.

## Calls and model time per stage

Measured = from files; estimate = my guess.

| Stage | Calls dev50 / dev50b | Prompt / output tokens (both sets) | Model time | Source |
|---|---|---|---|---|
| Step 3 off (cell 11) | about 522 / 439 (v5.0) | about 788k / 41k | about 2 min (estimate, from the R5 rate); wall about 5-8 min with encoders and CPU steps (estimate) | measured counts: `c3/step3_calls.csv` v5.0 rows |
| Step 3 control on (cell 12, optional) | 525 / 431 (R5) | 809k / 44k | 66 s + 54 s = 2.0 min measured (job seconds of r5 calls) | `c3/step3_calls.csv` v5.1 rows, r5 responses |
| Rename + clash (cell 13) | about 1-3 + 0-2 (v5.0 G4: 1 and 2) plus clash questions (fake run: 2 and 0) | under 15k in (estimate) | under 1 min (estimate) | `results/wf_v50/g4`, fake run |
| Loop 2 replay (cell 14) | 0 (CPU) | - | about 2-5 min CPU (estimate); laptop vectors, few GPU bge-m3 fallbacks | v5.1 plan |
| Step 4 ARMg (cell 15) | 64 / 71 (v5.0 G5; chain 3 seeds) | about 354k / 8.4k | 34 s + 40 s = 1.2 min measured (v5.0 G5) | `results/wf_v50/g5` |
| Model load + setup | - | - | load about 5 min measured (297 s); install and data about 10 min (estimate) | `wf_v50/settings.json` |

Total: about 45 min session with the control skipped, about 50 min with it (estimate; v5.0 whole G4+G5 session was 764 s of which load 297 s). Model time overall is about 5 min; most of the time is setup and CPU.

## Provider and cost

Colab A100 if it connects (needs 40 GB; the cell 0 assert stops otherwise). If it does not, Vast.ai A100 (about $1 for the whole run: check the price before renting). The run is not long enough to need a detached process on the laptop; results go to git from the cells.

## Run

1. Push branch `wf-v5.2` first (your OK; this plan does not push). The notebook clones it.
2. Open `step1a/colab/S1A_wf52_colab.ipynb` in Colab, A100 runtime, Secrets `HF_TOKEN` and `GH_TOKEN` on. Run cells 0-1, 2 (install, restart, rerun 0-1), 3-9.
3. Cell 7 must print finish `stop`; if not, stop and tell Claude.
4. Run 10, 11, (12 only if the GPU differs / unknown and you want the control), 13, 14, 15, 16. Each of 11-16 pushes its results with `colab/sync.sh push-results ... wf_v52`.
5. Disconnect the runtime, tell Claude "GPU done".

## Commit back

All of `step1a/results/wf_v52/gpu/` (cells push it themselves to `wf-v5.2`): `gpu.json`, `model_load.json`, `settings.json`, `off/`, `r5re/`, optional `on_ctrl/`, `calls.csv` files. Scoring is a laptop step afterwards (not part of this job).

## Open issues

- **Step 4 regex patterns.** The Step 4 schemas still carry a regex `pattern` (`s1a/step4_prompts.py` lines 258 and 269, `step4_v43.py` line 85, `step4_v44.py` line 183). The v5.0 G5 ARMg run on A100 was 100% guided with them (no unguided rows; 135 calls, chains finished 6/6), so they do not break guided decoding there. Not changed (frozen). The Step 3 names schema that did fail was fixed in b09d8a15 for the rename; the Step 3 names calls in cell 11 use the frozen v4.4 schema as in R5 (they finished guided in R5).
- The GPU of the v5.1 R5 run is unknown (above).
- `wf-v5.2` is not pushed; the notebook clones it from GitHub.
