"""wf_v5.4 F3: tests of Step 4 pass 1 in batches (switch p1_batch, s1a/step4_p1batch_v54.py). Laptop only, fake model, no GPU.

python scripts/f3_p1batch_v54.py [--batch 40] [--n-cols 300] -> results/wf_v54/f3/{f3.json, f3.md}
1. Switch off = v5.0: with_switches(..., p1_batch=0) adds no key; the Step 4 v5.0 GPU runs (results/wf_v50/g5/<set>/step4_ARMg, variant ARMg) are
   rebuilt stage by stage from their own saved responses with today's code (copy in work/), and every prompt and schema file must be byte-equal.
2. Scale: a fake input of N columns (the dev50 v5.0 input columns repeated with new ids and names, entity blocks kept) runs the whole ARMg chain
   with the fake model (gpu_v46.Fakes), switch off and p1_batch on; prompt tokens per stage (Llama-3.1 tokenizer if on the laptop, else 4 chars
   per token). Pass: the batched chain finishes and no prompt is over LIMIT tokens.
"""
import argparse
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import gpu_v46 as G46  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import t9_cost_v44 as T9  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import step4_v44 as S4  # noqa: E402

OUT = ROOT / "results" / "wf_v54" / "f3"
WORK = OUT / "work"
LIMIT = 8000
SRC = G50.G5 / "{dev}" / "step4_ARMg"
STAGES = (1, 2, "reask", "reask2", 3, 4)


def rebuild(src, dst):
    """Copy a finished Step 4 out dir without its prompts, rebuild every stage from the saved responses; return the differing prompt files."""
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("prompts"))
    chains = B.read_json(dst / "chains.json")
    for k in STAGES:
        if k == "reask":
            S4.build_reask_stage(dst, chains)
        elif k == "reask2":
            S4.build_reask_stage(dst, chains, round_=2)
        else:
            S4.build_stage(dst, k, chains)
    a, b = src / "prompts", dst / "prompts"
    names = sorted(p.name for p in a.iterdir())
    built = sorted(p.name for p in b.iterdir())
    lf = lambda p: p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else None  # noqa: E731  (git checkout may write CRLF)
    differ = [n for n in names if lf(a / n) != lf(b / n)]
    return {"files": len(names), "built": len(built), "equal": len(names) - len(differ), "differ": differ, "extra": sorted(set(built) - set(names))}


def fake_input(n_cols, d):
    """N columns from the dev50 v5.0 input, repeated (new ids "<entity>:<n>", name + " r<k>"), entity blocks in the input order."""
    src = G50.G5 / "dev50" / "input" / "a_llama44" / "c_n50" / "a.columns.json"
    base, by_ent = B.read_json(src), defaultdict(list)
    for c in base:
        by_ent[c["id"].split(":")[0]].append(c)
    cols, r = [], 0
    while len(cols) < n_cols:
        for c in base:
            if len(cols) == n_cols:
                break
            ent = c["id"].split(":")[0]
            cols.append({**c, "id": f"{ent}:{len(cols) + 1}", "name": c["name"] if r == 0 else f"{c['name']} r{r}"})
        r += 1
    cols.sort(key=lambda c: list(by_ent).index(c["id"].split(":")[0]))       # one block per entity, as a real input
    d.mkdir(parents=True, exist_ok=True)
    B.write_json(d / "a.columns.json", cols)
    return d / "a.columns.json"


def scale_run(n_cols, p1_batch, tok, pair_cols=None):
    """Whole ARMg chain (seed 0) on the fake input with the fake model; prompt tokens per stage family and the chain status."""
    d = WORK / f"scale_{n_cols}_p1b{p1_batch or 0}_pc{pair_cols or 0}"
    if d.exists():
        shutil.rmtree(d)
    p = fake_input(n_cols, d / "input" / "fake")
    cfg = S4.with_switches(G50.G48.config("ARMg"), p1_batch=p1_batch, pair_cols=pair_cols)
    chains = [{"id": f"fake_{n_cols}_s0", "kind": "main", "input": "a_llama44", "set": "fake", "seed": 0, "exclude": [], "prompt_version": "v44",
               "columns_file": p.relative_to(ROOT).as_posix(), "switches": dict(cfg["switches"]), "thresholds": dict(cfg["thresholds"]),
               "values_file": None, **{k: cfg[k] for k in ("p1_batch", "pair_cols", "p2_batch", "merge_same_entity", "p2_reask", "p2_reask2") if cfg.get(k)}}]
    out, fake = d / "step4", G46.Fakes()
    B.write_json(out / "chains.json", chains)
    for k in (1, 2, 3, 4):
        fake.run(out, S4.build_stage(out, k, chains))
        if k == 1 and cfg.get("p1_batch"):
            fake.run(out, S4.build_pick_stage(out, chains))
        if k == 2:
            fake.run(out, S4.build_reask_stage(out, chains))
            fake.run(out, S4.build_reask_stage(out, chains, round_=2))
    status = S4.assemble_all(out, chains)
    fam = defaultdict(list)
    for f in sorted((out / "prompts").glob("*.txt")):
        stem = f.stem.removeprefix(chains[0]["id"] + "_")
        kind = ("p1_pick" if stem == "p1_pick" else "p1_batch" if stem.startswith("p1_b") else "p1" if stem == "p1"
                else "p2_reask" if stem.startswith("p2_") and "_r" in stem.split("_b", 1)[-1] else "p2" if stem.startswith("p2")
                else "pair" if stem.startswith("r") else "key" if stem.startswith("k") else stem)
        fam[kind].append(T9.n_tokens([f.read_text(encoding="utf-8")], tok)[0])
    return {"columns": n_cols, "p1_batch": p1_batch or 0, "pair_cols": pair_cols or 0, "ok": status[0]["ok"], "error": status[0]["error"], "tables": status[0]["tables"],
            "jobs": {k: len(v) for k, v in fam.items()}, "max_tokens": {k: max(v) for k, v in fam.items()},
            "over_limit": {k: sum(x > LIMIT for x in v) for k, v in fam.items() if any(x > LIMIT for x in v)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--n-cols", type=int, default=300)
    ap.add_argument("--pair-cols", type=int, default=25)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    base = G50.G48.config("ARMg")
    if not S4.with_switches(base, p1_batch=0, pair_cols=0) == S4.with_switches(base) == base:
        raise SystemExit("p1_batch=0 / pair_cols=0 change the config")
    res = {"off_equals_v50": {dev: rebuild(Path(str(SRC).format(dev=dev)), WORK / f"rebuild_{dev}") for dev in ("dev50", "dev50b")}}
    tok = T9.tokenizer()
    res["tokens"] = "Llama-3.1 tokenizer" if tok else "est. 4 chars / token"
    res["scale"] = [scale_run(n, b, tok, pc) for n in (82, a.n_cols) for b, pc in ((0, None), (a.batch, None), (a.batch, a.pair_cols))]
    B.write_json(OUT / "f3.json", res)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
