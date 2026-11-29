# Step 1a Residual Mining on Conversation
Tests Step 1a of the schema-expansion pipeline (OneDrive `TEAR/source_paper/pipeline.pdf`): cluster units of the Conversation dialogues and score them against TEAR's gold attributes. Reuses `../chunking/` (data, bge-m3 encoder, Chroma chunks from `chunking/results/S_n50`) and `../hdbscan/` (UMAP, HDBSCAN, metrics) by import; gold tables from `../tear/data/conversation/`.

## Setup and commands
venv `C:\Users\nguye\venvs\chunking`; in a fresh checkout first `python -I scripts/get_conversation_data.py` (gitignored `tear/data/conversation` files from HF, or `--src DIR`); `python -m pytest -q tests` (650 tests), then the scripts below. spaCy venv: `C:\Users\nguye\venvs\spacy`.
Timings on the laptop CPU for n50:
- `run.py`: about 7 min
- `rescore.py`: 2 min
- `step2.py`: 5 min
- `spans_compare.py`: 2 min
- `plug_in.py`: 5–8 min
- segmentation grid: 41 min

## Layout
- `s1a/units.py`: units: Chroma chunks, oracle segments (gold domain runs), gold values located in the text (3 variants: value, ±10-word window, whole turn).
- `s1a/cluster.py`: HDBSCAN / agglomerative / k-means grid on raw bge-m3 and UMAP-5D.
- `scripts/run.py --limit 50`: main grid.
- `scripts/relabel.py --limit 50`: scores value clusters vs attribute / entity / slot, plus the two-stage test.
- `s1a/segment.py`, `s1a/spans.py`, `scripts/entity_seg.py --limit 50`: entity segmentation (Chroma + bge-m3 at smaller sizes, merge if cosine >= tau and no new entity keyword) and GLiNER generic-label spans, in the two-stage test. GLiNER medium v2.1 in `CHK_MODELS/gliner_medium-v2.1` (its config points to the local `deberta-v3-base`).
  - Flags: `--sizes`, `--taus`, `--snap`, `--keywords`, `--out`, `--chunk-cache`.
  - With no flags it reproduces the original grid exactly.
- `s1a/split.py`: dev = ids[:300] (TEAR pool), test = ids[300:]; `--split dev|test` on the scripts. The n50 runs use dev 0–49.
- `s1a/gold.py`, `s1a/metrics.py`: v2 protocol.
  - Units: every verbatim mention; yes/no and unfound values are non-verbatim.
  - Classes: name and confirmed name merged (33 classes); lenient multi-label B-cubed.
  - `match_all`: a span takes every label at its position.
  - `span_recall`: mention, value and tight recall.
  - Report block: visible/hidden for TEAR levels 1–3, plus bootstrap CI.
  - `scripts/rescore.py`: old vs new protocol.
- `s1a/step2.py`, `scripts/step2.py`: Step 2 with gold entities (normalize, masked context with target mark, type partition, cannot-link constrained agglomerative, ceilings).
  - Adopted setting: `results/v2_n50/chosen_step2_joint.json` (α 0.5, average, t 0.45, type partition, cannot-link).
  - `merge_split_clusters` (C6) was rejected; it stays only as a reported ladder row.
- `scripts/plug_in.py`: Step 2 on predicted entities, original vs chosen stage 2. Defaults (v3): segments 5/25 snap + merge 0.40; spans from the per-turn GLiNER cache; `--step2` (spans) joint, `--step2-gold` window.
  - Best per input (v3): spans → original stage 2 (raw strings, t 0.4); gold mentions → window Step 2.
