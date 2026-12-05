"""wf_v5.5 official scorer for the server (P40) outputs. CPU only, no model call.

python scripts/score_v55.py --root <results folder>  -> <root>/score/{summary.csv, score.md}
Layouts (auto-detected): `<root>/s4/<run>/<set>/ctxsplit/final_columns.json` (server runs, one run per folder) or, when <root>/s4 does not
exist, `<root>/<set>/ctxsplit/final_columns.json` (a single run, e.g. results/wf_v51/c3; run name = folder name).
Per run and set (dev50, dev50b): found L2 with the taxi rule off / on (r0_taxi_v51.found_l2, as c3_score_v51.score), columns, wrong columns
(= dup + other columns of the G3 column rows, as c3_score_v51), the role table (c3_score_v51.ROLE_PAIRS, taxi rule on) found / lost / gained
against the reference run (default results/wf_v51/c3), unguided count and cost (cost.json + calls.csv; unguided from cost.json "unguided"
when present, else counted from the response cache, gpu_v50.unguided_rows, a missing folder counts 0).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402

REF = ROOT / "results" / "wf_v51" / "c3"
SETS = tuple(C3.SETS)
ROLE_ATTRS = [a for pair in C3.ROLE_PAIRS for a in pair]


def find_runs(root):
    """{run name: run folder} under `root` (layouts in the module doc)."""
    root = Path(root)
    if (root / "s4").is_dir():
        return {d.name: d for d in sorted((root / "s4").iterdir()) if (d / SETS[0] / "ctxsplit" / "final_columns.json").exists()}
    if (root / SETS[0] / "ctxsplit" / "final_columns.json").exists():
        return {root.name: root}
    raise FileNotFoundError(f"no run folder under {root} (expected s4/<run>/<set>/ctxsplit/ or <set>/ctxsplit/)")


def scores(run_dir, work):
    """{(set, taxi): c3_score_v51.score dict} of one run folder."""
    return {(dev, taxi): C3.score(C3.read_final(run_dir / dev / "ctxsplit" / "final_columns.json", dev), dev, taxi, work)
            for dev in SETS for taxi in (False, True)}


def _unguided_total(u):
    """Sum of cost.json "unguided": a number, or nested {stage: {set: {rows, unguided, share}}} (wf_v5.6 gpu_v51.unguided_report)."""
    if isinstance(u, dict):
        if "unguided" in u and not isinstance(u["unguided"], dict):
            return u["unguided"]
        return sum(_unguided_total(v) for v in u.values())
    return u or 0


def cost(run_dir):
    """{calls, prompt_tokens, output_tokens, seconds, unguided, unguided_src} of a run (all stages and sets of cost.json)."""
    out = dict(calls=None, prompt_tokens=None, output_tokens=None, seconds=None, unguided=None, unguided_src="n/a")
    p = run_dir / "cost.json"
    if p.exists():
        c = json.loads(p.read_text(encoding="utf-8"))
        rows = [r for k, st in c.items() if isinstance(st, dict) and k != "unguided" for r in st.values() if isinstance(r, dict)]
        for k, f in (("calls", "calls"), ("prompt_tokens", "prompt_tokens"), ("output_tokens", "output_tokens"), ("seconds", "model_seconds")):
            out[k] = round(sum(r.get(f, 0) for r in rows), 1)
        if "unguided" in c:
            u = c["unguided"]
            out["unguided"], out["unguided_src"] = _unguided_total(u), "cost.json"
    if out["unguided"] is None:
        folders = sorted({f.parent.parent for f in run_dir.glob("**/responses/*.jsonl")})
        out["unguided"] = sum(len(G50.unguided_rows(d)) for d in folders)
        out["unguided_src"] = "response cache" if folders else "n/a"
    return out


def fmt(k, n):
    return f"{k}/{n}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--ref", type=Path, default=REF, help="reference run for the role gained / lost (default results/wf_v51/c3)")
    a = ap.parse_args()
    out = a.root / "score"
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    ref = scores(a.ref, work)
    gold_n = {(d, t): sum(len(v) for v in R0.gold_lists(d, t).values()) for d in SETS for t in (False, True)}
    rows, roles = [], []
    for run, d in find_runs(a.root).items():
        s, c = scores(d, work), cost(d)
        row = {"run": run}
        for dev in SETS:
            row[f"{dev}_found_taxi_off"] = f"{len(s[dev, False]['found'])}/{gold_n[dev, False]}"
            row[f"{dev}_found_taxi_on"] = f"{len(s[dev, True]['found'])}/{gold_n[dev, True]}"
            row[f"{dev}_cols"] = s[dev, True]["cols"]
            row[f"{dev}_wrong"] = s[dev, True]["wrong"]
            f, rf = s[dev, True]["found"], ref[dev, True]["found"]
            have = [x for x in ROLE_ATTRS if x in f]
            row[f"{dev}_roles_found"] = f"{len(have)}/{len(ROLE_ATTRS)}"
            row[f"{dev}_roles_lost_vs_ref"] = "; ".join(x for x in ROLE_ATTRS if x in rf and x not in f)
            row[f"{dev}_roles_gained_vs_ref"] = "; ".join(x for x in ROLE_ATTRS if x in f and x not in rf)
            for x in ROLE_ATTRS:
                roles.append({"run": run, "set": dev, "attribute": x, "found": x in f, "found_ref": x in rf})
        row.update({"unguided": c["unguided"], "unguided_src": c["unguided_src"], "calls": c["calls"], "prompt_tokens": c["prompt_tokens"],
                    "output_tokens": c["output_tokens"], "model_seconds": c["seconds"]})
        rows.append(row)
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False, encoding="utf-8")
    pd.DataFrame(roles).to_csv(out / "role_table.csv", index=False, encoding="utf-8")
    md = [f"# Score of {a.root}", "", f"Found L2 = r0_taxi_v51.found_l2 (human check), taxi rule off / on; cols and wrong cols with the taxi rule on "
          f"(wrong = dup + other columns). Roles: {len(ROLE_ATTRS)} attributes of c3_score_v51.ROLE_PAIRS, taxi rule on, lost / gained vs {a.ref}.", ""]
    for dev in SETS:
        md += [f"## {dev}", "", "| run | found off | found on | cols | wrong | roles | lost vs ref | gained vs ref |", "|---|---|---|---|---|---|---|---|"]
        md += [f"| {r['run']} | {r[dev + '_found_taxi_off']} | {r[dev + '_found_taxi_on']} | {r[dev + '_cols']} | {r[dev + '_wrong']} | "
               f"{r[dev + '_roles_found']} | {r[dev + '_roles_lost_vs_ref'] or '-'} | {r[dev + '_roles_gained_vs_ref'] or '-'} |" for r in rows]
        md.append("")
    md += ["## Cost (all stages, both sets)", "", "| run | unguided (source) | calls | prompt tokens | output tokens | model seconds |", "|---|---|---|---|---|---|"]
    md += [f"| {r['run']} | {r['unguided']} ({r['unguided_src']}) | {r['calls']} | {r['prompt_tokens']} | {r['output_tokens']} | {r['model_seconds']} |"
           for r in rows]
    (out / "score.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
