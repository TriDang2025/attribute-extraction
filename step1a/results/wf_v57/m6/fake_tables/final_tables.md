# Final tables of C:\Users\nguye\AppData\Local\Temp\claude\s\708362371089\scratchpad\m6_fake

Found L2 = human-check rule (r0_taxi_v51.found_l2), taxi rule on / off; cols and wrong cols with the taxi rule on. Step 4: main view (Y1 rule, spans+hc), mean over the finished chains; chains finished n/3 = seeds 0-2 that ran to the end; GT placed = share of GT columns placed; PK = primary keys right, rule b. `not run` = the part is missing in the root.

## 1. Ours

| part   | set    | found_l2_taxi_on   | found_l2_taxi_off   | cols   | wrong   | roles   | chains_finished   | tables   | table_f1   | grouping_f1   | gt_placed   | pk_b   | step4_status   |
|:-------|:-------|:-------------------|:--------------------|:-------|:--------|:--------|:------------------|:---------|:-----------|:--------------|:------------|:-------|:---------------|
| ours   | dev50  | 12/40              | 13/40               | 11     | 4       | 0       | 3/3               | 13       | 0.333      | 0.374         | 0.261       | 0.667  | ok             |
| ours   | dev50b | 14/41              | 11/41               | 15     | 6       | 2       | 3/3               | 8        | 0.615      | 0.834         | 0.241       | 0.500  | ok             |
| ours   | dev50c | -                  | -                   | -      | -       | -       | 0/3               | -        | -          | -             | -           | -      | not run        |

Roles = found of the 10 attributes of c3_score_v51.ROLE_PAIRS (taxi rule on); per attribute, lost / gained against C:\Users\nguye\repos\attribute-extraction-wf-v5.7\step1a\results\wf_v51\c3: `role_table.csv`. Lost / gained in the table below.

| part   | set    | roles_lost_vs_ref                                                                                      | roles_gained_vs_ref   |
|:-------|:-------|:-------------------------------------------------------------------------------------------------------|:----------------------|
| ours   | dev50  | Train leave at; Train arrive by; Train departure; Train destination; Hotel address; Restaurant address |                       |
| ours   | dev50b | Train leave at; Train arrive by; Train departure; Train destination; Taxi departure; Taxi destination  | Taxi arrive by        |

## 2. TEAR vs ours

Found L2 (k/gold), TEAR* = the final TEAR level 3 + recommendation output scored like ours (d4_tear_v52).

| set    | ours_on   | tear_on   | ours_off   | tear_off   | tear_columns   |
|:-------|:----------|:----------|:-----------|:-----------|:---------------|
| dev50  | 12/40     | 28/40     | 13/40      | 28/40      | 35             |
| dev50b | 14/41     | 28/41     | 11/41      | 28/41      | 35             |
| dev50c | -         | not run   | -          | not run    | not run        |

Overlap (taxi rule on; both / ours only / TEAR only / neither), inside and outside TEAR's 35 attribute names:

| set    | group             | n   | both   | ours only   | TEAR only   | neither   | status   |
|:-------|:------------------|:----|:-------|:------------|:------------|:----------|:---------|
| dev50  | all               | 40  | 8      | 4           | 20          | 8         | ok       |
| dev50  | inside TEAR's 35  | 30  | 8      | 2           | 20          | 0         | ok       |
| dev50  | outside TEAR's 35 | 10  | 0      | 2           | 0           | 8         | ok       |
| dev50b | all               | 41  | 10     | 4           | 18          | 9         | ok       |
| dev50b | inside TEAR's 35  | 30  | 10     | 2           | 18          | 0         | ok       |
| dev50b | outside TEAR's 35 | 11  | 0      | 2           | 0           | 9         | ok       |
| dev50c | all               | -   | -      | -           | -           | -         | not run  |

## 3. Ablations (deltas against ours, same metrics)

Loop 1 only: found L2 = the loop-1 span finds of ours' columns (no loop 2, no human check); cols / wrong are ours'. Loop 1 only is scored without L2 ids (it has no loop-2 columns).