- `scripts/gliner_labels.py`: GLiNER once per turn without the speaker prefix (`spans.turn_windows`), label sets generic / hand / gold -> `results/v3_n50/gliner_labels/gliner_turn_<set>.jsonl` (threshold 0.3 stored).
- `scripts/step2_window.py`: window Step 2 grid on gold entities -> `results/v3_n50/chosen_step2_window.json`.
- `s1a/spacy_spans.py`, `scripts/spacy_extract.py`, `scripts/spans_compare.py`: GLiNER vs spaCy comparison. spaCy as main extractor was not adopted.
- `data/cache/` (not in git): bge-m3 cache, seeded from the chunking cache.
- Graph tasks 0–9 (pipeline v2 Step 1a without LLM; contract in `GRAPH_CONTRACT.md`):
  - `s1a/mentions.py` (T0 export)
  - `s1a/coverage.py` (T1)
  - `s1a/graph.py` (T2)
  - `s1a/signals.py`, `s1a/stability.py` (T3)
  - `s1a/labels.py` (T4)
  - `s1a/node_filter.py` (T5–T6)
  - `s1a/draft_schema.py`, `s1a/schema_eval.py` (T7–T8)
  - Run: `scripts/export_mentions.py --split dev|test --out results/graph_<split>50`, then `scripts/graph_run.py --run ... --stage coverage|graph|stability|signals|labels|select|schema` (`--chosen <dev chosen.json>` on test). `scripts/label_sheet.py --merge` folds filled label sheets in.
  - Spans use the original Step 2 (raw strings, t 0.4); gold values use the window Step 2.
- wf_v2.1 spans Step 3 variants:
  - `s1a/variants.py` (Variant = span filter + `cluster_fn`, hooked in through `mentions.Inputs.cluster_fn`)
  - `span_filter.py` (A), `shapes.py` (B), `cue.py` (C), `spans_step2.py` (D), `combos.py` (E)
  - Score: `scripts/v21_run.py --part A..E [--split test]` -> `results/v21_<part>[_test]/scores.{csv,md}`
  - Adopted: `E_AB_type` (stop list + code shapes + value-type split, t 0.4). Export with `export_mentions.py --variant E_AB_type --from-run results/graph_<split>50` -> `results/graph_v21_<split>50/`
- wf_v2.2 spans Step 3 variants (on top of wf_v2.1 via `combos.V21`, `V21_FILTER`, `V21_TEXT`):
  - `fold.py` (F), `staged.py` (G), `roleword.py` (H), `multiview.py` (I), `combos22.py` (J)
  - Score: `scripts/v21_run.py --part F..J [--split test]` -> `results/v22_<part>[_test]/`. Adds a one-to-one F1 (Hungarian matching of clusters to classes).
  - Adopted: `fold.CONFIGS["F_m2_t06_bk"]` (fold clusters < 2 members into the nearest kept centroid if cos ≥ 0.6, booking check).
- wf_v3 Loop-1 readiness check (contract `LOOP1_CONTRACT.md`, splits `SPLITS.md`; the fresh split loads only with `split.dialogues("fresh", unseal=True)`):
  - T1: `export_mentions.py --variant F_m2_t06_bk --from-run results/graph_dev50 --out results/graph_v22_dev50`, then `graph_run.py --variant F_m2_t06_bk` (the stability stage re-clusters with the variant) → `results/graph_v22_dev50/`; input hashes in `results/loop1_check/HASHES.md`.
  - T2 `s1a/recall.py`, `scripts/loop1_recall.py` → `results/loop1_check/{recall.csv, recall_by_attr.csv, fig/loop1_recall_at_k.png}` (the v2.2 point is the frozen T1 export; the rebuild must match it).
  - T3 `s1a/missing.py`, `scripts/loop1_missing.py` (frozen mentions + raw GLiNER cache) → `results/loop1_check/missing_attributes.csv`.
  - T5 input `s1a/pilot_input.py`, `scripts/pilot_build.py` → `results/loop1_check/pilot_train/{prompts/*.txt, examples.csv, prompt_stats.md}` → Colab `colab/S1A_llm_colab.ipynb` (`s1a/llm_cache.py`; also T4 `t4_questions.txt` → `contamination_raw.jsonl`) → `pilot_train/responses_<variant>_<tag>.jsonl` → `scripts/pilot_eval.py` (`s1a/pilot_verify.py`, `s1a/pilot_score.py`) → `pilot_train/{decisions,verification,name_check}.csv, scores.md`.
