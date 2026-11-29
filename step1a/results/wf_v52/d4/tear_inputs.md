# wf_v5.2 D4.1: what TEAR is given (Conversation)

Sources: `tear/colab/DEV50_RUN.md`, `tear/eval/reproduce.py` (`HELD_OUT`, `_pipeline`), `tear/data/conversation/{README.md, levels.json}`, `s1a/split.py`.

## Starting schema
- TEAR's schema list has 35 attributes (paper Table 6): Attraction 3, Hotel 12, Restaurant 9, Taxi 4, Train 7.
- **Level full (the only setting set up for dev50 / dev50b, `te_tear_Lfull_s0`): TEAR gets all 35 attribute names.** It only fills
  them in; it does not discover anything.
- Levels 1 / 2 / 3 give 28 / 23 / 18 attributes and hide 7 / 12 / 17. TEAR's attribute recommendation (discover -> coherence ->
  integrate) must then find the hidden ones. Level 3 hides Attraction *, Hotel area / type / parking / price range / internet / stars,
  Taxi *, Train leave at / arrive by / requested people / confirmed reference.
- Our pipeline gets no schema at all.
- 10 | 11 of our gold L2 attributes (dev50 | dev50b) are outside TEAR's 35: Train duration / price / trainid, Hotel and Restaurant
  address / phone / postcode, Taxi phone (+ Taxi type in dev50b). TEAR at level full cannot find them by span.

## Labeled example pool
- 8 demonstrations per text (`shots`), taken from `tear/data/conversation/pool.jsonl`: 300 texts with gold tables (200 MultiWOZ train,
  100 val). They are ranked by header preview, value preview and SFR embedding cosine.
- Our sets come from the same pool: dev50 = pool[0:50], dev50b = pool[50:100], dev50c = 50 of pool[100:300] (seed 0).
- Held out today: dataset `conversation_dev50` removes only the 50 dev50 ids (250 left), and `conversation_dev50b` only the dev50b ids.

## Leakage check
Before the fix below:

| run | text itself in the pool? | other eval sets in the pool? |
|---|---|---|
| dev50 | no (held out) | **yes: dev50b (50) and dev50c (50) can be demonstrations, with their gold tables** |
| dev50b | no (held out) | **yes: dev50 (50) and dev50c (50)** |
| dev50c (later) | not set up (no `conversation_dev50c` dataset) | would need all three sets removed |

- A text never sees its own gold table. But the gold tables of our other two sets can be shown as examples. For dev50c (the final
  check), this means TEAR would have seen dev50c gold during the dev50 / dev50b runs only if we read those outputs as tuning data. We
  don't tune on TEAR, so dev50c stays clean for us. TEAR's dev50c run itself still needs its own hold-out.
- **Fix (done 2026-11-29, `tear/eval/reproduce.py` `eval_pool_ids` + `_pool`, test `tests/test_dev50.py`):** remove all 150 ids of dev50 + dev50b + dev50c from the demonstration pool for every run (150 texts
  left; still 18× the 8 shots). Applied to the demonstrations (`_pipeline`) and the definitions of known attributes (`cmd_integrate`).
  The real ids match step1a split dev50 + dev50b + dev50c (ids only); the plain `conversation` run is unchanged.
- Not fixable cheaply: the BART preview model (`surrogate_conversation_cont2`) was trained on the whole pool, so it saw all three sets.
  Keep this as a caveat (as in v3.6).
- dev50c gold was not read. Its dialogues were loaded twice, only to compare ids (count 50, and equality with the hold-out ids); no
  text or id was printed.
