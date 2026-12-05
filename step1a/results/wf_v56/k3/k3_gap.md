# K3: why is the P40 (Q8_0 GGUF, llama.cpp) below vLLM (bf16)?

Run a (R3 off, R4 off = the v5.0 pipeline), dev50 + dev50b, scorer `r0_taxi_v51.found_l2` on `ctxsplit/final_columns.json`.

## TL;DR

- Score, taxi rule on (as C3 / score_v55): vLLM v5.0 = 33/40 | 34/41; P40 cache on = 30/40 | 31/41; P40 cache off = 29/40 | 30/41. Taxi rule off: vLLM 34/40 | 30/41, P40 on 30/40 | 28/41, off 29/40 | 26/41. The gap is -3 | -3 (taxi on).
- The right vLLM reference for run a is v5.0 (not C3's 35|37, which has R3+R4). Its Step 3 is `results/wf_v46/y3/<set>/step3` + context split big40 (`results/wf_v50/g3/ctxsplit/big40`).
- The cache-off run does not recover it (-1 on both sets). So the cache is not the cause; on vs off differ only by noise.
- The gap is spread over several stages, not one. Same prompts give different answers already at the first stage (names: only 33% identical, 68% same not_attribute decision) and at the split stage (62% same part count). Everything after names has different prompts, so it cannot be compared one to one.
- Clean per-stage signals: P40 names label fewer clusters "not_attribute" (124 vs 184 of 945), and the split stage gives fewer parts (21 of 61 jobs fewer, 2 more; 9-10 clusters not split at all, vLLM 0).
- Lost vs vLLM: the train time pair (arrive by / leave at) on both sets, plus postcodes (dev50), hotel address and train duration (dev50b). The attributes in the brief (departure, destination, hotel stars/type) do not match: they are found in all runs (Train destination is even gained by the P40).
- Cheap GPU test: replay the 61 split prompts + 201 names prompts (262 calls) on the P40 with an F16 GGUF; about 8 calls if only the lost train time clusters.

## Prompt check

Prompts are compared by `prompt_sha` per job id. Names (201 jobs), split (61) and rescue_q (61-70) prompts are the same in all three runs. merge_q, rescue_n, reconcile and dupcheck prompts differ, because they contain names, merge pairs or columns from earlier answers: vLLM vs P40 only 1-2 of ~90 merge_q, 6 of 61 rescue_n, 0 of 248 reconcile and 0 of 20 dupcheck prompts are identical. P40 on vs off also differ often (reconcile 192 of 262, dupcheck 18 of 20), because names differ 2-11%.

"Same answer" = same JSON content (whitespace ignored; the backends format JSON differently). "Same decision" = what Step 3 acts on: names / rescue_n = the set of clusters named not_attribute, split = number of parts, other stages = the whole answer.

## Stage table (dev50 + dev50b together)

| stage | comparison | jobs in both | same prompt | prompt differs | same answer / same prompt | same decision / same prompt |
|---|---|---|---|---|---|---|
| names | vLLM vs P40 on | 201 | 201 | 0 | 67/201 (0.333) | 136/201 (0.677) |
| names | vLLM vs P40 off | 201 | 201 | 0 | 70/201 (0.348) | 135/201 (0.672) |
| names | P40 on vs off | 201 | 201 | 0 | 179/201 (0.891) | 196/201 (0.975) |
| merge_q | vLLM vs P40 on | 89 | 2 | 87 | 2/2 | 2/2 |
| merge_q | vLLM vs P40 off | 90 | 1 | 89 | 1/1 | 1/1 |
| merge_q | P40 on vs off | 146 | 105 | 41 | 104/105 (0.990) | 104/105 |
| rescue_n | vLLM vs P40 on | 61 | 6 | 55 | 3/6 | 6/6 |
| rescue_n | vLLM vs P40 off | 60 | 6 | 54 | 3/6 | 6/6 |
| rescue_n | P40 on vs off | 116 | 68 | 48 | 66/68 (0.971) | 67/68 (0.985) |
| rescue_q | vLLM vs P40 on | 63 | 63 | 0 | 41/63 (0.651) | 41/63 (0.651) |
| rescue_q | vLLM vs P40 off | 61 | 61 | 0 | 40/61 (0.656) | 40/61 (0.656) |
| rescue_q | P40 on vs off | 70 | 70 | 0 | 70/70 (1.000) | 70/70 |
| splitk | vLLM vs P40 on | 61 | 61 | 0 | 0/61 (0.000) | 38/61 (0.623) |
| splitk | vLLM vs P40 off | 61 | 61 | 0 | 0/61 (0.000) | 38/61 (0.623) |
| splitk | P40 on vs off | 61 | 61 | 0 | 42/61 (0.689) | 55/61 (0.902) |
| reconcile | vLLM vs P40 on | 250 | 0 | 250 | n/a | n/a |
| reconcile | vLLM vs P40 off | 248 | 0 | 248 | n/a | n/a |
| reconcile | P40 on vs off | 262 | 70 | 192 | 51/70 (0.729) | 51/70 |
| dupcheck | vLLM vs P40 on | 20 | 0 | 20 | n/a | n/a |
| dupcheck | vLLM vs P40 off | 20 | 0 | 20 | n/a | n/a |
| dupcheck | P40 on vs off | 20 | 2 | 18 | 2/2 | 2/2 |

Names and split are the two stages with identical prompts and a large difference. Split part counts (61 jobs): vLLM 4 parts x51, 2 x8, 3 x2; P40 on 4 x34, 2 x16, 1 x9, 3 x2; P40 off 4 x35, 2 x13, 1 x10, 3 x3. Not_attribute clusters in the 945 names answers: vLLM 184, P40 on 124, P40 off 125. vLLM at temp 0 has its own noise (memory note: 18% in an earlier run), so part of vLLM vs P40 may be vLLM noise (not measured here).

## Per-attribute trace (lost vs vLLM, taxi rule on)

G2 trace (`g2_trace_v50.trace_set`) on the P40 Step 3 + split. Stop: S3 = cluster / split mixed it, S6 = joined in a column. Parts = split parts of that cluster in vLLM / P40 on / P40 off.

| set | attribute | P40 on stop (first / last) | P40 off stop (first / last) | cluster; parts vLLM/on/off | where it goes wrong |
|---|---|---|---|---|---|
| dev50 | Train arrive by | S3 / S3 | S3 / S3 | E1#1; 2/0/0 | split gives 1 part on the same prompt (vLLM 2: time_str, time_int); cluster stays mixed (p0.35) |
| dev50 | Train leave at | S6 / S6 | S6 / S6 | E1#1; 2/0/0 | same; ends in column "departure day" (p0.59) |
| dev50 | Hotel postcode | S3 / S6 | S3 / S6 | E0#6; 2/2/2 | split fine (p1.00), then the final join into "reference number" (p0.06): reconcile |
| dev50 | Restaurant postcode | S6 / S6 | S6 / S6 | E2#4; 0/0/0 | joined into "location str" (p0.29): reconcile / merge |
| dev50 | Restaurant requested day | found | S6 / S6 | E2#11; 2/4/0 | cache off only: joined into "restaurant name" (p0.27) |
| dev50b | Train arrive by | S3 / S6 | S3 / S3 | E0#3; 2/2/0 | on: split ok, final column "time str" mixed (p0.56); off: no split |
| dev50b | Train leave at | S3 / S3 | S3 / S3 | E0#3; 2/2/0 | on: part "time int" p0.52; off: no split, joined into "destination" |
| dev50b | Train duration | S6 / S6 | S6 / S6 | E0#15; 0/0/0 | joined into "reference number" / "travel time" with E0#14 (p0.38); loop 2 S8 |
| dev50b | Hotel address | S6 / S6 | S6 / S6 | E1#23; 0/0/0 | six clusters joined into one "address" column (p0.57) |
| dev50b | Taxi departure | S1 / S9 | found | E3#37 | on only: the taxi mentions sit in the restaurant entity (taxi rule), not a Step 3 issue |
| dev50b | Restaurant name | found | S6 / S6 | E3#46; 0/0/0 | cache off only: split part joined (p0.58) |

(Parts 0 = the cluster was not split.) Gained by the P40 (not found by vLLM): Train destination (both sets, both cache settings), Taxi leave at (dev50b, cache on). Hotel stars and hotel type are found by vLLM and both P40 runs; Train departure by all runs on dev50. Raw tables: `trace_P40on_dev50.csv`, `trace_P40on_dev50b.csv`, `trace_P40off_dev50.csv`, `trace_P40off_dev50b.csv`.

## Cause

- Not one stage. Two kinds of loss: (1) split stage: on the same prompt the P40 gives fewer parts, so the mixed train time cluster stays whole (dev50 train arrive/leave; dev50b with the cache off); (2) later joins (reconcile, merge): postcodes, hotel address, train duration land in a wrong or generic column. The later prompts differ from vLLM's because the names already differ, so for (2) it cannot be separated whether the backend or only the different earlier answers cause it.
- Quantisation or backend (Q8_0 vs bf16, llama.cpp vs vLLM batching) is the most likely reason for the systematic part (fewer not_attribute names, fewer split parts), but this is not proven: one run of each, and vLLM has its own temp-0 noise.
- Cache: not the cause. P40 on vs off agree on names 97.5% (decision), split 90%, rescue_q 100%; found L2 is -1 | -1 with the cache off.
- Counts are small (3 attributes of difference, 61 split jobs, 1 run each), so treat the shares as indicative.

## Cheap GPU test

Replay the identical-prompt stages on the P40 with an F16 GGUF of Llama-3.1-8B (about 16 GB, fits one 24 GB P40; fp16 speed on Pascal is unknown, probably slow):
- Minimal: the 2 split prompts of the lost train time clusters (`train_info_c_n50_splitk_E1-1_r1` dev50, `train_schedule_c_n50b_splitk_E0-3_r1` dev50b) = 2 calls, plus their names batches (about 6 calls). Does F16 give 2 parts like vLLM?
- Fuller: all 61 split prompts + 201 names prompts = 262 calls (about 10-20 min at the roughly 2 s per call of the Q8 run; longer if fp16 is slow). Compare the same decisions as the stage table: if F16 is much closer to vLLM than Q8 (names decision from 0.68, split from 0.62 toward about 0.9), quantisation is the cause; if not, it is the backend or vLLM noise. A second vLLM run on the same prompts would give vLLM's own noise floor (not possible on the P40).
- Prompts can be reused as they are from `results/wf_v55/s4/a/<set>/step3/prompts/` (same prompt_sha as vLLM).

## Files

- script: `step1a/scripts/k3_gap_v56.py` (CPU, about 6 s)
- `step1a/results/wf_v56/k3/stage_table.csv` (stage x comparison, both sets together), `answers_by_family.csv` (per set), `trace_<variant>_<set>.csv`, `k3_data.json` (found sets, lost, gained, part counts)
