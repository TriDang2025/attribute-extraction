"""wf_v5.6 K4 (diary Dec 5): the final runs on the lab server (8 x P40, llama-server per GPU). Called by server/run_final.sh; every command
writes under results/wf_v56/ (new root: the response cache key ignores cache_prompt, the GPU and the endpoint, so no wf_v55 folder is reused)
and skips what is done (DONE markers + the per-folder response cache of gpu_v55 / openai_v55). Settings: R4 naming_context on, R3 name_clash
off (--r4/--no-r4, --r3/--no-r3), prompt cache off (--cache-prompt, run_final.sh passes $CACHE), unguided rows kept and counted (gpu_v51).

python scripts/final_v56.py <command> [--sets dev50,dev50b] [--endpoints URL,...] [--fake]
  ours      Step 3 -> loop 2 for real (wf_v5.7 M1, loop2_v57: Step 1b, evidence check with GLiNER, naming, then rename + the frozen fixes F1-F4 of
            gpu_v55 post) -> Step 4 v5.0 ARMg seeds 0-2 -> ours/<set>/ + cost.json
  noex      the same with no worked examples in any prompt (--no-examples; examples_v43.disabled) -> ablation/noex/<set>/
  loop1     Step 4 on the loop-1 columns only (no loop 2); reads ours/<set> (run `ours` first) -> ablation/loop1/<set>/
  n300      Step 4 v5.0 at 300 dialogues (wf_v4.5 n300 Step 3 output, p1_batch 40, pair_cols 25), seeds 0-2 -> n300/step4
  tear      TEAR level 3 + recommendation (te, discover, coherence, integrate, tearstar) per set -> tear/results/ (scripts/tear_v56.py)
  dev50c-corpus / dev50c-1a   the two first steps of dev50c alone (they are also run inside `dev50c`), no gold -> scripts/dev50c_v56.py
  dev50c    corpus + Step 1a-2 (eigengap k), names + prompts, Step 3, loop 2 (real), rename, Step 4 -> dev50c/ours (dev50c_v56; refused on the laptop)
  cost      calls / tokens / seconds per stage + unguided counts -> <root>/cost.json
Loop 2 of ours / noex (and dev50c) is real since wf_v5.7 (loop2_v57); loop1 has no loop 2. The old replay of the cached v4.7 answers is gone from this runner.
"""
import argparse
import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import gpu_v48 as G48  # noqa: E402
import gpu_v51 as G51  # noqa: E402
import gpu_v55 as G55  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import examples_v43 as EX  # noqa: E402
from s1a import openai_v55 as O  # noqa: E402
from s1a import pipeline_v45 as PL  # noqa: E402
from s1a import step3_v44 as S3_44  # noqa: E402
from s1a import step4_v44 as S4  # noqa: E402
import loop2_v57 as L57  # noqa: E402

OUT = ROOT / "results" / "wf_v56"
FINAL = "final"                       # key of the run in gpu_v55.RUNS (switches set by register())
SETS = ("dev50", "dev50b")
COMMANDS = ("ours", "noex", "loop1", "n300", "tear", "dev50c-corpus", "dev50c-1a", "dev50c", "cost")


def switches(r3, r4):
    return {"naming_context": bool(r4), "name_clash": bool(r3)}


def register(root, r3, r4):
    """Put the run's switches into gpu_v55.RUNS (its step3 / post read them by run key) and into <root>/switches.json; a root that was started
    with other switches is refused (the cache of its folders would mix two settings)."""
    sw = switches(r3, r4)
    p = Path(root) / "switches.json"
    if p.exists() and B.read_json(p) != sw:
        raise SystemExit(f"{root} was started with switches {B.read_json(p)}, now {sw}: use another --root")
    p.parent.mkdir(parents=True, exist_ok=True)
    B.write_json(p, sw)
    G55.RUNS[FINAL] = sw
    return sw


@contextlib.contextmanager
def only_sets(*devs, extra=None):
    """The shared SETS dict of gpu_v46/48/50/51/55 (one object) holds only `devs` (+ `extra` {dev: run}) inside the block, restored after. The stage
    functions loop over it, so one set per process / root is possible."""
    sets = G51.SETS
    saved = dict(sets)
    sets.clear()
    sets.update({d: saved[d] for d in devs})
    sets.update(extra or {})
    try:
        yield sets
    finally:
        sets.clear()
        sets.update(saved)


# ---------------------------------------------------------------- ours / noex / loop1
def step4(backend, root, dev, log=print):
    """Step 4 v5.0 ARMg seeds 0-2 of one set (gpu_v51.step4_stage on <root>/<dev>/input) -> <root>/<dev>/step4_ARMg; skipped when done."""
    d = Path(root) / dev
    if G55.done(d, "step4"):
        log(f"step4 {dev}: done before, skipped")
        return
    res = G51.step4_stage(backend, root, sets={dev: G51.SETS[dev]}, log=log)
    chains = [{"run": r["run"], "ok": r["ok"], "tables": r["tables"]} for rows in res.values() for r in rows]
    if not all(c["ok"] for c in chains):
        log(f"WARNING step4 {dev}: chains not ok: {[c['run'] for c in chains if not c['ok']]} (recorded in DONE_step4)")
    G55.mark(d, "step4", {"chains": chains})


