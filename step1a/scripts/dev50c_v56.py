"""wf_v5.6 K4: dev50c, the sealed final-check set (SPLITS.md), run once with the frozen pipeline and no gold.

Laptop, once (CPU, no LLM; needs V56_DEV50C_OK=1; gold is never read):
  python scripts/final_v56.py dev50c-corpus   -> data/wf_v56_corpora/dev50c.jsonl ({"id","text"}; the 50 texts of split.dev50c from TEAR's pool)
  python scripts/final_v56.py dev50c-1a       -> results/graph_v22_dev50c (Step 1a-2 as every earlier raw run: corpus_v45.step1a, GLiNER + bge-m3 on
                                                 CPU, the same call as dev50 = c_n50 and dev50b = c_n50b; GLiNER is not installed on the server)
Server (final_v56.py dev50c, part `dev50c` of run_final.sh; refused on the laptop):
  names + prompts  entity names by the LLM (entity_names_v46.names_for_run) and the frozen A prompts (pipeline_v45.build_prompts) -> dev50c/data/y3/dev50c,
                   the files results/wf_v46/y3/<set> hold for dev50 / dev50b (same 6 lines as pipeline_v46.run_pipeline)
  Step 3 (R4 on, R3 off) -> loop 2 for real (loop2_v46.run_loop2, config v4.7: Step 1b 3 orders, evidence check, naming; needs GLiNER for the
  evidence check) -> rename + loop-2 replay fixes (gpu_v55.post) -> Step 4 ARMg seeds 0-2, all in dev50c/ours/dev50c (+ cost.json).
dev50 / dev50b read their loop-1 files from results/wf_v46/y3 and the loop-2 answers from results/wf_v47/z4/run1; dev50c has neither, so the
module constants Y3 / LOOP1 of gpu_v48/50/51 are pointed at dev50c/data/{y3,loop1} while it runs (extra_set); loop1/dev50c is dev50c/ours/dev50c.
Scoring (final check, laptop, later): register_scoring() points step4_inputs.GT_LEVELS at the gold built in wf_v5.0 G0 (results/wf_v50/g0/gt);
check_gold_matches() compares the raw run's mention table with the G0 export first. NOT run, NOT tested on real data.
"""
import contextlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import final_v56 as F  # noqa: E402
import gpu_v48 as G48  # noqa: E402
import gpu_v50 as G50  # noqa: E402
import gpu_v51 as G51  # noqa: E402
import gpu_v55 as G55  # noqa: E402
import replay_v48 as R48  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import corpus_v45 as CO  # noqa: E402
from s1a import entity_names_v46 as EN  # noqa: E402
from s1a import loop2_v46 as L2  # noqa: E402
from s1a import pipeline_v45 as PL  # noqa: E402

DEV = RUN = "dev50c"                                   # set name = run name: results/graph_v22_dev50c holds the raw Step 1a-2 run
TEAR_POOL = ROOT.parent / "tear" / "data" / "conversation" / "pool.jsonl"
CORPUS = ROOT / "data" / "wf_v56_corpora" / "dev50c.jsonl"
G0_GT_LEVELS = "results/wf_v50/g0/gt/gt_levels.csv"
G0_EXPORT = ROOT / "results" / "wf_v50" / "g0" / "graph_v22_dev50c"


def guard(fake, endpoints=""):
    """Real dev50c work is refused on the laptop (Windows, or the LM Studio port 1234) and without V56_DEV50C_OK=1 (run_final.sh sets it for a
    server run). The fake model is allowed anywhere (it never reads dev50c data)."""
    if fake:
        return
    if sys.platform == "win32" or ":1234" in (endpoints or ""):
        raise SystemExit("dev50c is sealed (SPLITS.md): real runs only on the lab server, never on the laptop / LM Studio")
    if os.environ.get("V56_DEV50C_OK") != "1":
        raise SystemExit("dev50c is sealed: set V56_DEV50C_OK=1 to confirm this is the final run")