| set    | row              |   found_on |   found_off |   cols |   wrong | roles   |   chains_n |   tables |   table_f1 |   grouping_f1 |   gt_placed |   pk_b | step4_l2_view   | step4_status   |
|:-------|:-----------------|-----------:|------------:|-------:|--------:|:--------|-----------:|---------:|-----------:|--------------:|------------:|-------:|:----------------|:---------------|
| dev50  | ours             |         12 |          13 |     11 |       4 | 0       |          3 |       13 |      0.333 |         0.374 |       0.261 |  0.667 | no L2 ids       | ok             |
| dev50  | noex             |         12 |          13 |     11 |       4 | 0       |          3 |       13 |      0.333 |         0.374 |       0.261 |  0.667 | no L2 ids       | ok             |
| dev50  | noex minus ours  |          0 |           0 |      0 |       0 | 0       |          0 |        0 |      0     |         0     |       0     |  0     | -               | ok             |
| dev50  | loop1            |         10 |          11 |     11 |       4 | -       |          3 |        8 |      0.615 |         0.529 |       0.275 |  0.667 | no L2 ids       | ok             |
| dev50  | loop1 minus ours |         -2 |          -2 |      0 |       0 | -       |          0 |       -5 |      0.282 |         0.155 |       0.015 |  0     | -               | ok             |
| dev50b | ours             |         14 |          11 |     15 |       6 | 2       |          3 |        8 |      0.615 |         0.834 |       0.241 |  0.5   | no L2 ids       | ok             |
| dev50b | noex             |         14 |          11 |     15 |       6 | 2       |          3 |        8 |      0.615 |         0.834 |       0.241 |  0.5   | no L2 ids       | ok             |
| dev50b | noex minus ours  |          0 |           0 |      0 |       0 | 0       |          0 |        0 |      0     |         0     |       0     |  0     | -               | ok             |
| dev50b | loop1            |         11 |           9 |     15 |       6 | -       |          3 |       13 |      0.509 |         0.616 |       0.26  |  0.717 | no L2 ids       | ok             |
| dev50b | loop1 minus ours |         -3 |          -2 |      0 |       0 | -       |          0 |        5 |     -0.107 |        -0.218 |       0.019 |  0.217 | -               | ok             |

`chains_n` = chains finished out of 3.

## 4. Cost

Calls and tokens per part, set and stage (cost.json; rows assembled by code are not calls). unguided = rows answered without guided decoding (cost.json `unguided`).

| part   | set    | stage      |   calls |   prompt_tokens |   output_tokens |   unguided | chains_finished   | status   |
|:-------|:-------|:-----------|--------:|----------------:|----------------:|-----------:|:------------------|:---------|
| ours   | dev50  | step3      |     358 |          344973 |            8256 |          0 | 3/3               | ok       |
| ours   | dev50  | rename     |       1 |            1620 |              14 |          0 | 3/3               | ok       |
| ours   | dev50  | step4      |      72 |           69921 |            1500 |          0 | 3/3               | ok       |
| ours   | dev50  | all stages |     431 |          416514 |            9770 |          0 | 3/3               | ok       |
| ours   | dev50b | step3      |     327 |          315455 |            7122 |          0 | 3/3               | ok       |
| ours   | dev50b | rename     |       0 |               0 |               0 |          0 | 3/3               | ok       |
| ours   | dev50b | step4      |      60 |           85487 |            2975 |          0 | 3/3               | ok       |
| ours   | dev50b | all stages |     387 |          400942 |           10097 |          0 | 3/3               | ok       |
| noex   | dev50  | step3      |     358 |          301928 |            8256 |          0 | 3/3               | ok       |
| noex   | dev50  | rename     |       1 |            1301 |              14 |          0 | 3/3               | ok       |
| noex   | dev50  | step4      |      72 |           62154 |            1500 |          0 | 3/3               | ok       |
| noex   | dev50  | all stages |     431 |          365383 |            9770 |          0 | 3/3               | ok       |
| noex   | dev50b | step3      |     327 |          276235 |            7122 |          0 | 3/3               | ok       |
| noex   | dev50b | rename     |       0 |               0 |               0 |          0 | 3/3               | ok       |
| noex   | dev50b | step4      |      60 |           78835 |            2975 |          0 | 3/3               | ok       |
| noex   | dev50b | all stages |     387 |          355070 |           10097 |          0 | 3/3               | ok       |
| loop1  | dev50  | step3      |       0 |               0 |               0 |          0 | 3/3               | ok       |
| loop1  | dev50  | rename     |       0 |               0 |               0 |          0 | 3/3               | ok       |
| loop1  | dev50  | step4      |      51 |           46571 |            1147 |          0 | 3/3               | ok       |
| loop1  | dev50  | all stages |      51 |           46571 |            1147 |          0 | 3/3               | ok       |
| loop1  | dev50b | step3      |       0 |               0 |               0 |          0 | 3/3               | ok       |
| loop1  | dev50b | rename     |       0 |               0 |               0 |          0 | 3/3               | ok       |
| loop1  | dev50b | step4      |      69 |           58209 |            1460 |          0 | 3/3               | ok       |
| loop1  | dev50b | all stages |      69 |           58209 |            1460 |          0 | 3/3               | ok       |

Step 4 at 300 dialogues:

| set   | stage   | chains_finished   |   tables |   calls |   prompt_tokens |   output_tokens |   unguided | status   |
|:------|:--------|:------------------|---------:|--------:|----------------:|----------------:|-----------:|:---------|
| n300  | step4   | 3/3               |       13 |     108 |          336022 |            4431 |          0 | ok       |
