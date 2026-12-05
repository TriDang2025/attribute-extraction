# Score of results\wf_v55_cacheoff

Found L2 = r0_taxi_v51.found_l2 (human check), taxi rule off / on; cols and wrong cols with the taxi rule on (wrong = dup + other columns). Roles: 10 attributes of c3_score_v51.ROLE_PAIRS, taxi rule on, lost / gained vs C:\Users\nguye\repos\attribute-extraction-wf-v5.6\step1a\results\wf_v51\c3.

## dev50

| run | found off | found on | cols | wrong | roles | lost vs ref | gained vs ref |
|---|---|---|---|---|---|---|---|
| a | 29/40 | 29/40 | 65 | 39 | 3/10 | Train leave at; Train arrive by; Hotel address | - |
| b | 33/40 | 33/40 | 64 | 36 | 5/10 | Train arrive by | - |
| c | 33/40 | 33/40 | 67 | 38 | 5/10 | Train arrive by | - |

## dev50b

| run | found off | found on | cols | wrong | roles | lost vs ref | gained vs ref |
|---|---|---|---|---|---|---|---|
| a | 26/41 | 30/41 | 59 | 27 | 3/10 | Train leave at; Train arrive by; Train departure; Taxi leave at | - |
| b | 27/41 | 32/41 | 62 | 29 | 4/10 | Train leave at; Train arrive by; Train departure; Train destination | Hotel address |
| c | 28/41 | 33/41 | 67 | 35 | 4/10 | Train leave at; Train arrive by; Train departure; Train destination | Hotel address |

## Cost (all stages, both sets)

| run | unguided (source) | calls | prompt tokens | output tokens | model seconds |
|---|---|---|---|---|---|
| a | 1 (response cache) | 904 | 761427 | 37945 | 2140.1 |
| b | 1 (response cache) | 841 | 752821 | 37514 | 2128.9 |
| c | 0 (response cache) | 908 | 780388 | 39511 | 2228.5 |