- wf_v3.1 Step-3 pilot fixes (contract `PILOT_V31_CONTRACT.md`, naming rule `NAMING_RULE.md`), on train/hotel/restaurant (E1/E0/E2):
  - `scripts/hint_check.py --encode` (`s1a/hints.py`; window vectors → `results/graph_v22_dev50/spans/window_vectors.npz`, not in git) → `results/loop1_v31/hints.csv`. Window and filtered hints were worse than string hints (train 8% vs 16% same-class), so `v2_hints` is not run.
  - `scripts/pilot_build_v31.py --no-hints` (`s1a/pilot_input.py` `render_v2`, `render_split`, `schema_*`) → `results/loop1_v31/{prompts/, manifest.json, examples.csv, prompt_stats.md}`; split prompts for every cluster with ≥ 8 mentions.
  - Colab `colab/S1A_llm_v31_colab.ipynb` (`s1a/llm_cache.py` parsers) → `results/loop1_v31/responses/<job>.jsonl` → `scripts/pilot_eval_v31.py` (`pilot_verify.decisions_from_v2`, `pilot_score.name_merge`, `rubric_sheet`) → `scores_<ent>.md`, `summary.md`, `name_rubric.csv`.
- wf_v3.5 Colab batch (T8 rerun, T14 oracle split, T18-T20 variant g; `PILOT_V35_BATCH.md`): `scripts/pilot_build_v35.py` (`s1a/oracle_v35.py`, `s1a/role_guard.py`, `pilot_input.render_v3(role_examples=)`) -> `results/loop1_v35/colab/` and `results/loop1_v35/oracle_clusters.csv` -> `colab/S1A_llm_v35_colab.ipynb` -> `results/loop1_v35/colab/responses/`.
- wf_v3.7 (contract `WF_V37_CONTRACT.md`, W2: dev50b and Step 1a v2.3):
  - `split.dialogues("dev50b")` = pool[50:100] (`--split dev50b`, `SPLITS.md`; confirm only, never tune). `scripts/export_mentions.py --split dev50b --limit 50 --variant F_m2_t06_bk --out results/graph_v22_dev50b`, then `graph_run.py --split dev50b --variant F_m2_t06_bk --stage coverage ... --stage labels` (label sheet left unfilled). GT: `scripts/multiwoz_span_labels.py`, `scripts/gt_v35.py --auto-entities` (stage-1 entity ids looked up by `s1a/run_data_v37.entity_ids`) -> `results/loop1_v37/dev50b/gt/`.
  - v2.3 = `combos23.CONFIGS["V23"]` (`--variant V23`; v2.2 + `value_types.value_type_v35` in both type partitions + J split of `roles_v37`: general + learned cue words, unknown-role part; `spans/j_split.json`). `scripts/cue_words_v37.py` -> `cue_words.md`; `scripts/step1a_v23.py` (`s1a/step1a_v37.py` L2 recall, `run_data_v37.entity_data`, W1's `ceiling_v37`) -> `results/loop1_v37/step1a_v22_v23.md`. Driver of the v2.3 exports: `results/run23_v37.sh`.
  - Colab batch (T14 + W3's baseline): `scripts/pilot_build_v37.py` (A orders s0/s1/s2 = None/1/2 and the v3.1 split pass on runs v23d50 / v22d50b / v23d50b; names `<ent>_a_<run>_s<n>`, `<ent>_<run>_split_<cid>_r1`) -> `results/loop1_v37/colab/{prompts/, manifest.json (family a | split | baseline, `run` per job), examples.csv, prompt_stats.md}` -> `colab/S1A_llm_v37_colab.ipynb` -> `colab/responses/` -> `run_data_v37.load_a` (A s0-s2, A s012).

- wf_v3.8 (rules `RULES_V1_2.md`: recall guard + verdict rule v0; batch contract `WF_V38_BATCH.md`):
  - Phase 1 (no LLM): `scripts/dashboard_v38.py` (`s1a/dashboard_v38.py`, `s1a/nosplit_v38.py`) -> `results/loop1_v38/dash/`; `scripts/merges_v38.py` (`s1a/merges_v38.py`) -> `results/loop1_v38/merges/`; `scripts/noise_cases_v38.py` (`s1a/noise_cases_v38.py`) -> `results/loop1_v38/noise/`.
  - Colab batch (tasks 7-9, one stage): `scripts/batch_build_v38.py` (`s1a/batch_v38.py`; needs the gitignored `vectors.npz` of graph_v22_dev50/dev50b) -> `results/loop1_v38/colab/{prompts/, manifest.json, columns.csv, examples.csv, prompt_stats.md}` -> `colab/S1A_llm_v38_colab.ipynb` (`llm_cache` formats dupcheck / evidence) -> `colab/responses/`.

- wf_v4 Step 4 (contract `WF_V4_CONTRACT.md`, batch `WF_V4_BATCH.md`):
  - Inputs: `scripts/inputs_v4.py` (`s1a/step4_inputs.py`) -> `results/wf_v4/inputs/<set>/{a,b,c1,c2}.columns.json, d.canonical.json, f.canonical.json, e_v<k>.prompt.txt, dialogues_used.json`, `token_counts.{csv,md}`, `results/wf_v4/scores/baselines_df.csv`.
  - Batch: `scripts/batch_build_v4.py` (stage 1; reads the inputs and `config/wf_v4_placement.json`) -> `results/wf_v4/colab/{prompts/, manifest.json, chains.json, placement.json}` -> `colab/S1A_llm_v4_colab.ipynb` (`scripts/batch_stage_v4.py` per stage, `s1a/batch_v4.py`) -> `responses/` -> `scripts/assemble_v4.py [--score]` -> `final/<run>/{canonical.json, schema.sql, operations.json}`; `scripts/dry_run_v4.py` (fake model `s1a/batch_v4_fake.py`) -> `manifest_summary.md`.
  - Scores and grading: `scripts/errors_v4.py` (`s1a/step4_errors.py`) -> `results/wf_v4/scores/errors_dev50.{md,csv}`; `scripts/packets_v4.py` (`s1a/step4_grading.py`, prompt `config/wf_v4_grading_prompt.txt`) -> `results/wf_v4/grading/{packets/, key.json, README.md}`; answers saved by hand in `grading/answers/` -> `scripts/read_grades_v4.py` (`s1a/step4_grades.py`) -> `grading/{grades.csv, task11.md}`.
  - Handover: `scripts/handover_v4.py` (`s1a/step4_handover.py`) -> `handover_step4/<set>/{schema.json, schema.sql, operations.json}`, format in `handover_step4/FORMAT.md`.
- wf_v4.5 one command (frozen pipeline, no gold): `scripts/run_pipeline.py` / `s1a/pipeline_v45.run_pipeline` (Step 1a-2 `s1a/corpus_v45.py` -> `results/graph_v22_<set>/`; Step 3/4 frozen code with the corpus registered by `pipeline_v45.use_corpus`) -> `<out>/{schema.sql, attributes.json, cost.json}`. Freeze card `FROZEN_v45.md`. Cost test: `scripts/w4_step1a_v45.py` (Colab, no vLLM; folders to HF `step1a/wf_v45/`), `scripts/w4_cost_v45.py` -> `results/wf_v45/w4/`.
- wf_v4.6 (diary Nov 16, run 2026-11-17; report OneDrive report/3_main/wf_v4.6/): `s1a/pipeline_v46.run_pipeline(..., loops=1|2, step4_seeds)` = v4.5 + LLM entity names (`s1a/entity_names_v46.py` -> `<out>/entity_names.json`; equal names merged in `a.columns.json`, original `a.premerge.columns.json`) + loop 2 (`s1a/loop2_v46.run_loop2`, `config/wf_v46_loop2.json` -> `<out>/loop2/`, runs before the merge). Step 4 `p2_batch` switch (`s1a/step4_p2batch_v46.py`, off by default). GPU: `scripts/gpu_v46.py` + `colab/S1A_wf46_colab.ipynb` (models cell before any s1a import). Raw dev50b Step 1a-2: `results/graph_v22_c_n50b` (= graph_v22_dev50b row for row). Scoring: `scripts/mainclaim_v46.py` (found L2, human-check sheets), `scripts/step4_score_v46.py`, `scripts/loop2_report_v46.py`; `step4_gt.map_handover` reads every entity file; `step4_gt.reachable_by_annotations` = Y1 rule (not adopted).
- wf_v4.7 (diary Nov 17, branch wf-v4.7, loop 2 only): Z1 `scripts/loss_v47.py` (stop point per suggested name) and Z2 `scripts/replay_v47.py` (evidence rules replayed on the cached Step 1b answers, CPU GLiNER) read `results/wf_v46/y3/<set>/loop2/` -> `results/wf_v47/z1|z2/`. Z3 switches in `s1a/loop2_v46.py` + `dupcheck_l2_v41.py`, default off = v4.6, on in `config/wf_v47_loop2.json` (`CONFIG_V47`: min_votes 1, car-rental Step 1b examples, separate_names, name_hint). Z4 GPU: `scripts/gpu_v47.py` + `colab/S1A_wf47_colab.ipynb` (`colab/make_nb47.py`): copies the v4.6 Y3 loop-1 files to `results/wf_v47/z4/run<1-3>/<set>/` and runs loop 2 there; `settings.json` = run agreement + vLLM settings. Z5 `scripts/loss_v47.py --runs results/wf_v47/z4/run1 --out results/wf_v47/z5` + manual `z5/tags.csv`; Z6 `scripts/mainclaim_v47.py` (v4.6 scorer on the 3 runs, new-column clusters only) and `scripts/loop2_report_v47.py` -> `results/wf_v47/z6/`. Run 2026-11-19: 3 runs identical (batch-invariant), found 30/40 | 26/41 (+0), 5/17 new columns real; report OneDrive report/3_main/wf_v4.7/.
  - Status: Step 3 30/40 | 26/41 (same scorer: v4.4 T4 29/40 | 27/41); loop 2 +0 found; LLM names like "location" collapse Step 4 (dev50 1 table); batched pass 2 fixes it (table F1 0.889). Open: Y1 rule, entity-name prompt, PK credit rule, Step 1b "..." descriptions.
- wf_v4.8 (diary Nov 19, branch wf-v4.8): W1 `scripts/mainclaim_v48.py` reads the filled sheets `results/wf_v48/w1/sheets/<set>_human_check_sheet.csv` (real + same_as), reruns the v4.7 run-1 scoring into `results/wf_v48/w1/<set>/` and counts same_as groups (`s1a/human_groups_v48.py`) -> `w1.md|csv`. Result 2026-11-21: found L2 with human check 30/40 -> 32/40 | 26/41 -> 28/41 (loop 1+2: internet, parking). W2 `scripts/replay_v48.py` (fixes `s1a/loop2_fix_v48.py`, config `config/wf_v48_loop2.json`) replays the code steps on `results/wf_v47/z4/run1/<set>/` -> `results/wf_v48/w2/<set>/` (changes.csv, new_columns.csv, columns_l2 / merged_columns / attributes / a2.columns.json = W3 Step 4 input), `w2/tau_sweep.csv`, report `w2/w2.md`: new columns 17 -> 13, real 5/13; dev50 3/4, dev50b 2/9. W3 Step 4: `neutral_ids` chain key of `s1a/step4_v44.py` (variant B, `s1a/step4_neutral_v48.py`: pass 2 lists table_1..n with the pass-1 names as a hint, code names tables by the majority entity of their columns; off = unchanged). `scripts/gpu_v48.py --prepare` writes `results/wf_v48/w3/<set>/input/a_llama44/<run>/a.columns.json` (W2 a2 + mention_ids; loop-2 columns [] since their ids are not mention-table ids); GPU = `colab/S1A_wf48_colab.ipynb` (`colab/make_nb48.py`) -> `w3/<set>/step4_<A|B>/`; scoring `scripts/step4_score_v48.py` -> `w3/{scores.csv, w3.md}`. A fresh worktree needs `step1a/data/` and `tear/data/conversation/` copied (gitignored). W3 run 2026-11-21: 12/12 chains, 4-7 tables (no collapse); pick rule = A (table F1 0.800 | 0.879, grouping 0.913 | 0.757) but A leaves 30-49 dev50b columns unused, B keeps them (GT placed 0.872). Report OneDrive report/3_main/wf_v4.8/ + Overleaf reports/wf_v4.8/.
- wf_v4.9 (diary Nov 22, branch wf-v4.9, pushed 3503ff0f): V1 `s1a/l2ids_v49.py` + `scripts/step4_score_v49.py` give loop-2 mentions `L2_` ids and labels (W1 human-check fallback for internet/parking) -> `results/wf_v49/v1/` (switch off = W3 exactly). V2 `scripts/mainclaim_v49.py` + `results/wf_v49/v2/mapping_draft.csv` (user-confirmed): dev50 loop 1+2 found 33/40, beyond gold 0 both sets. V3 switches `merge_same_entity` (B+M, CPU, after assembly, `scripts/step4_merge_v49.py`) and `p2_reask` (A+R, `s1a/step4_reask_v49.py`, re-ask with a one-line note; `colab/S1A_wf49_colab.ipynb`); scoring + pick rule `scripts/step4_score_v49_v3.py` + `s1a/step4_pick_v49.py` -> `results/wf_v49/v3/{scores.csv, v3.md}`: no variant passes; A+R closest (F1 sum 3.453; fails dev50b s1 internet unused, placed 0.099 below B). V4 `scripts/replay_v49.py`: l1_share 0.1/0.25/0.5 all keep internet and parking separate. Report OneDrive report/3_main/wf_v4.9/ + Overleaf reports/wf_v4.9/. Open: freeze loop 2 (recommended), Step 4 choice (A+R with check 2 relaxed / B+M / try A+R + merge); loop 3 waits.

- wf_v5.0 (diary Nov 23, branch wf-v5.0): G0 sealed dev50c split + gold (`SPLITS.md`, `results/wf_v50/g0/`, do not read before the final check). G1 `scripts/g1_ceiling_v50.py` (`s1a/ceiling_v50.py`; gold list + found from `mainclaim_v49.found_v49`, text mentions = TEAR gold values + MultiWOZ 2.2 spans) -> `results/wf_v50/g1/{g1.md, g1_summary.csv, ceiling_<set>.csv, mentions_<set>.csv}`: every gold L2 attribute is in the text (40/40, 41/41), so misses are pipeline losses.
  G2 `scripts/g2_trace_v50.py` (`s1a/trace_v50.py`: best group per checkpoint clusters -> split -> columns.json -> final scorer groups, found rule of mainclaim_v41; loop 2 from wf_v47 z4 run1 suggestions) -> `results/wf_v50/g2/{g2.md, g2_table.csv, trace_<set>.csv}`. Stop points: S3 mixed clusters (time arrive/leave, station dep/dest) and S6 joins (role-blind or generic Step 3 names, merge yes/no, 3-order vote); dev50b taxi = S1 (own taxi entity, not scored); loop 2 never suggests them (S7).
  G3 (S6): no gold-free join signal found (`results/wf_v50/g3/s6_signals.md`); "no joins" post-step `s1a/nojoin_v50.py` (switch: run it or not), replay `scripts/g3_nojoin_v50.py` -> `results/wf_v50/g3/{g3.md, <set>/final_columns.json, columns_<set>.csv}`: found L2 33->35 | 28->32 but columns 63->143 | 60->123.
  G3 (S3) context split `s1a/ctxsplit_v50.py` (keeps A split decision + part count, reassigns the mentions of split clusters with >= 40 mentions by k-means on bge-m3 left-context vectors; parts keep names/columns), replay `scripts/g3_ctxsplit_v50.py` -> `results/wf_v50/g3/ctxsplit/{g3s3.md, <variant>/<set>/final_columns.json}`: big40 found L2 33->34 | 28->30, no new wrong columns; part names (time str/int) now stale until a GPU rename.
  G4/G5 GPU (`scripts/gpu_v50.py`, notebooks `colab/S1A_wf50_colab.ipynb` (G4 + input build + G5) and `S1A_wf50b_colab.ipynb` (G5 rerun)): G4 renamed 9/9 changed columns (names role-blind: both dev50 train time columns "departure time"); Step 4 input = `results/wf_v50/g5/<set>/input/` (G3 + G4, loop-2 columns as v4.9). First G5 run `step4_ARM` was unguided on every call (guided finish_reason "error"), not scored; rerun `step4_ARMg` guided 100%. Switch `p2_reask2` (`s1a/step4_reask_v50.py`). Scoring `scripts/g5_score_v50.py` + freeze rule `s1a/step4_pick_v50.py` -> `results/wf_v50/g5/{g5.md, scores.csv}`: ARMg frozen as Step 4 v5.0 (F1 sum 3.479; rule 1 fails 1/6 chains; limit: dev50b placed 0.830, 0.064 below B/BM).
- wf_v5.1 R5 GPU job (diary Nov 24, branch wf-v5.1; switches R3 `name_clash` + R4 `naming_context` in `config/wf_v51_roles.json` / `s1a/rolenames_v51.py`, R1/R2 rejected): `scripts/gpu_v51.py` (`--prepare` writes `results/wf_v51/r5/<set>/vectors.npz`, commit it; `--fake` = regression "switches off = v5.0 Step 3 prompts" + full flow with fakes) and `colab/S1A_wf51_colab.ipynb` (`colab/make_nb51.py`). Flow per set: guided smoke test; Step 3 (`pipeline_v45.step3(cfg, snips)`) -> `r5/<set>/step3`; context split big40 + G4-style rename (R4 snippets) + column clash check -> `r5/<set>/ctxsplit`, `r5/rename/<set>`, `r5/rename/run/<set>`; loop 2 replayed (not re-asked) -> `r5/rename/w2/<set>`, Step 4 input `r5/<set>/input`; Step 4 ARMg seeds 0-2 -> `r5/<set>/step4_ARMg`; `r5/settings.json`, `r5/calls.csv`. `Guarded` backend wrapper = MAX_CALLS per stage + no unguided row (finish_reason "error" stops the session). New folders only (cache key ignores guided).
- wf_v5.2 (diary Nov 28, branch wf-v5.2, CPU only): D1 `scripts/d1_wrong_v52.py` (reads c3 summary/clash csv; S0.2 check) -> `results/wf_v52/{s0_check.txt, d1/}`; D2 `scripts/d2_r3_replay_v52.py` (R5 step3 final + R3 "different" pairs re-joined -> gpu_v51.ctx_split -> c3 score) -> `results/wf_v52/d2/` (replay estimate: R3 adds ~all new wrong columns, found +2 dev50 only); D3 `scripts/d3_sheet_v52.py` -> `results/wf_v52/d3/` (blind sheets of new/renamed columns); D4 `scripts/d4_tear_v52.py` (reads TEAR te_*.jsonl or builds gold-as-TEAR from tear pool.jsonl; score_tear_v36 + mainclaim_v41.tear_items + taxi_v51) -> `results/wf_v52/d4/`. D5 `scripts/d5_taxi_probe_v52.py` (deferred, untested). D6 GPU job `scripts/gpu_v52.py` + `colab/make_nb52.py` -> `colab/S1A_wf52_colab.ipynb` (cell 11 Step 3 R3/R4 off -> `results/wf_v52/gpu/off/<set>/step3`; optional control on -> `gpu/on_ctrl`; cells 13-15 = v5.1 cells 11-13 on a copy of R5 Step 3 -> `gpu/r5re/`; r5/ read only). D7 `scripts/d7_figures_v52.py` -> `results/wf_v52/d7/` + OneDrive figures.

## Data links
- `scripts/export_mentions.py` -> `results/graph_<split>50/{docs.jsonl, gold_values.csv, gold_attrs.txt, cache/}`, `<input>/{mentions,clusters,instances}.csv, vectors.npz` -> `scripts/graph_run.py` stages -> `<input>/{coverage.csv, graphs.pkl, stability.csv, nodes.csv, labels.csv, select/, schema/}`
- `../chunking/results/S_n50/chunks/chroma_bge-m3.jsonl` -> `s1a/paths.py` `CHROMA_CHUNKS` -> `scripts/run.py`, `scripts/plug_in.py` (size 50/400)
- `../tear/data/conversation/{pool,test}.jsonl`, `levels.json` -> `s1a/paths.py` `TEAR_DATA` -> `s1a/gold.py`, `s1a/units.py`, `scripts/run.py`
- `scripts/run.py` -> `results/n50/{metrics.csv, summary.md, examples.md, attribute_purity.csv}`
- `scripts/relabel.py` -> `results/n50/relabel.md` (embeddings from the cache)
- `scripts/entity_seg.py` -> `results/n50/{entity_seg.md, entity_seg.csv, entity_seg_examples.md, chosen_seg.json}` and caches `results/n50/entity_seg/{chunks_<a>_<b>.jsonl, gliner_<key>.jsonl}` -> `scripts/plug_in.py`, `scripts/rescore.py`, `scripts/spans_compare.py` (`chunks_25_100`, `gliner_25_100_m45`)
- `scripts/spans_compare.py --export-texts` -> `results/v2_n50/texts.jsonl` -> `scripts/spacy_extract.py` -> `results/v2_n50/spacy_spans.jsonl` -> `scripts/spans_compare.py` -> `results/v2_n50/spans_compare.{md,csv}`, `spans_compare_examples.md`
- `scripts/step2.py` -> `results/v2_n50/{chosen_step2.json, step2.csv, step2.md, step2_examples.md}`; the adopted `chosen_step2_joint.json` -> `scripts/plug_in.py` (`--step2`) -> `results/v2_n50/plug_in.md`
- `scripts/rescore.py` -> `results/v2_n50/{rescore.md, rescore.csv, rescore_examples.md}`; also checks against `results/n50/entity_seg.md`

## Status (2026-10-25)
- 2026-10-25, v3 ported from worktree `../attribute-extraction-v3` (n50 dev):
  - gold mentions on predicted entities 0.744 (K 36), window Step 2;
  - GLiNER spans F1 0.614, value recall 0.887, end to end 0.545 (original stage 2);
  - check run: `results/v3_n50/plug_in_main_check.md`. Not yet checked on test.
- 2026-10-22/23, v2: new protocol, snapped segments and joint Step 2 adopted; the code was built in worktree `../attribute-extraction-v2` and ported here.
  - Results:
    - GLiNER spans F1 0.583 → 0.630
    - end to end 0.344 → 0.456
    - gold mentions on predicted entities 0.549 → 0.672 (K 48)
  - Results in `results/v2_n50/`; reports in OneDrive `TEAR/report/step1a_v2/`.
  - Tuned on the scored 50 dialogues; not yet checked on test.

## History
- 2026-10-21, entity segmentation: 0.470 → 0.549 (Chroma 25/100 + merge 0.45). GLiNER spans find 59–64% of gold values; on matched spans F1 0.530 → 0.583. bge-m3 cosines of adjacent pieces are about 0.35–0.85, so merge cutoffs are 0.45–0.60. `entity_seg.py` takes 25 min on CPU (gliner 0.2.29 pins transformers 5.16.1 in the venv). Report: OneDrive `TEAR/report/step1a_entity_segmentation.md`.
- 2026-10-20, 5% sample: values alone cluster by slot, values with context by entity; two stages (entity, then value) reach B-cubed F1 0.66 with gold entities, 0.47 with Chroma-based entities. Report: OneDrive `TEAR/report/step1a_results.md`.
