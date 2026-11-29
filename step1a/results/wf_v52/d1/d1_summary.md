# wf_v5.2 D1: the new wrong columns of v5.1

Taxi rule on. Base: v4.9 cached columns vs v5.1 (real R5 Step 3 + context split, no rename). Gold used only to describe.

## TL;DR
- Net growth in wrong columns: dev50 +2 (36 -> 38), dev50b +13 (36 -> 49).
- Where the growth is (`net_by_label.csv`): dev50b +5 "other" with no clear label (hotel +3, restaurant +4, train -2), plus +8 duplicates
  (train destination +2; hotel and restaurant area / price range / name pieces).
- Tags of the 40 wrong columns in the label groups that grew (`tags.csv`): noise 18, fragment 12, repeat 9, role split 1.
  dev50 (9): noise 5, repeat 3, fragment 1. dev50b (31): noise 13, fragment 11, repeat 6, role split 1.
- **How many of the +13 are caused by R3:** all of them, and more (replay estimate, D2). With the R3 answers ignored, dev50b has
  37 wrong columns (v4.9: 36), so R3 adds 12 of the 13. In dev50, R3 adds 10 (28 -> 38), and the run without R3 is 8 below v4.9.
- 18 of the 40 tagged columns hold a cluster that got an R3 "different" answer.

## Tags (meaning)
- fragment: a piece of one attribute, e.g. hotel area split into "north", "east", "north side of town".
- repeat: a second column of the same attribute with the same kind of values, e.g. 2-3 price range columns.
- role split: a correct role that the scorer counts as wrong (1: a restaurant name used as a taxi destination).
- noise: question words, entity words, place words, mixed values.

## Counts by tag and R3 link (tagged columns)

| set | tag | R3 "different" touched | not touched |
|---|---|---|---|
| dev50 | fragment | 1 | 0 |
| dev50 | noise | 1 | 4 |
| dev50 | repeat | 1 | 2 |
| dev50b | fragment | 5 | 6 |
| dev50b | noise | 7 | 6 |
| dev50b | repeat | 3 | 3 |
| dev50b | role split | 0 | 1 |

## Notes
- Matching columns one by one (Jaccard >= 0.5, same label) calls 25 | 33 columns "new": the rerun moves almost every column, so the
  per-label count (`net_by_label.csv`) is the fair view of the net +2 | +13.
- Pattern: R3 "different" answers split location / area and time clusters into pieces with new names (location_option, location_centre,
  direction). Those pieces become fragments and repeats of hotel / restaurant area.
- Files: `new_wrong.csv`, `new_wrong_r3.csv` (all wrong v5.1 columns, both taxi rules), `net_by_label.csv`, `tags.csv`.
