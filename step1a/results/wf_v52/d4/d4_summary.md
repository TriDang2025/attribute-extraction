# wf_v5.2 D4: TEAR scoring adapter (no TEAR run)

## TL;DR
- **No new adapter was needed.** The wf_v3.6 / v4.1 path already turns TEAR tables into columns and scores them with our rules:
  - `score_tear_v36` (value match to the MultiWOZ 2.2 spans) and `mainclaim_v41.tear_items` (found);
  - the same blind human-check sheet and name match;
  - the taxi rule (`taxi_v51`).

  `scripts/d4_tear_v52.py` runs that path with today's settings and adds the overlap table.
- **Test (gold tables written in TEAR's format = TEAR's ceiling):** 28/40 (0.700) | 28/41 (0.683), taxi rule off and on.
  This equals the wf_v4.1 dry run, so the adapter is unchanged.
  - 2 human-check candidates per set (Hotel internet, parking: yes/no values). They count only when marked real, so the ceiling is up
    to 30/40 | 30/41.
- Ours (v5.1, taxi rule on): 35/40 (0.875) | 37/41 (0.902). That is above TEAR's ceiling with the whole schema given.
- **The old reproduction output** (200 test texts, `tear/results/conversation/te_tear_Lfull_s0.jsonl`) parses fine: 1840 cells,
  42 headers. 7 headers are outside the 35 given (e.g. "Boat name", "Taxi contact number"), so TEAR at level full makes up a few
  columns. It cannot be scored here because test texts have no 2.2 spans.
- **Big caveat (D4.1):** the dev50 / dev50b runs as set up give TEAR the full 35-attribute schema, and its demonstration pool still holds
  our other eval sets. See `tear_inputs.md`.

## Overlap (gold-as-TEAR ceiling vs ours v5.1, taxi rule on; `overlap_template.csv`)

| set | both | ours only | TEAR only | neither |
|---|---|---|---|---|
| dev50 | 24 | 11 | 4 | 1 |
| dev50b | 27 | 10 | 1 | 3 |

- Ours only: the attributes outside TEAR's schema (Train duration / price / trainid; Hotel and Restaurant phone / postcode / address),
  plus internet / parking (the human check).
- TEAR only: dev50 Taxi departure / destination / leave at / arrive by (Step 1a puts the taxi mentions in the restaurant entity, the
  known ceiling); dev50b Taxi arrive by.
- This table is the template. With a real TEAR run, TEAR's numbers will be lower than this ceiling.

## Step 4 schema scores
- Not done. TEAR at level full outputs one table per text with headers taken from the given schema, so its "schema" is the gold schema
  by design. A Step 4 score for TEAR is only meaningful at levels 1–3, where its recommended attributes are new. Revisit after the
  level decision.

## Files
`d4_scores.csv`, `overlap.csv`, `overlap_template.csv`, `tear_<set>_<rule>.csv` (per attribute), `tear_cols_<set>_<rule>.csv`,
`human_check_tear_<set>_<rule>.csv` + key, `old_run_check.txt`, `tear_inputs.md` (D4.1), `tear_gpu_estimate.md` (D4.5).
`fake_<set>.jsonl` (gold tables) is not in git: rebuild it with the script.

## Decisions
1. TEAR level for the baseline: **decided 2026-11-29: level 3 + recommendation (ARW)** (~218 calls, ~797K tokens in, ~170 min L4 for
   both sets, estimate). TEAR's found list = the 18 given attributes it fills + the hidden ones its recommendation adds.
2. **Done 2026-11-29 (approved):** change `tear/eval/reproduce.py` so all 150 eval ids are held out of the demonstration pool (commit 19c0e1b1).
