# Score of results\wf_v55

Found L2 = r0_taxi_v51.found_l2 (human check), taxi rule off / on; cols and wrong cols with the taxi rule on (wrong = dup + other columns). Roles: 10 attributes of c3_score_v51.ROLE_PAIRS, taxi rule on, lost / gained vs C:\Users\nguye\repos\attribute-extraction-wf-v5.6\step1a\results\wf_v51\c3.

## dev50

| run | found off | found on | cols | wrong | roles | lost vs ref | gained vs ref |
|---|---|---|---|---|---|---|---|
| a | 30/40 | 30/40 | 66 | 39 | 3/10 | Train leave at; Train arrive by; Hotel address | - |
| b | 33/40 | 33/40 | 66 | 37 | 5/10 | Train arrive by | - |
| c | 34/40 | 34/40 | 70 | 40 | 5/10 | Train arrive by | - |

## dev50b

| run | found off | found on | cols | wrong | roles | lost vs ref | gained vs ref |
|---|---|---|---|---|---|---|---|
| a | 28/41 | 31/41 | 61 | 30 | 3/10 | Train leave at; Train arrive by; Train departure; Taxi departure | - |
| b | 25/41 | 30/41 | 58 | 29 | 4/10 | Train leave at; Train arrive by; Train departure; Train destination | Hotel address |
| c | 26/41 | 31/41 | 69 | 39 | 4/10 | Train leave at; Train arrive by; Train departure; Train destination | Hotel address |

## Cost (all stages, both sets)

| run | unguided (source) | calls | prompt tokens | output tokens | model seconds |
|---|---|---|---|---|---|
| a | 1 (response cache) | 899 | 759538 | 38108 | 1891.2 |
| b | 3 (response cache) | 823 | 744153 | 38189 | 1900.7 |
| c | 4 (response cache) | 893 | 772944 | 40888 | 2018.0 |
