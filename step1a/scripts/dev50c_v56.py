"""wf_v5.6 K4 / wf_v5.7 M2: dev50c, the sealed final-check set (SPLITS.md), run once with the frozen pipeline and no gold, all on the lab server.

final_v56.py dev50c (part `dev50c` of run_final.sh; refused on the laptop, V56_DEV50C_OK=1 set by the script) does everything:
  corpus      data/wf_v56_corpora/dev50c.jsonl = {"id","text"} of split.dev50c from TEAR's pool (tear/data/conversation/pool.jsonl; only id and text are read)
  Step 1a-2   results/graph_v22_dev50c (corpus_v45.step1a: Chroma chunks, GLiNER spans, bge-m3, all on CPU) with k from the eigengap rule
              (kselect_v57; k_select.json beside the run); skipped when entities.json exists
  names + prompts  entity names by the LLM (entity_names_v46.names_for_run) and the frozen A prompts (pipeline_v45.build_prompts) -> dev50c/data/y3/dev50c
  Step 3 (R4 on, R3 off) -> loop 2 for real (loop2_v57.stage) -> rename + fixes F1-F4 (gpu_v55.post) -> Step 4 ARMg seeds 0-2, all in
  dev50c/ours/dev50c (+ cost.json).
dev50 / dev50b read their loop-1 files from results/wf_v46/y3; dev50c has none, so the Y3 constant of gpu_v48/50/51 points at dev50c/data/y3 while it runs
(extra_set; LOOP1 = loop2_v57.loop1_at). Scoring: dev50c_score_v57.score_dev50c(root) (the only reader of the gold).
"""
import contextlib
import json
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
import kselect_v57 as KS  # noqa: E402
import replay_v48 as R48  # noqa: E402
import loop2_v57 as L57  # noqa: E402
import m5_hooks_v57 as HK  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import corpus_v45 as CO  # noqa: E402
from s1a import entity_names_v46 as EN  # noqa: E402
from s1a import pipeline_v45 as PL  # noqa: E402

DEV = RUN = "dev50c"                                   # set name = run name: results/graph_v22_dev50c holds the raw Step 1a-2 run
TEAR_POOL = ROOT.parent / "tear" / "data" / "conversation" / "pool.jsonl"
CORPUS = ROOT / "data" / "wf_v56_corpora" / "dev50c.jsonl"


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
    Path(out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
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
    """dev50c is a set of the stage functions: SETS gets it (alone), Y3 of gpu_v48 / 50 / 51 points at dev50c's own files, LOOP1 at loop1_root."""
    mods = (G48, G50, G51)
    old = [(m, m.Y3) for m in mods]
    for m in mods:
        m.Y3 = Path(data_root) / "y3"
    R48.RUN_OF[DEV] = RUN                              # replay_v48's own dev -> run table
    try:
        with F.only_sets(extra={DEV: RUN}) as sets, L57.loop1_at(loop1_root):
            yield sets
    finally:
        R48.RUN_OF.pop(DEV, None)
        for m, v in old:
            m.Y3 = v


def pipeline(backend, tl, root, log=print):
    """Everything after Step 1a-2 on dev50c into <root>/dev50c/ours (see the module doc). tl = loop2_v57.Tools."""
    base = Path(root) / "dev50c"
    ours = base / "ours"
    with extra_set(base / "data", ours):
        names_and_prompts(backend, base / "data" / "y3", log)
        G55.step3(backend, tl.enc3, ours, F.FINAL, [DEV], log)
        L57.stage(backend, tl, ours, DEV, log)
        G55.post(backend, tl.vec, ours, F.FINAL, log)
        F.step4(backend, ours, DEV, log)
        return F.cost(ours, [DEV])


# ---------------------------------------------------------------- server: corpus + Step 1a-2
def inputs_there():
    return (CO.run_dir(RUN) / "entities.json").exists()


def prepare(enc_1a, log=print, pool=TEAR_POOL, corpus=CORPUS):
    """Corpus (if missing) and Step 1a-2 with the eigengap k (if entities.json is missing) -> results/graph_v22_dev50c, k_select.json beside it."""
    if inputs_there():
        log("dev50c Step 1a-2: done before, skipped")
        return
    if not Path(corpus).exists():
        rows = [json.loads(x) for x in Path(pool).read_text(encoding="utf-8").splitlines() if x.strip()]
        log(f"dev50c corpus: {len(build_corpus(rows, corpus))} rows -> {corpus}")
    with KS.eigengap_k(log=log) as rec:
        info = step1a(corpus, enc_1a, log)
    B.write_json(CO.run_dir(RUN) / "k_select.json", rec)
    return info


def run(a, root):
    """final_v56.py dev50c-corpus | dev50c-1a | dev50c. DEV50C_SANDBOX=dev50b (m5_hooks_v57; laptop test only): the same code path on the dev50b
    texts, everything under <root>/dev50c/sandbox; no dev50c data is read and the guard is not needed."""
    sb = HK.sandbox_name()
    if sb is None:
        return _run(a, root, None)
    HK.check_sandbox(a.fake or bool(getattr(a, "endpoints", "")))
    with HK.sandbox_session(root, sb) as box:
        HK.write_corpus(sb, box.corpus)
        return _run(a, root, box)


def _run(a, root, box):
    corpus = box.corpus if box else CORPUS
    if box is None:
        guard(a.fake and inputs_there(), getattr(a, "endpoints", ""))
    if a.command == "dev50c-corpus":
        if box:
            print(len(HK.write_corpus(box.name, corpus)), "rows ->", corpus)
            return
        rows = [json.loads(x) for x in TEAR_POOL.read_text(encoding="utf-8").splitlines() if x.strip()]
        print(len(build_corpus(rows)), "rows ->", CORPUS)
        return
    tl = L57.tools(a.fake)
    if a.command == "dev50c-1a":
        from run import encoder
        print(prepare(tl.enc_1a if not a.fake else encoder(), corpus=corpus))
        return
    if not inputs_there():
        from run import encoder
        prepare(encoder() if a.fake else tl.enc_1a, corpus=corpus)        # Step 1a-2 is always real (CPU), also with the fake LLM
    F.register(Path(root) / "dev50c" / "ours", a.r3, a.r4)
    print(pipeline(F.make_backend(a), tl, Path(root), print))
