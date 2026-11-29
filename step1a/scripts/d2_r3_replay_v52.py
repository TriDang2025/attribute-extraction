"""wf_v5.2 D2: R3 counterfactual on the real R5 Step 3 (replay estimate). CPU only, no LLM.

python scripts/d2_r3_replay_v52.py -> results/wf_v52/d2/{asrun.json, allsame.json, joins_<set>.csv, d2.md}
Two variants, both = Step 3 final columns -> context split big40 (gpu_v51.ctx_split, laptop vectors r5/<set>/vectors.npz) -> score as C3
(c3_score_v51.score: found L2 with human check, columns, wrong columns; taxi rule off / on):
- as run: the real R5 Step 3 final columns (must equal c3 "v5.1 Step 3 + split").
- all same: every R3 answer "different" is treated as "same". Before R3 the two clusters had one name, and assemble joins equal names, so the
  replay joins the final column holding most of cluster A's mentions with the one holding most of cluster B's (same entity; skipped when
  they are already one column). Reconcile / dupcheck are not re-asked: their answers on the R3 names stay as they ran. So this measures
  the R3 answers only, not R4 and not run-to-run noise (that needs the GPU run of decision 1).
"""
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import gpu_v51 as G51  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402

OUT = ROOT / "results" / "wf_v52" / "d2"
WORK = OUT / "work"


def holder(cols, cluster, mt_cluster):
    """Index of the column with the most mentions of `cluster` (None when no column holds one)."""
    n = Counter()
    for i, c in enumerate(cols):
        n[i] = sum(mt_cluster.get(int(m)) == cluster for m in c["mention_ids"])
    i, k = n.most_common(1)[0] if n else (None, 0)
    return i if k else None


def join_all_same(final, clash, mt_cluster):
    """(final columns with the R3 "different" pairs re-joined, [join rows])."""
    out, rows = {k: [dict(c) for c in v] for k, v in final.items()}, []
    for r in clash[clash["answer"] == "different"].itertuples():
        cols = out[r.ent]
        ia, ib = holder(cols, r.cluster_a, mt_cluster), holder(cols, r.cluster_b, mt_cluster)
        row = {"entity": r.ent, "name_before": r.name_before, "a": r.cluster_a, "b": r.cluster_b,
               "col_a": cols[ia]["name"] if ia is not None else "", "col_b": cols[ib]["name"] if ib is not None else ""}
        if ia is None or ib is None or ia == ib:
            rows.append({**row, "joined": False})
            continue
        a, b = cols[ia], cols[ib]
        ids = sorted({int(i) for i in a["mention_ids"]} | {int(i) for i in b["mention_ids"]})
        cols[ia] = {**a, "groups": a["groups"] + b["groups"], "members": a["members"] + b["members"], "mention_ids": ids, "n_mentions": len(ids)}
        del cols[ib]
        rows.append({**row, "joined": True})
    return out, rows


def split_and_score(dev, run, final, enc, tag):
    """Context split of `final` in WORK/<tag> (columns.json of the real run), then C3.score taxi off / on."""
    step3 = WORK / tag / dev / "step3"
    (step3 / "scores").mkdir(parents=True, exist_ok=True)
    B.write_json(step3 / "scores" / "final_columns.json", {run: final})
    shutil.copy(G51.R5 / dev / "step3" / "columns.json", step3 / "columns.json")
    p = G51.ctx_split(dev, run, enc, root=WORK / tag, out=WORK / tag)
    split = B.read_json(p)[run]
    res = {}
    for taxi in (False, True):
        s = C3.score(split, dev, taxi, WORK / tag / "score")
        res["on" if taxi else "off"] = {"found_L2": len(s["found"]), "cols": s["cols"], "wrong": s["wrong"], "dup": s["dup"], "other": s["other"],
                                        "found": sorted(s["found"])}
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    enc = G50.CachedEnc(G51.R5, "vectors.npz")
    ref = pd.read_csv(C3.OUT / "summary.csv", keep_default_na=False)
    asrun, allsame, md = {}, {}, []
    for dev, run in G51.SETS.items():
        final = B.read_json(G51.R5 / dev / "step3" / "scores" / "final_columns.json")[run]
        mt = C3.G3.load(dev)[0]
        clash = pd.read_csv(C3.OUT / f"clash_{dev}.csv", dtype=str, keep_default_na=False)
        clash["ent"] = [j["ent"] for j in B.read_json(G51.R5 / dev / "step3" / "manifest_clash.json")["jobs"]]
        asrun[dev] = split_and_score(dev, run, final, enc, "asrun")
        for taxi, r in asrun[dev].items():
            c = ref[(ref["set"] == dev) & (ref["variant"] == "v5.1 Step 3 + split") & (ref["taxi_rule"] == taxi)].iloc[0]
            if (r["found_L2"], r["cols"], r["wrong"]) != (int(c["found_L2"]), int(c["cols"]), int(c["wrong_cols"])):
                raise SystemExit(f"as-run replay differs from c3 on {dev} taxi {taxi}: {r['found_L2'], r['cols'], r['wrong']}")
        joined, rows = join_all_same(final, clash, mt["cluster_id"].to_dict())
        pd.DataFrame(rows).to_csv(OUT / f"joins_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        allsame[dev] = split_and_score(dev, run, joined, enc, "allsame")
        allsame[dev]["joins"] = sum(r["joined"] for r in rows)
    B.write_json(OUT / "asrun.json", asrun)
    B.write_json(OUT / "allsame.json", allsame)
    md = ["# wf_v5.2 D2: R3 counterfactual (replay estimate)", "", "All same = every R3 \"different\" answer treated as \"same\" "
          "(the two clusters' columns re-joined, then the context split and the C3 scorer as usual).", "",
          "| set | taxi rule | variant | found L2 | cols | wrong (dup + other) |", "|---|---|---|---|---|---|"]
    for dev in G51.SETS:
        for taxi in ("off", "on"):
            for name, d in (("as run (R3 on)", asrun), ("all same (R3 answers ignored)", allsame)):
                r = d[dev][taxi]
                md.append(f"| {dev} | {taxi} | {name} | {r['found_L2']} | {r['cols']} | {r['wrong']} ({r['dup']} + {r['other']}) |")
    md += [""] + [f"- {dev}: {allsame[dev]['joins']} re-joins; found by R3 only (taxi on): "
                  f"{', '.join(sorted(set(asrun[dev]['on']['found']) - set(allsame[dev]['on']['found']))) or 'none'}; "
                  f"found only without R3: {', '.join(sorted(set(allsame[dev]['on']['found']) - set(asrun[dev]['on']['found']))) or 'none'}"
                  for dev in G51.SETS]
    md += ["", "All numbers are replay estimates (reconcile / dupcheck not re-asked)."]
    (OUT / "d2.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