# ---------------------------------------------------------------- laptop: corpus + Step 1a-2 (no gold)
def build_corpus(pool_rows, out=CORPUS):
    """{"id","text"} rows of split.dev50c(pool rows) (the same 50 texts as the dev50c ids of tear/eval/reproduce.eval_pool_ids), written to `out`."""
    from s1a import split as SP
    rows = [{"id": r["id"], "text": r["text"]} for r in SP.dev50c(list(pool_rows))]
    if len(rows) != SP.DEV50C_N or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"dev50c: {len(rows)} rows, expected {SP.DEV50C_N} distinct ids (is this the 300-text TEAR pool?)")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("".join(__import__("json").dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return rows


def step1a(corpus=CORPUS, enc=None, log=print):
    """Step 1a-2 of the dev50c corpus into results/graph_v22_dev50c (corpus_v45.step1a, as the raw dev50 / dev50b runs)."""
    if enc is None:
        from run import encoder
        enc = encoder()
    return CO.step1a(corpus, RUN, enc, log=log)


# ---------------------------------------------------------------- server: names + prompts, extra set
def names_and_prompts(backend, data_y3, log=print):
    """Entity names (LLM) and the frozen A prompts of dev50c -> <data_y3>/dev50c/{entities.json, entity_names.json, names/, a_prompts/}. Skipped when done."""
    d = Path(data_y3) / DEV
    if G55.done(d, "names"):
        log("dev50c names + prompts: done before, skipped")
        return
    rec = EN.names_for_run(RUN, d, backend, log=log)
    entmap = CO.entity_map(RUN)
    B.write_json(d / "entities.json", entmap)
    with PL.use_corpus(RUN, entmap, d / "a_prompts"):
        PL.build_prompts(RUN, entmap, d / "a_prompts")
    G55.mark(d, "names", {"entities": entmap, "fallback": rec["fallback"]})


@contextlib.contextmanager
def extra_set(data_root, loop1_root):
    """dev50c is a set of the stage functions: SETS gets it (alone) and Y3 / LOOP1 of gpu_v48 / 50 / 51 point at dev50c's own files."""
    mods = (G48, G50, G51)
    old = [(m, n, getattr(m, n)) for m in mods for n in ("Y3", "LOOP1")]
    for m in mods:
        m.Y3, m.LOOP1 = Path(data_root) / "y3", Path(loop1_root)
    R48.RUN_OF[DEV] = RUN                              # replay_v48's own dev -> run table
    try:
        with F.only_sets(extra={DEV: RUN}) as sets:
            yield sets
    finally:
        R48.RUN_OF.pop(DEV, None)
        for m, n, v in old:
            setattr(m, n, v)


def loop2_real(backend, enc_1a, gliner_loader, folder, log=print):
    """Loop 2 for real on the loop-1 folder (Step 3 output of dev50c): Step 1b, evidence check, naming -> <folder>/loop2. Skipped when done."""
    folder = Path(folder)
    if G55.done(folder, "loop2"):
        log("dev50c loop 2: done before, skipped")
        return
    entmap = B.read_json(G51.Y3 / DEV / "entities.json")
    with PL.use_corpus(RUN, entmap, G51.Y3 / DEV / "a_prompts"):
        info = L2.run_loop2(folder, RUN, backend, enc_1a, gliner_loader, L2.load_config(L2.CONFIG_V47), log=log)
    G55.mark(folder, "loop2", {k: v for k, v in info.items() if k != "cost"})


def pipeline(backend, enc3, vec, enc_1a, gliner_loader, root, log=print):
    """Everything after Step 1a-2 on dev50c into <root>/dev50c/ours (see the module doc)."""
    base = Path(root) / "dev50c"
    ours = base / "ours"
    with extra_set(base / "data", ours):
        names_and_prompts(backend, base / "data" / "y3", log)
        G55.step3(backend, enc3, ours, F.FINAL, [DEV], log)
        loop2_real(backend, enc_1a, gliner_loader, ours / DEV, log)
        G55.post(backend, vec, ours, F.FINAL, log)
        F.step4(backend, ours, DEV, log)
        return F.cost(ours, [DEV])


# ---------------------------------------------------------------- scoring setup (final check)
def register_scoring():
    """step4_inputs.GT_LEVELS['dev50c'] = the G0 gold levels. The scorers of loop 1 / Step 4 take their sets from several tables (handover
    folders, GT_LEVELS); only GT_LEVELS is registered here. Open: the scorer modules that also need handover/dev50c (see the report)."""
    from s1a import step4_inputs as I
    I.GT_LEVELS[DEV] = G0_GT_LEVELS
    return I.GT_LEVELS


def check_gold_matches(raw=None, export=G0_EXPORT):
    """True when the raw run's mention table equals the G0 gold export row for row on (mention_id, dialogue_id, turn, norm_value); reads the sealed
    export, so only at the final check."""
    import pandas as pd
    cols = ["mention_id", "dialogue_id", "turn", "norm_value"]
    a = pd.read_csv(Path(raw or CO.run_dir(RUN)) / "spans" / "mentions.csv", dtype=str, keep_default_na=False, usecols=cols)
    b = pd.read_csv(Path(export) / "spans" / "mentions.csv", dtype=str, keep_default_na=False, usecols=cols)
    return a.equals(b)


def run(a, root):
    """final_v56.py dev50c-corpus | dev50c-1a | dev50c."""
    guard(a.fake, getattr(a, "endpoints", ""))
    if a.command == "dev50c-corpus":
        pool = [__import__("json").loads(x) for x in TEAR_POOL.read_text(encoding="utf-8").splitlines() if x.strip()]
        print(len(build_corpus(pool)), "rows ->", CORPUS)
        return
    if a.command == "dev50c-1a":
        print(step1a())
        return
    if not (CO.run_dir(RUN) / "entities.json").exists():
        raise SystemExit(f"{CO.run_dir(RUN)} is missing: run `final_v56.py dev50c-corpus` and `dev50c-1a` on the laptop first, then pack it (server/pack_final.sh)")
    F.register(Path(root) / "dev50c" / "ours", a.r3, a.r4)
    backend = F.make_backend(a)
    if a.fake:
        from gpu_v46 import FakeEnc, NoGliner
        from s1a import step3_v44 as S3
        enc3, vec, enc_1a, gl = S3.FakeEncoder(), FakeEnc(), FakeEnc(), NoGliner
    else:
        from run import encoder
        from s1a import spans as SP
        from s1a import step3_v44 as S3
        enc_1a = encoder()
        enc3, vec, gl = S3.bge_m3_encoder(device="cpu"), enc_1a, SP.load
    print(pipeline(backend, enc3, vec, enc_1a, gl, Path(root), print))
