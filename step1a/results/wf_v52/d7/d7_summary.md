# wf_v5.2 D7: draft paper figures (CPU, no LLM)

Script: `step1a/scripts/d7_figures_v52.py` (re-runnable; docstring has usage). Reads dev50 / dev50b only.

Files
- `step1a/results/wf_v52/d7/example.json` (D7.1), `role_data.json` (D7.4 data, from `c3_score_v51.figure_data`), this file.
- OneDrive `report/3_main/wf_v5.2/`: `fig_pipeline.pdf|png`, `fig_role.pdf|png`, `fig_cost.pdf|png`, `tab_progress.md`.

Example chosen: dev50 dialogue PMUL4578, turns 10-12 ("I need a hotel in the west with free parking please." ... "guesthouse instead of a hotel").
Why: loop 1 finds area (west) and type (guesthouse) but not "free parking"; loop-2 cluster L2_accommodation#12 ("parking", 12 mentions, human check = Hotel parking) contains this mention (id 1072). The value sits in one short sentence.

Not sourced / caveats
- The v5.1 loop-2 column "parking" has 14 mentions (c3 input a.columns.json, mention_ids empty); the figure shows the v4.7 run-1 column (12 mentions, mention id 1072). Whether 1072 is in the v5.1 replay column is not verifiable from the files.
- v5.1 column names are the Step 3 names ("location", "entity"); no rename ran. Step 4 has not run for v5.1, so the table row is built from the column values, not from a Step 4 table.
- v4.6 / v4.7 / v4.8 taxi-on values: not scored (n/a). v4.6 loop-2 spans-only value is read from w1.csv (the v4.7 run-1 scoring, same as v4.6 in the report).
- Cost: ours at 500 / 1000 are measured token counts but Step 4 failed there (0/3, aborted); TEAR 500 / 1000 are linear extensions. Values verified against tear_estimate.json (assert in script).
