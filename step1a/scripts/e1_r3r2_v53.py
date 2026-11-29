"""wf_v5.3 E1: R3 only where roles are likely. Keep an R3 "different" answer only when the two clusters also often sit in one turn with
different values (the R2 same-turn signal, s1a/turnblock_v51.pair_stats); otherwise treat it as "same" (re-join, as D2). Replay estimate,
CPU only, no LLM.

python scripts/e1_r3r2_v53.py -> results/wf_v53/e1/{pairs_<set>.csv, sweep.csv, threshold.json, r3r2.json, e1.md}
- Pair stats per R3 clash question of the R5 Step 3 run (clusters = mention-table cluster ids; c3/clash_<set>.csv).
- Cut (share > s and count >= c, grid as wf_v5.1 R2) chosen on dev50 ONLY, taxi rule on: the most found L2, then the fewest wrong columns,
  then the higher share and count (stricter keeps fewer answers). dev50b uses the same cut unchanged.
- Variants: R3 as run, all same (D2), R3 + R2. Same replay as scripts/d2_r3_replay_v52.py (re-join -> context split -> c3 scorer).
Gold labels only describe the pairs (top label of each cluster) and score.
"""
import itertools
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import d2_r3_replay_v52 as D2  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import gpu_v51 as G51  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import turnblock_v51 as TB  # noqa: E402

OUT = ROOT / "results" / "wf_v53" / "e1"
SHARES = (0.0, 0.1, 0.2, 0.3, 0.5)   # wf_v5.1 R2 grid
COUNTS = (1, 2)


def clash_table(dev):
    """c3 clash rows with the entity key and the same-turn stats of the two clusters."""
    clash = pd.read_csv(C3.OUT / f"clash_{dev}.csv", dtype=str, keep_default_na=False)
    clash["ent"] = [j["ent"] for j in B.read_json(G51.R5 / dev / "step3" / "manifest_clash.json")["jobs"]]
    mt, labels = C3.G3.load(dev)[:2]
    index = TB.TurnIndex(mt)
    ids = {c: [int(i) for i in g.index] for c, g in mt.groupby("cluster_id")}
    stats = [TB.pair_stats(index, ids.get(a, []), ids.get(b, [])) for a, b in zip(clash["cluster_a"], clash["cluster_b"])]
    return pd.concat([clash, pd.DataFrame(stats)], axis=1)


def keep(df, share, count):
    """Mask of the rows whose "different" answer is kept apart."""
    return (df["answer"] == "different") & (df["share"] > share) & (df["count"] >= count)


def variant(dev, run, final, clash, kept, enc, tag):
    """Score (taxi off / on) after re-joining every "different" pair that is not kept."""
    joined, _ = D2.join_all_same(final, clash[~kept], C3.G3.load(dev)[0]["cluster_id"].to_dict())
    return D2.split_and_score(dev, run, joined, enc, tag)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D2.WORK = OUT / "work"
    enc = G50.CachedEnc(G51.R5, "vectors.npz")
    data = {}
    for dev, run in G51.SETS.items():
        final = B.read_json(G51.R5 / dev / "step3" / "scores" / "final_columns.json")[run]
        clash = clash_table(dev)
        clash.to_csv(OUT / f"pairs_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        data[dev] = (run, final, clash)
    rows = []
    for (sh, cnt), dev in itertools.product(itertools.product(SHARES, COUNTS), G51.SETS):
        run, final, clash = data[dev]
        k = keep(clash, sh, cnt)
        r = variant(dev, run, final, clash, k, enc, f"sweep_{sh}_{cnt}")["on"]
        rows.append({"set": dev, "share_gt": sh, "min_count": cnt, "kept_different": int(k.sum()),
                     "different": int((clash["answer"] == "different").sum()), "found_L2": r["found_L2"], "wrong": r["wrong"], "cols": r["cols"],
                     "found": "; ".join(r["found"])})
    sw = pd.DataFrame(rows)
    sw.to_csv(OUT / "sweep.csv", index=False, encoding="utf-8", lineterminator="\n")
    d = sw[sw["set"] == "dev50"].sort_values(["found_L2", "wrong", "share_gt", "min_count"], ascending=[False, True, False, False])
    best = d.iloc[0]
    cut = {"share_gt": float(best["share_gt"]), "min_count": int(best["min_count"]), "chosen_on": "dev50",
           "rule": "most found L2, then fewest wrong columns, then higher share / count (taxi rule on)"}
    B.write_json(OUT / "threshold.json", cut)
    asrun = B.read_json(D2.OUT / "asrun.json")
    allsame = B.read_json(D2.OUT / "allsame.json")
    res, table = {}, []
    for dev in G51.SETS:
        r = sw[(sw["set"] == dev) & (sw["share_gt"] == cut["share_gt"]) & (sw["min_count"] == cut["min_count"])].iloc[0]
        res[dev] = r.to_dict()
        for name, f, w in (("R3 as run", asrun[dev]["on"]["found_L2"], asrun[dev]["on"]["wrong"]),
                           ("all same", allsame[dev]["on"]["found_L2"], allsame[dev]["on"]["wrong"]),
                           ("R3 + R2", int(r["found_L2"]), int(r["wrong"]))):
            table.append({"set": dev, "variant": name, "found_L2": f, "wrong": w})
    B.write_json(OUT / "r3r2.json", res)
    gold_n = {"dev50": 40, "dev50b": 41}
    t = pd.DataFrame(table)
    md = ["# wf_v5.3 E1: R3 only where roles are likely (replay estimate)", "",
          f"Cut chosen on dev50 only: keep an R3 \"different\" answer when same-turn share > {cut['share_gt']} and turns >= {cut['min_count']} "
          f"({cut['rule']}). dev50b uses it unchanged. Taxi rule on.", "",
          "| variant | dev50 found L2 | dev50 wrong | dev50b found L2 | dev50b wrong |", "|---|---|---|---|---|"]
    for name in ("R3 as run", "all same", "R3 + R2"):
        a, b = (t[(t["set"] == s) & (t["variant"] == name)].iloc[0] for s in ("dev50", "dev50b"))
        md.append(f"| {name} | {a.found_L2}/40 ({a.found_L2 / 40:.3f}) | {a.wrong} | {b.found_L2}/41 ({b.found_L2 / 41:.3f}) | {b.wrong} |")
    md += ["", f"Kept \"different\" answers: dev50 {res['dev50']['kept_different']}/{res['dev50']['different']}, "
               f"dev50b {res['dev50b']['kept_different']}/{res['dev50b']['different']}.", "",
           "## Sweep (taxi rule on)", "", sw.drop(columns="found").to_markdown(index=False), "",
           "Replay estimate: reconcile / dupcheck not re-asked; R4 and run noise not separated."]
    (OUT / "e1.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md[:12]))


if __name__ == "__main__":
    main()