def cost(root, sets):
    """cost.json of a root: gpu_v51.cost_report (+ the loop-2 stage) + "unguided" (gpu_v51.unguided_report, loop 2 summed over its two folders) +
    "max_prompt_tokens" per stage and set; calls.csv beside it."""
    root = Path(root)
    with L57.cost_stage():
        res = G51.cost_report(root, sets)
        res["max_prompt_tokens"] = L57.max_prompt_tokens(root, sets)
    res["unguided"] = G51.unguided_report(root, sets)
    res["unguided"]["loop2"] = {dev: L57.loop2_unguided(root, dev) for dev in sets}
    B.write_json(root / "cost.json", res)
    return res


def pipeline(backend, tl, root, dev, log=print):
    """Step 3 -> loop 2 (real) -> rename + loop-2 fixes -> Step 4 on one set into `root` (every stage skips when done); then cost.json.
    tl = loop2_v57.Tools (encoders, GLiNER loader)."""
    with only_sets(dev), L57.loop1_at(root):
        G55.step3(backend, tl.enc3, root, FINAL, [dev], log)
        L57.stage(backend, tl, root, dev, log)
        G55.post(backend, tl.vec, root, FINAL, log)
        step4(backend, root, dev, log)
        return cost(root, [dev])


def noex(backend, tl, root, dev, log=print):
    """pipeline() with no worked example in any prompt (Step 3 names, rename, Step 4; loop 2 follows the same code)."""
    with EX.disabled():
        return pipeline(backend, tl, root, dev, log)


def loop1_input(ours_root, root, dev):
    """<root>/<dev>/input/a_llama44/<run>/a.columns.json = the loop-1 Step 4 input of ours (rename/run/<dev>, built by gpu_v50.build_run_dir)
    with the mention ids, through gpu_v48.prepare (its W2 file is replaced by the loop-1 columns, so no loop-2 column is added)."""
    ours_root, root, run = Path(ours_root), Path(root), G51.SETS[dev]
    if not G55.done(ours_root, "post"):
        raise SystemExit(f"loop1 {dev}: {ours_root} has no DONE_post; run `ours` first")
    rd = ours_root / "rename" / "run" / dev
    w2 = root / "w2_loop1only"
    B.write_json(w2 / dev / "a2.columns.json", B.read_json(S3_44.a_llama44_file(run, rd / "step3")))
    return G48.prepare(dev, run, root, w2=w2, loop1=ours_root / "rename" / "run")


def loop1(backend, ours_root, root, dev, log=print):
    """Ablation 'loop 1 only': Step 4 on the loop-1 columns of ours, no loop 2."""
    with only_sets(dev):
        if not G55.done(Path(root) / dev, "step4"):
            loop1_input(ours_root, root, dev)
        step4(backend, root, dev, log)
        return cost(root, [dev])


# ---------------------------------------------------------------- n300
def n300(backend, out, log=print):
    """Step 4 v5.0 ARMg, seeds 0-2, on the wf_v4.5 n300 Step 3 output (gpu_v55.s5 with seeds 0-2)."""
    st = G55.s5(backend, out, log=log, seeds=G48.SEEDS, stage="n300")
    B.write_json(Path(out) / "unguided.json", G51.unguided_count(out))
    return st


# ---------------------------------------------------------------- command line
def make_backend(a):
    """The fakes (--fake) or the server backend of the endpoints (as gpu_v55.main)."""
    if a.fake:
        return G51.Fakes51()
    print("endpoints ready:", O.wait_ready(a.endpoints.split(",")))
    return O.from_args(a)


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=COMMANDS)
    ap.add_argument("--sets", default=",".join(SETS), help="tear: also dev50c; the other commands: dev50 / dev50b")
    ap.add_argument("--root", type=Path, default=OUT, help="results root (default results/wf_v56)")
    ap.add_argument("--fake", action="store_true", help="laptop fakes instead of a server (tear: a canned client)")
    ap.add_argument("--r3", action=argparse.BooleanOptionalAction, default=False, help="R3 name_clash (default off)")
    ap.add_argument("--r4", action=argparse.BooleanOptionalAction, default=True, help="R4 naming_context (default on)")
    O.add_args(ap)
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    sets = [s for s in a.sets.split(",") if s]
    root = Path(a.root)
    if a.command not in ("tear", "dev50c-corpus", "dev50c-1a", "dev50c", "n300") and any(s not in SETS for s in sets):
        raise SystemExit(f"--sets must be among {list(SETS)} for {a.command}")
    if a.command == "tear":
        import tear_v56
        return tear_v56.run(a, sets, root)
    if a.command.startswith("dev50c"):
        import dev50c_v56
        return dev50c_v56.run(a, root)
    if a.command == "n300":
        print(json.dumps(n300(make_backend(a), root / "n300" / "step4"), indent=1))
        return
    sw = register(root, a.r3, a.r4)
    print("switches", sw)
    if a.command == "cost":
        for kind, sub in (("ours", "ours"), ("noex", "ablation/noex"), ("loop1", "ablation/loop1")):
            for dev in sets:
                if (root / sub / dev).exists():
                    cost(root / sub / dev, [dev])
        return
    backend = make_backend(a)
    tl = L57.tools(a.fake) if a.command != "loop1" else None
    for dev in sets:
        if a.command == "ours":
            pipeline(backend, tl, root / "ours" / dev, dev)
        elif a.command == "noex":
            noex(backend, tl, root / "ablation" / "noex" / dev, dev)
        else:
            loop1(backend, root / "ours" / dev, root / "ablation" / "loop1" / dev, dev)


if __name__ == "__main__":
    main()
