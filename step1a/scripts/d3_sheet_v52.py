"""wf_v5.2 D3: blind human-check sheets for the v5.1 columns that are new or renamed since v4.9. CPU only, no LLM.

python scripts/d3_sheet_v52.py -> results/wf_v52/d3/{cols_<set>.csv, human_check_<set>.csv, human_check_key_<set>.csv}
- Columns: v5.1 = real R5 Step 3 + context split (c3, Step 3 names: no rename ran); v4.9 = cached columns. Scored entities with the taxi
  rule on (taxi is its own entity). A v5.1 column is new / renamed when its (GT entity, name) is not a v4.9 column of that entity; columns
  with 0 mentions are left out. Loop-2 columns are not listed (frozen replay, checked in v4.9).
- Sheet (blind, shuffled with SEED): id, entity, attribute, example_values (4 most frequent values), context_snippets (2 R4 snippets,
  the value in [ ]), real, same_as (both empty: filled by hand; same_as = the attribute name of a column of the same entity it repeats).
- Key (not for the checker): id -> cid, n mentions, gold top label + share + kind (gold / dup / other) of c3 scoring, v4.9 column with the
  biggest mention overlap.
"""
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import d1_wrong_v52 as D1  # noqa: E402
import g3_nojoin_v50 as G3  # noqa: E402
import mainclaim_v46 as M46  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402
from s1a import rolenames_v51 as RN  # noqa: E402

OUT = ROOT / "results" / "wf_v52" / "d3"
SEED, N_VALUES, N_SNIPS = 0, 4, 2


def handover(final, dev):
    with R0.rule(True):
        return M46.handover(final, G3.load(dev)[2])


def new_columns(dev):
    """[rows] of the v5.1 columns whose (GT entity, name) is not in v4.9, with the c3 kind / label and the best v4.9 overlap."""
    finals = C3.variants(dev)
    old, new = handover(finals[D1.OLD], dev), handover(finals[D1.NEW], dev)
    _, _, scored = R0.found_l2(finals[D1.NEW], dev, True, D1.WORK, detail=True)
    kind = {(r["entity"], r["cid"]): r for r in scored}
    rows = []
    for ent, doc in new.items():
        names = {c["name"] for c in old.get(ent, {"columns": []})["columns"]}
        for c in doc["columns"]:
            ids = set(c["mention_ids"])
            if c["name"] in names or not ids:
                continue
            best = max(((D1.jaccard(ids, set(o["mention_ids"])), o["name"]) for o in old.get(ent, {"columns": []})["columns"]), default=(0.0, ""))
            k = kind.get((ent, c["id"]), {})
            rows.append({"set": dev, "entity": ent, "cid": c["id"], "attribute": c["name"], "n": len(ids), "mention_ids": sorted(ids),
                         "kind": k.get("kind", ""), "top_label": k.get("label", ""), "share": k.get("share", ""),
                         "v49_best": best[1], "v49_jaccard": round(best[0], 2)})
    return rows


def add_text(rows, dev):
    mt = G3.load(dev)[0]
    src = RN.text_source(dev)
    snips = RN.column_snippets(dev, {i: r["mention_ids"] for i, r in enumerate(rows)}, source=src)
    for i, r in enumerate(rows):
        vals = Counter(mt.loc[r["mention_ids"], "text"].str.lower())
        r["example_values"] = " | ".join(v for v, _ in vals.most_common(N_VALUES))
        r["context_snippets"] = " || ".join(s.strip().lstrip("- ") for s in snips[i][:N_SNIPS])
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for dev in C3.SETS:
        rows = new_columns(dev)
        pd.DataFrame(rows).drop(columns="mention_ids").to_csv(OUT / f"cols_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        rows = add_text(rows, dev)
        random.Random(SEED).shuffle(rows)
        for i, r in enumerate(rows, 1):
            r["id"] = i
        df = pd.DataFrame(rows)
        sheet = df[["id", "entity", "attribute", "example_values", "context_snippets"]].assign(real="", same_as="")
        sheet.to_csv(OUT / f"human_check_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        df[["id", "entity", "cid", "attribute", "n", "kind", "top_label", "share", "v49_best", "v49_jaccard"]].to_csv(
            OUT / f"human_check_key_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        print(dev, len(rows), "rows;", df["kind"].value_counts().to_dict())


if __name__ == "__main__":
    main()
