"""wf_v5.7 M1 (diary Dec 6): loop 2 for real on llama.cpp, in place of the wf_v5.1-v5.6 replay of the cached v4.7 vLLM answers.

Used by final_v56.py (ours, noex) and dev50c_v56.py. Nothing is copied from the old loop-2 code; it is called:
  stage()     = loop2_v46.run_loop2 with config/wf_v47_loop2.json (Step 1b: 3 orders x 2 questions per entity, vote 1/3 + separate names;
                the evidence check = bge-m3 retrieval + GLiNER per suggested name; Step 3 naming of the kept clusters, 3 orders, name hint;
                duplicate check against the loop-1 columns) on <root>/<dev> (the Step 3 output of the set is <root>/<dev>/step3), through the
                guarded llama.cpp backend (gpu_v51.Guarded: call limit, finish_reason error stops, unguided rows kept and counted).
                Writes <root>/<dev>/loop2/ (loop2_v46 layout) and DONE_loop2.
  then gpu_v55.post (the old code path, unchanged) reads that folder: context split + rename, then the frozen loop-2 fixes F1-F4
  (gpu_v50.build_inputs -> replay_v48 -> loop2_fix_v48) on the REAL loop-2 columns. gpu_v50.build_run_dir copies <LOOP1>/<dev>/loop2 into the
  rename run folder; loop1_at(root) points the LOOP1 constant of gpu_v48 / 50 / 51 at <root> for the duration of the stage chain.
Loop 2 runs on the Step 3 columns before the context split and rename (as the v4.7 run did on the v4.6 loop-1 columns).
cost.json gets one more stage `loop2` (cost_stage) and `max_prompt_tokens` per stage and set.
"""
import contextlib
import sys
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import gpu_v48 as G48  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import gpu_v51 as G51  # noqa: E402
import gpu_v55 as G55  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import log_v44 as L44  # noqa: E402
from s1a import loop2_v46 as L2  # noqa: E402
from s1a import pipeline_v45 as PL  # noqa: E402
from s1a import step3_v44 as S3  # noqa: E402

MAX_CALLS = 300            # calls per set (the v4.7 run needed 48 and 53); over it = stop (gpu_v51.CallLimit)
Tools = namedtuple("Tools", "enc3 vec enc_1a gliner")   # name encoder of Step 3 | vectors of the rename / replay | bge-m3 of Step 1a | GLiNER loader


@contextlib.contextmanager
def loop1_at(root):
    """gpu_v48 / 50 / 51 .LOOP1 = root inside the block (where build_run_dir and prepare look for <dev>/loop2 and <dev>/step3), restored after."""
    mods = (G48, G50, G51)
    old = [(m, m.LOOP1) for m in mods]
    for m in mods:
        m.LOOP1 = Path(root)
    try:
        yield
    finally:
        for m, v in old:
            m.LOOP1 = v


def tools(fake):
    """Tools of a run. fake: hashed-trigram name encoder, fake bge-m3 for everything else, no GLiNER spans (laptop plumbing). Real: the CPU bge-m3
    (chunking Encoder with its disk cache) for Step 1a / loop 2 and as the fallback of the cached replay vectors, GLiNER from CHK_MODELS."""
    if fake:
        from gpu_v46 import FakeEnc, NoGliner
        return Tools(S3.FakeEncoder(), FakeEnc(), FakeEnc(), NoGliner)
    from run import encoder
    from s1a import spans as SP
    enc_1a = encoder()
    return Tools(S3.bge_m3_encoder(device="cpu"), G50.CachedEnc(G51.R5, "vectors.npz", fallback=enc_1a), enc_1a, SP.load)


def stage(backend, tl, root, dev, log=print):
    """Loop 2 for real on <root>/<dev> (needs its step3/ output). Skipped when <root>/<dev>/DONE_loop2 exists."""
    folder = Path(root) / dev
    if G55.done(folder, "loop2"):
        log(f"loop2 {dev}: done before, skipped")
        return
    run = G51.SETS[dev]
    bk = G51.Guarded(backend, MAX_CALLS, f"loop2 {dev}")
    with PL.use_corpus(run, B.read_json(G51.Y3 / dev / "entities.json"), G51.Y3 / dev / "a_prompts"):
        info = L2.run_loop2(folder, run, bk, tl.enc_1a, tl.gliner, L2.load_config(L2.CONFIG_V47), log=log)
    if hasattr(tl.enc_1a, "save"):
        tl.enc_1a.save()
    for sub in ("step1b", "step3"):
        G51.assert_guided(folder / "loop2" / sub)
    log(f"loop2 {dev}: {bk.calls} calls | {({k: v for k, v in info.items() if k not in ('cost', 'folder')})}")
    G55.mark(folder, "loop2", {k: v for k, v in info.items() if k != "cost"})


# ---------------------------------------------------------------- cost.json
@contextlib.contextmanager
def cost_stage():
    """gpu_v51.STAGES + the loop-2 folder (L44.call_rows reads its step1b/ and step3/ response folders) inside the block."""
    old = G51.STAGES
    G51.STAGES = (*old, ("loop2", lambda root, dev: Path(root) / dev / "loop2"))
    try:
        yield
    finally:
        G51.STAGES = old


def loop2_unguided(root, dev):
    """gpu_v51.unguided_count summed over the two response folders of loop 2 (unguided_count looks at <folder>/responses only)."""
    cs = [G51.unguided_count(Path(root) / dev / "loop2" / sub) for sub in ("step1b", "step3")]
    rows, bad = sum(c["rows"] for c in cs), sum(c["unguided"] for c in cs)
    return {"rows": rows, "unguided": bad, "share": bad / rows if rows else 0.0}


def max_prompt_tokens(root, sets):
    """{stage: {dev: largest prompt_tokens of one call}} of the cached rows of gpu_v51.STAGES (call it inside cost_stage() for loop 2 too;
    0 for a missing folder)."""
    res = {}
    for stage, folder in G51.STAGES:
        res[stage] = {}
        for dev in sets:
            f = folder(root, dev)
            res[stage][dev] = max([r["prompt_tokens"] or 0 for r in L44.call_rows(f)], default=0) if f.exists() else 0
    return res


# ---------------------------------------------------------------- scorer inputs (Step 4 scorer, step4_score_v49.prepare)
@contextlib.contextmanager
def scorer_inputs(set_dir):
    """Point the frozen-file constants the Step 4 scorer reads at the run's own real loop-2 files, inside the block:
    gpu_v48.W2 = <set_dir>/../rename/w2 (merged_columns.json = loop-2 columns after the fixes F1-F4) and gpu_v48.LOOP1 = <set_dir>/.. (loop2/evidence/
    clusters.json of the real loop 2). set_dir = <root>/<dev>/<dev> as score_final.find_parts gives it. Use the "spans" view: the "spans+hc" fallback
    reads the human-check key of the old v4.7 columns, whose ids the real loop 2 does not have."""
    base = Path(set_dir).parent
    old = (G48.W2, G48.LOOP1)
    G48.W2, G48.LOOP1 = base / "rename" / "w2", base
    try:
        yield
    finally:
        G48.W2, G48.LOOP1 = old
