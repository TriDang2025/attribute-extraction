"""wf_v5.5 server runner (diary Dec 3): the v5.1 stages on llama.cpp servers (lab, 8 x Tesla P40) or LM Studio (laptop), over HTTP
(s1a/openai_v55.OpenAIBackend). Called by server/run_tests.sh and server/run_main.sh; every command writes under results/wf_v55/ and skips
what is done (done markers + the per-job response cache), so a rerun after a crash goes on where it stopped.

python scripts/gpu_v55.py <command> [--endpoints URL,...] [--gguf FILE | --gguf-sha SHA] [--fake]
  probe-build    laptop, once: results/wf_v55/probe20/ = 20 real prompts + schemas (12 Step 3, 2 Step 1b, 6 Step 4 v5.0) and manifest.json
  smoke          guided smoke test on every endpoint -> <out>/smoke.json; exit 1 if one fails
  probe          the 20 probe prompts on the given endpoint(s) -> <out>/ (prompts copied in, responses/, probe.json)
  compare A B    share of identical answers between two probe folders -> printed + <B>/compare_<A name>.json
  step3          Step 3 in full (frozen v4.4 + the run's R3 / R4 switches) -> s4/<run>/<set>/step3     (S3 = run a, dev50)
  post           context split, rename (R4 per run), column clash (R3 per run), loop 2 replay -> s4/<run>/rename, s4/<run>/<set>/input
  s5             Step 4 v5.0 (ARMg) seed 0 with p1_batch 40 + pair_cols 25 on the wf_v4.5 n300 Step 3 output -> s5/step4
  cost           calls / tokens / seconds per stage of s4/<run> -> s4/<run>/cost.json (+ calls.csv); key "unguided" = {stage: {set: {rows, unguided, share}}}
Runs of S4 (diary): a = R3 off, R4 off (v5.0); b = R4 on; c = R3 + R4 on (= v5.1 R5).
--fake: the laptop fakes instead of a server (gpu_v51.Fakes51, fake name encoder), for testing the scripts; writes under --root.
Rules: temperature 0, seed 0, guided JSON; finish_reason "error" stops the stage; wf_v5.6: a row that is
not guided is kept, warned about and counted (cost.json["unguided"]), and stops the stage only above gpu_v51.UNGUIDED_MAX_SHARE (2%) of its rows;
STRICT_GUIDED=1 = any unguided row stops (v5.5). The server env var ALLOW_UNGUIDED is ignored. Never dev50c here.
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import gpu_v48 as G48  # noqa: E402
import gpu_v51 as G51  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import openai_v55 as O  # noqa: E402
from s1a import pipeline_v45 as PL  # noqa: E402
from s1a import step3_v44 as S3  # noqa: E402
from s1a import step4_v44 as S4  # noqa: E402

OUT = ROOT / "results" / "wf_v55"
PROBE = OUT / "probe20"
RUNS = {"a": {"naming_context": False, "name_clash": False}, "b": {"naming_context": True, "name_clash": False},
        "c": {"naming_context": True, "name_clash": True}}
N300 = ROOT / "results" / "wf_v45" / "w4" / "n300"
N300_SET = "w4_n300"
S5_SWITCHES = {"p1_batch": 40, "pair_cols": 25}
SETS = G51.SETS                                          # dev50, dev50b only (never dev50c)
# probe sources: (folder, manifest relative to it, families, how many of each)
PROBE_SRC = [
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_names.json", ("names",), 3),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_merge.json", ("merge_q",), 2),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest.json", ("reconcile",), 2),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_rescue_n.json", ("rescue_n",), 1),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_rescue_q.json", ("rescue_q",), 1),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_split44.json", ("splitk",), 1),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_clash.json", ("clash_q",), 1),
    (ROOT / "results/wf_v51/r5/dev50/step3", "manifest_stage2.json", ("dupcheck_rc",), 1),
    (ROOT / "results/wf_v41/step1b", "manifest.json", ("s1b",), 2),
    (ROOT / "results/wf_v50/g5/dev50/step4_ARMg", "manifests/a_llama44_stage1.json", ("s43_p1",), 1),
    (ROOT / "results/wf_v50/g5/dev50/step4_ARMg", "manifests/a_llama44_stage2.json", ("s43_p2",), 2),
    (ROOT / "results/wf_v50/g5/dev50/step4_ARMg", "manifests/a_llama44_stage3.json", ("s43_pair",), 2),
    (ROOT / "results/wf_v50/g5/dev50/step4_ARMg", "manifests/a_llama44_stage4.json", ("s43_key",), 1),
]


# ---------------------------------------------------------------- probe set (L2 / S2)
def probe_build(dst=PROBE):
    """Copy the first jobs of each probe family (prompt + schema) into dst with new job names; manifest.json lists them. Returns the jobs."""
    dst = Path(dst)
    (dst / "prompts").mkdir(parents=True, exist_ok=True)
    jobs = []
    for folder, manifest, fams, n in PROBE_SRC:
        src = [j for j in B.read_json(folder / manifest)["jobs"] if j["family"] in fams][:n]
        if len(src) < n:
            raise ValueError(f"{folder / manifest}: {len(src)} jobs of {fams}, need {n}")
        for j in src:
            name = f"p{len(jobs):02d}_{j['family']}"
            shutil.copyfile(folder / j["prompt"], dst / "prompts" / f"{name}.txt")
            shutil.copyfile(folder / j["schema"], dst / "prompts" / f"{name}.schema.json")
            jobs.append({**j, "job": name, "prompt": f"prompts/{name}.txt", "schema": f"prompts/{name}.schema.json", "run_tag": "v55_probe",
                         "source": f"{folder.relative_to(ROOT).as_posix()}/{j['prompt']}"})
    B.write_json(dst / "manifest.json", {"jobs": jobs})
    return jobs


def probe(backend, out, n=None):
    """The probe jobs (first n) on `backend` into out; returns a summary (parse errors, guided, finish, tokens, tok/s)."""
    out = Path(out)
    jobs = B.read_json(PROBE / "manifest.json")["jobs"][:n]
    shutil.copytree(PROBE / "prompts", out / "prompts", dirs_exist_ok=True)
    t0 = time.time()
    backend.run(out, jobs)
    rows = [B.last_row(out / "responses" / f"{j['job']}.jsonl") for j in jobs]
    secs = sum(r.get("job_seconds") or 0 for r in rows)
    res = {"jobs": len(rows), "parse_errors": sum(bool(r["errors"]) for r in rows), "guided": sum(r["guided"] is True for r in rows),
           "finish": {f: sum(r["finish_reason"] == f for r in rows) for f in sorted({str(r["finish_reason"]) for r in rows})},
           "keys_ok": sum(not r["errors"] for r in rows), "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in rows),
           "output_tokens": sum(r.get("output_tokens") or 0 for r in rows), "model_seconds": round(secs, 1),
           "wall_seconds": round(time.time() - t0, 1),
           "template_mismatch": [r["job"] for r in rows if r.get("prompt_tokens_local") not in (None, r.get("prompt_tokens"))]}
    res["output_tok_per_s"] = round(res["output_tokens"] / secs, 2) if secs else None
    B.write_json(out / "probe.json", res)
    return res


def compare(a, b):
    """Share of probe jobs whose raw answers are identical in folders a and b."""
    jobs = B.read_json(PROBE / "manifest.json")["jobs"]
    pairs = [(B.last_row(Path(a) / "responses" / f"{j['job']}.jsonl"), B.last_row(Path(b) / "responses" / f"{j['job']}.jsonl")) for j in jobs]
    pairs = [(x, y) for x, y in pairs if x and y]
    same = [x["job"] for x, y in pairs if x["raw"] == y["raw"]]
    res = {"a": str(a), "b": str(b), "compared": len(pairs), "identical": len(same), "share": round(len(same) / len(pairs), 3) if pairs else None,
           "differ": sorted({x["job"] for x, _ in pairs} - set(same))}
    B.write_json(Path(b) / f"compare_{Path(a).name}.json", res)
    return res


# ---------------------------------------------------------------- S3 / S4 / S5
def done(folder, stage):
    return (Path(folder) / f"DONE_{stage}").exists()


def mark(folder, stage, info):
    Path(folder).mkdir(parents=True, exist_ok=True)
    B.write_json(Path(folder) / f"DONE_{stage}", {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "info": info})


def step3(backend, enc3, root, run, sets, log=print):
    for dev in sets:
        if done(Path(root) / dev, "step3"):
            log(f"step3 {run} {dev}: done before, skipped")
            continue
        info = G51.step3_stage(backend, enc3, root=root, sets={dev: SETS[dev]}, switches=RUNS[run], log=log)
        mark(Path(root) / dev, "step3", info[dev])


def post(backend, vec_enc, root, run, log=print):
    if done(root, "post"):
        log(f"post {run}: done before, skipped")
        return
    missing = [d for d in SETS if not done(Path(root) / d, "step3")]
    if missing:
        raise RuntimeError(f"post {run}: Step 3 not done for {missing}")
    ren = G51.rename_stage(backend, vec_enc, root=root, switches=RUNS[run], log=log)
    paths = G51.loop2_stage(vec_enc, root=root)
    mark(root, "post", {"renamed": {d: sum(x["renamed"] for x in r["renamed"]) for d, r in ren.items()},
                        "clash": {d: len(r["clash"]) for d, r in ren.items()}, "inputs": {d: str(p) for d, p in paths.items()}})


def s5(backend, out, log=print, seeds=(0,), stage="s5"):
    """Step 4 v5.0 frozen (ARMg) with the F3 switches on the n300 Step 3 output of wf_v4.5 -> out; returns final/status.json rows.
    wf_v5.5 S5: seed 0 (stage "s5"); wf_v5.6 final_v56 n300: seeds 0-2 (stage "n300")."""
    out = Path(out)
    if done(out, stage):
        log(f"{stage}: done before, skipped")
        return B.read_json(out / "final" / "status.json")
    cfg = S4.with_switches(G48.config(G51.VARIANT), **S5_SWITCHES)
    with PL.use_corpus(N300_SET, B.read_json(N300 / "entities.json"), N300 / "a_prompts"):
        S4.run(out, backend, inputs=("a_llama44",), sets=(N300_SET,), seeds=tuple(seeds), cfg=cfg, step3_dirs={"a_llama44": N300 / "step3" / "a_llama44"})
    G51.assert_guided(out)
    st = B.read_json(out / "final" / "status.json")
    mark(out, stage, st)
    return st


class Mixed:
    """Laptop L2.3: the jobs of `ents` go to the real backend, all others to the fakes (so the post steps and scorers see a whole set)."""

    def __init__(self, real, fake, ents):
        self.real, self.fake, self.ents = real, fake, set(ents)

    def run(self, out, jobs):
        mine = [j for j in jobs if j.get("ent") in self.ents]
        rest = [j for j in jobs if j.get("ent") not in self.ents]
        a = self.real.run(out, mine) if mine else {"jobs": 0, "run": 0, "parse_errors": 0}
        b = self.fake.run(out, rest) if rest else {"jobs": 0, "run": 0, "parse_errors": 0}
        return {k: a.get(k, 0) + b.get(k, 0) for k in ("jobs", "run", "parse_errors")}

    def __getattr__(self, name):
        return getattr(self.real, name)


# ---------------------------------------------------------------- main
def encoders(fake):
    if fake:
        return S3.FakeEncoder(), G51.G50.CachedEnc(G51.R5, "vectors.npz")
    from run import encoder as make_encoder
    return S3.bge_m3_encoder(device="cpu"), G51.G50.CachedEnc(G51.R5, "vectors.npz", fallback=make_encoder())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("probe-build", "smoke", "probe", "compare", "step3", "post", "s5", "cost"))
    ap.add_argument("folders", nargs="*", help="compare: the two probe folders")
    ap.add_argument("--run", choices=tuple(RUNS), default="a")
    ap.add_argument("--sets", default="dev50,dev50b")
    ap.add_argument("--out", type=Path, help="smoke / probe output folder")
    ap.add_argument("--n", type=int, help="probe: only the first n prompts")
    ap.add_argument("--root", type=Path, default=OUT, help="results root (default results/wf_v55)")
    ap.add_argument("--fake", action="store_true", help="laptop fakes instead of a server")
    ap.add_argument("--real-entities", default="", help="laptop L2.3: only these entities (comma list) use the server, the rest the fakes")
    O.add_args(ap)
    a = ap.parse_args()
    sets = [s for s in a.sets.split(",") if s]
    if any(s not in SETS for s in sets):
        raise SystemExit(f"--sets must be among {list(SETS)} (never dev50c)")
    if a.command == "probe-build":
        print(len(probe_build()), "probe jobs ->", PROBE)
        return
    if a.command == "compare":
        print(json.dumps(compare(*a.folders), indent=1))
        return
    root = Path(a.root) / "s4" / a.run
    if a.command == "cost":
        res = G51.cost_report(root)
        res["unguided"] = G51.unguided_report(root)         # written to cost.json only: cost_report callers loop over its stages
        B.write_json(root / "cost.json", res)
        print(json.dumps(res, indent=1))
        return
    if a.fake:
        backend = G51.Fakes51()
    else:
        print("endpoints ready:", O.wait_ready(a.endpoints.split(",")))
        backend = O.from_args(a)
        if a.real_entities:
            backend = Mixed(backend, G51.Fakes51(), a.real_entities.split(","))
    if a.command == "smoke":
        res = {"fake": True} if a.fake else {ep: list(v) for ep, v in backend.smoke().items()}
        B.write_json(Path(a.out) / "smoke.json", res)
        print(json.dumps(res, indent=1))
        if not all(v[2] for k, v in res.items() if k != "fake"):
            raise SystemExit("guided smoke test failed: stop and send the log")
    elif a.command == "probe":
        print(json.dumps(probe(backend, a.out, a.n), indent=1))
    elif a.command == "step3":
        enc3, _ = encoders(a.fake or bool(a.real_entities))
        step3(backend, enc3, root, a.run, sets)
    elif a.command == "post":
        _, vec = encoders(a.fake or bool(a.real_entities))
        post(backend, vec, root, a.run)
    elif a.command == "s5":
        st = s5(backend, Path(a.root) / "s5" / "step4")
        print(json.dumps(st, indent=1))


if __name__ == "__main__":
    main()
