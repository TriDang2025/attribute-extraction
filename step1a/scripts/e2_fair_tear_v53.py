"""wf_v5.3 E2: fair TEAR comparison table (no TEAR run). Splits the gold L2 attributes into groups by what TEAR is given and counts found
L2 per group for ours (v5.1 Step 3 + context split, taxi rule on) and TEAR's best case (its gold tables in its output format, wf_v5.2 D4).

python scripts/e2_fair_tear_v53.py -> results/wf_v53/e2/{groups.csv, fair_table.csv, overlap.csv, e2.md}
Groups: in TEAR's 35 names (level full); of those, the 17 that level 3 hides (TEAR must recommend them; its level-3 result needs the TEAR
run); outside the 35. Input: results/wf_v52/d4/overlap_template.csv (per gold attribute: tear_found, ours_found; taxi rule on) and
tear/data/conversation/levels.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import pandas as pd  # noqa: E402

OUT = ROOT / "results" / "wf_v53" / "e2"
OVERLAP = ROOT / "results" / "wf_v52" / "d4" / "overlap_template.csv"
LEVELS = ROOT.parent / "tear" / "data" / "conversation" / "levels.json"
GROUPS = ("all gold L2", "in TEAR's 35 names", "hidden at level 3 (of the 35)", "outside TEAR's 35")


def group_rows(ov, full, hidden3):
    """Per attribute: the groups it belongs to."""
    rows = []
    for r in ov.to_dict("records"):
        a = r["attribute"]
        member = {"all gold L2": True, "in TEAR's 35 names": a in full, "hidden at level 3 (of the 35)": a in hidden3,
                  "outside TEAR's 35": a not in full}
        rows += [{**r, "group": g} for g, m in member.items() if m]
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lv = json.loads(LEVELS.read_text(encoding="utf-8"))
    full, hidden3 = set(lv["full_schema"]), set(lv["levels"]["3"]["hidden"])
    ov = pd.read_csv(OVERLAP)
    ov = ov[ov["taxi_rule"] == "on"]
    g = group_rows(ov, full, hidden3)
    g[["set", "group", "entity", "attribute", "ours_found", "tear_found"]].to_csv(OUT / "groups.csv", index=False, encoding="utf-8",
                                                                                  lineterminator="\n")
    fair, over = [], []
    for (s, grp), d in g.groupby(["set", "group"], sort=False):
        n = len(d)
        o, t = int(d["ours_found"].sum()), int(d["tear_found"].sum())
        tear_cell = "needs the TEAR run" if grp.startswith("hidden") else f"{t}/{n} ({t / n:.3f})"
        fair.append({"set": s, "group": grp, "n": n, "ours": f"{o}/{n} ({o / n:.3f})" if n else "0/0", "tear_best_case": tear_cell,
                     "tear_full_schema_best_case": f"{t}/{n} ({t / n:.3f})" if n else "0/0"})
        cnt = d["group"].groupby(d.assign(k=d.apply(lambda r: "both" if r.ours_found and r.tear_found else "ours only" if r.ours_found
                                                     else "TEAR only" if r.tear_found else "neither", axis=1))["k"]).size()
        over.append({"set": s, "group": grp, **{k: int(cnt.get(k, 0)) for k in ("both", "ours only", "TEAR only", "neither")}})
    fair, over = pd.DataFrame(fair), pd.DataFrame(over)
    fair.to_csv(OUT / "fair_table.csv", index=False, encoding="utf-8", lineterminator="\n")
    over.to_csv(OUT / "overlap.csv", index=False, encoding="utf-8", lineterminator="\n")
    md = ["# wf_v5.3 E2: fair TEAR comparison (no TEAR run)", "",
          "Ours = v5.1 (Step 3 + context split, found L2 with human check), TEAR = its best case: its own gold tables scored with our rules "
          "(wf_v5.2 D4), i.e. TEAR at level full given all 35 names and filling them perfectly. Taxi rule on.", "",
          "| group | dev50: ours | dev50: TEAR | dev50b: ours | dev50b: TEAR |", "|---|---|---|---|---|"]
    for grp in GROUPS:
        a, b = (fair[(fair["set"] == s) & (fair["group"] == grp)] for s in ("dev50", "dev50b"))
        cell = lambda x, c: x.iloc[0][c] if len(x) else "0/0"  # noqa: E731
        md.append(f"| {grp} | {cell(a, 'ours')} | {cell(a, 'tear_best_case')} | {cell(b, 'ours')} | {cell(b, 'tear_best_case')} |")
    md += ["", "Hidden at level 3: TEAR's level-3 run must recommend these itself; its full-schema best case there is "
           + ", ".join(f"{r['set']} {r['tear_full_schema_best_case']}" for r in fair[fair["group"].str.startswith("hidden")].to_dict("records"))
           + " (upper bound only).", "", "## Overlap per group", "", over.to_markdown(index=False), ""]
    (OUT / "e2.md").write_text("\n".join(md), encoding="utf-8", newline="\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
