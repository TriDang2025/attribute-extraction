# Final tables of C:\Users\nguye\AppData\Local\Temp\claude\s\708362371089\scratchpad\m6_real2

Found L2, taxi rule on / off; cols and wrong cols with the taxi rule on. Method per row in `found_method`: `span, own loop 2` = runs with real loop 2: span rule on the ctxsplit columns + the run's own loop-2 columns, NO human check (dev50c_score_v57.found_l2; comparable across dev50, dev50b, dev50c); `span + frozen loop 2 + human check` = older roots such as wf_v55 (r0_taxi_v51.found_l2; NOT comparable with the first); `span, loop 1 only` = loop-1 ablation. Roles lost / gained are against the reference run, whose method is the frozen one. Step 4: main view (Y1 rule; view in `step4_l2_view`: `spans` = real loop 2 labelled from the run's own files, `spans+hc` = frozen files), mean over the finished chains; chains finished n/3 = seeds 0-2 that ran to the end; GT placed = share of GT columns placed; PK = primary keys right, rule b. `not run` = the part is missing in the root.

## 1. Ours

| part   | set    | found_l2_taxi_on   | found_l2_taxi_off   | cols   | wrong   | roles   | chains_finished   | tables   | table_f1   | grouping_f1   | gt_placed   | pk_b   | found_method     | step4_l2_view   | step4_status   |
|:-------|:-------|:-------------------|:--------------------|:-------|:--------|:--------|:------------------|:---------|:-----------|:--------------|:------------|:-------|:-----------------|:----------------|:---------------|
| ours   | dev50  | -                  | -                   | -      | -       | -       | 0/3               | -        | -          | -             | -           | -      | -                | -               | not run        |
| ours   | dev50b | 11/41              | 9/41                | 15     | 6       | 2       | 3/3               | 13       | 0.509      | 0.616         | 0.260       | 0.717  | span, own loop 2 | spans           | ok             |
| ours   | dev50c | -                  | -                   | -      | -       | -       | 0/3               | -        | -          | -             | -           | -      | -                | -               | not run        |

Roles = found of the 10 attributes of c3_score_v51.ROLE_PAIRS (taxi rule on); per attribute, lost / gained against C:\Users\nguye\repos\attribute-extraction-wf-v5.7\step1a\results\wf_v51\c3: `role_table.csv`. Lost / gained in the table below.

| part   | set    | roles_lost_vs_ref                                                                                     | roles_gained_vs_ref   |
|:-------|:-------|:------------------------------------------------------------------------------------------------------|:----------------------|
| ours   | dev50b | Train leave at; Train arrive by; Train departure; Train destination; Taxi departure; Taxi destination | Taxi arrive by        |

## 2. TEAR vs ours

Found L2 (k/gold), TEAR* = the final TEAR level 3 + recommendation output scored like ours (d4_tear_v52).

| set    | ours_on   | tear_on   | ours_off   | tear_off   | tear_columns   |
|:-------|:----------|:----------|:-----------|:-----------|:---------------|
| dev50  | -         | not run   | -          | not run    | not run        |
| dev50b | 11/41     | not run   | 9/41       | not run    | not run        |
| dev50c | -         | not run   | -          | not run    | not run        |

Overlap (taxi rule on; both / ours only / TEAR only / neither), inside and outside TEAR's 35 attribute names:

| set    | group   | status   |
|:-------|:--------|:---------|
| dev50  | all     | not run  |
| dev50b | all     | not run  |
| dev50c | all     | not run  |

## 3. Ablations (deltas against ours, same metrics)

Loop 1 only: found L2 = the loop-1 span finds of ours' columns (no loop 2, no human check); cols / wrong are ours'. Loop 1 only is scored without L2 ids (it has no loop-2 columns).

| set    | row   | found_on   | found_off   | cols   | wrong   | roles   | chains_n   | tables   | table_f1   | grouping_f1   | gt_placed   | pk_b   | found_method     | step4_l2_view   | step4_status   |
|:-------|:------|:-----------|:------------|:-------|:--------|:--------|:-----------|:---------|:-----------|:--------------|:------------|:-------|:-----------------|:----------------|:---------------|
| dev50  | ours  | -          | -           | -      | -       | -       | -          | -        | -          | -             | -           | -      | -                | -               | not run        |
| dev50  | noex  | -          | -           | -      | -       | -       | -          | -        | -          | -             | -           | -      | -                | -               | not run        |
| dev50  | loop1 | -          | -           | -      | -       | -       | -          | -        | -          | -             | -           | -      | -                | -               | not run        |
| dev50b | ours  | 11         | 9           | 15     | 6       | 2       | 3          | 13       | 0.509      | 0.616         | 0.260       | 0.717  | span, own loop 2 | spans           | ok             |
| dev50b | noex  | -          | -           | -      | -       | -       | -          | -        | -          | -             | -           | -      | -                | -               | not run        |
| dev50b | loop1 | -          | -           | -      | -       | -       | -          | -        | -          | -             | -           | -      | -                | -               | not run        |

`chains_n` = chains finished out of 3.

## 4. Cost

Calls and tokens per part, set and stage (cost.json; rows assembled by code are not calls). unguided = rows answered without guided decoding (cost.json `unguided`).

| part   | set    | stage      |   calls |   prompt_tokens |   output_tokens |   unguided | chains_finished   | status   |
|:-------|:-------|:-----------|--------:|----------------:|----------------:|-----------:|:------------------|:---------|
| ours   | dev50b | step3      |     327 |          315455 |            7122 |          0 | 3/3               | ok       |
| ours   | dev50b | rename     |       0 |               0 |               0 |          0 | 3/3               | ok       |
| ours   | dev50b | step4      |      69 |           58209 |            1460 |          0 | 3/3               | ok       |
| ours   | dev50b | loop2      |      30 |           19524 |            1767 |          0 | 3/3               | ok       |
| ours   | dev50b | all stages |     426 |          393188 |           10349 |          0 | 3/3               | ok       |

Step 4 at 300 dialogues:

| set   | stage   | chains_finished   | status   |
|:------|:--------|:------------------|:---------|
| n300  | step4   | 0/3               | not run  |
