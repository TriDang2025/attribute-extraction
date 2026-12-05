"""wf_v5.6 K4: TEAR level 3 + attribute recommendation on dev50, dev50b and dev50c, with the same llama-server model as our runs.

Adapter around tear/eval/reproduce.py (not edited): registers the dataset conversation_dev50c (the same held-out rule as dev50 / dev50b:
reproduce._pool drops the set's 50 texts and all 150 eval ids), points reproduce.RESULTS at <root>/tear/results, sends the chat calls to
one llama-server (--base-url <endpoint>/v1) and the coherence scorer to the same server, then runs the chain of the paper per set:
te (TEAR, level 3) -> discover -> coherence -> integrate -> tearstar (TEAR*, the schema plus the accepted recommendations).
Every step resumes (te / discover skip finished texts; coherence / integrate / tearstar skip when their output is complete).
Outputs <root>/tear/results/conversation_<set>/{te_tear_L3_s0, disc_L3_s0, coh_L3_s0, ar_L3_s0, te_tearstar_L3_s0, tearstar_L3_s0}; score with
scripts/d4_tear_v56.py --tear <set>=<te_tearstar_L3_s0.jsonl>.
Inputs it needs per set (tear/data/, not in git; server/pack_final.sh packs them): conversation/{pool.jsonl, levels.json,
embeddings_sfr-embedding-mistral-q4_k_m.json (cached for every pool text: no embedding server is started, a miss fails at once)},
conversation_<set>.jsonl and conversation/previews_<set>.jsonl (BART surrogate previews: laptop, `python -m surrogate.predict`).
Chat goes through OUR Llama-3.1 template on /completions (tear_template_v57.RawChatClient; checked 2026-12-05: the GGUF's embedded template as plain
jinja adds 56 tokens per prompt, llama-server's own handling is not verifiable offline). TEAR_N=<k> limits every set to its first k texts (tiny test).
Model: Llama-3.1-8B Q8_0 of the lab server (TEAR's own sampling: temperature 0.5, top_p 0.5, seed 0).
"""
import functools
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEAR = ROOT.parent / "tear"
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
if str(TEAR) not in sys.path:
    sys.path.append(str(TEAR))

LEVEL, SEED, N = "3", 0, 50
DEAD_EMBEDDING_URL = "http://127.0.0.1:9"          # never answers: an embedding missing from the cache is an error, not a silent call
TEAR_SETS = ("dev50", "dev50b", "dev50c")


class FakeScorer:
    """CoherenceScorer stand-in (laptop tests: tear_tiny_v57, TEAR_FAKE_SCORER): score = md5 of the candidate name mapped to (0, 1). Same score() signature."""

    def __init__(self, **kw):
        pass

    def score(self, dataset, schema, candidates, permutations=10, seed=0):
        return {c: (int(hashlib.md5(c.encode("utf-8")).hexdigest()[:6], 16) + 1) / 0x1000001 for c in candidates}


def register_dev50c(R, sandbox=None):
    """reproduce.DATA / HELD_OUT get conversation_dev50c (same pool and embeddings as `conversation`; its own test file and previews).
    sandbox (DEV50C_SANDBOX, laptop test): the test file and previews of that set (dev50b) stand in under the dev50c name."""
    key = "conversation_dev50c"
    R.DATA[key] = R.DATA["conversation_dev50"]
    if sandbox:
        R.HELD_OUT[key] = dict(R.HELD_OUT[f"conversation_{sandbox}"])
    else:
        R.HELD_OUT[key] = {"test": R.ROOT / "data/conversation_dev50c.jsonl", "previews": R.ROOT / "data/conversation/previews_dev50c.jsonl"}
    return key


def need(R, set_name):
    """Input files of one set that are missing ([] = all there)."""
    key = f"conversation_{set_name}"
    files = [R.DATA[key][1] / n for n in ("pool.jsonl", "levels.json", "embeddings_sfr-embedding-mistral-q4_k_m.json")]
    files += [R.HELD_OUT[key]["test"], R.HELD_OUT[key]["previews"]]
    return [str(p) for p in files if not p.exists()]


def count(path):
    p = Path(path)
    return len([x for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]) if p.exists() else 0


def chain(R, set_name, endpoint, results, n=N, log=print, client_cls=None, scorer_cls=None, stop_after=None, model=None):
    """The five steps for one set through reproduce.main (so its argument parsing, resume rules and file names stay the paper code's).
    client_cls (wf_v5.7 M3): replaces reproduce's OpenAICompatibleClient, e.g. tear_template_v57.raw_client_class(tok) = chat through our own
    Llama-3.1 template on /completions (the llama-server built-in template can differ). scorer_cls replaces the coherence scorer (tests, tiny run).
    model: the model name sent to the server (LM Studio needs its model key; llama-server ignores it).
    stop_after: a step name ("te", "discover", ...) after which the chain returns."""
    import tear_reproduction.coherence as COH
    key = f"conversation_{set_name}"
    R.RESULTS = Path(results)
    common = ["--dataset", key, "--level", LEVEL, "--base-url", endpoint.rstrip("/") + "/v1", "--embedding-url", DEAD_EMBEDDING_URL]
    if model:
        common += ["--model", model]
    out = R.RESULTS / key
    orig, orig_client = COH.CoherenceScorer, getattr(R, "OpenAICompatibleClient", None)
    COH.CoherenceScorer = scorer_cls or functools.partial(orig, base_url=endpoint.rstrip("/"))      # reproduce.cmd_coherence builds CoherenceScorer()
    if client_cls is not None:
        R.OpenAICompatibleClient = client_cls                  # reproduce._client builds it for te / discover / integrate / tearstar
    try:
        log(f"tear {set_name}: te")
        R.main(["te", *common, "--methods", "tear", "--seeds", str(SEED), "--n", str(n)])
        if stop_after == "te":
            return {"stopped_after": "te"}
        log(f"tear {set_name}: discover")
        R.main(["discover", *common, "--seed", str(SEED), "--n", str(n)])
        if stop_after == "discover":
            return {"stopped_after": "discover"}
        if (out / f"coh_L{LEVEL}_s{SEED}.json").exists():
            log(f"tear {set_name}: coherence done before, skipped")
        else:
            log(f"tear {set_name}: coherence")
            R.main(["coherence", *common, "--seed", str(SEED)])
        if (out / f"ar_L{LEVEL}_s{SEED}.json").exists():
            log(f"tear {set_name}: integrate done before, skipped")
        else:
            log(f"tear {set_name}: integrate")
            R.main(["integrate", *common, "--seed", str(SEED)])
        star = out / f"te_tearstar_L{LEVEL}_s{SEED}.jsonl"
        if (out / f"tearstar_L{LEVEL}_s{SEED}.json").exists() and count(star) >= n:
            log(f"tear {set_name}: tearstar done before, skipped")
        else:
            log(f"tear {set_name}: tearstar")
            R.main(["tearstar", *common, "--seed", str(SEED), "--n", str(n)])
    finally:
        COH.CoherenceScorer = orig
        if client_cls is not None:
            R.OpenAICompatibleClient = orig_client
    return {"te_tearstar": str(out / star.name), "rows": count(out / star.name)}


def run(a, sets, root):
    """final_v56.py tear: the chain for each set (a.endpoints = one endpoint per set run; the first is used). --fake: not available here; the
    chain is tested with recorded steps (tests/test_final_v56.py) and a tiny model only on a machine that has one.
    Laptop test hooks (m5_hooks_v57, refused on a server run): TEAR_FAKE_SCORER=1 (FakeScorer), TEAR_CAP=<n> (answer cap), DEV50C_SANDBOX=dev50b
    (dev50c = the dev50b texts and previews)."""
    import eval.reproduce as R
    import gpu_v55 as G55
    import m5_hooks_v57 as HK
    hooks, sb = HK.tear_hooks(), HK.sandbox_name()
    register_dev50c(R, sb)
    if a.fake:
        raise SystemExit("tear has no fake model; test with the laptop LM Studio endpoint (--endpoints http://localhost:1234) on a tiny --n or use the unit tests")
    if "dev50c" in sets:
        if sb:
            HK.check_sandbox(bool(a.endpoints))
        else:
            import dev50c_v56
            dev50c_v56.guard(a.fake, a.endpoints)
    from tear_template_v57 import raw_client_class
    from s1a.openai_v55 import load_tokenizer
    endpoint = a.endpoints.split(",")[0]
    n = int(os.environ.get("TEAR_N", N))
    client_cls = raw_client_class(load_tokenizer(), cap=hooks["cap"])
    scorer_cls = FakeScorer if hooks["fake_scorer"] else None
    for s in sets:
        if s not in TEAR_SETS:
            raise SystemExit(f"tear sets: {TEAR_SETS}")
        miss = need(R, s)
        if miss:
            raise SystemExit(f"tear {s}: missing input files {miss} (server/pack_final.sh, README)")
        folder = Path(root) / "tear" / s
        if G55.done(folder, "tear"):
            print(f"tear {s}: done before, skipped")
            continue
        info = chain(R, s, endpoint, Path(root) / "tear" / "results", n=n, client_cls=client_cls, scorer_cls=scorer_cls, model=a.model)
        if n == N:                                        # a TEAR_N tiny run never marks the part done
            G55.mark(folder, "tear", info)


def dev50c_ids(pool):
    """The 50 ids of dev50c in TEAR's pool, in pool order (step1a split.dev50c: 50 of pool[100:300], seed 0; the same draw as reproduce.eval_pool_ids)."""
    from s1a import split as SP
    return [r["id"] for r in SP.dev50c(list(pool))]


def build_dev50c_input(out=None, zip_path=None, pool_path=None):
    """tear/data/conversation_dev50c.jsonl ({id, text, schema, table}) like data_build/dev50.py does for dev50 / dev50b (its build_rows, checked
    against the pool). REAL dev50c data: run only for the final check; previews_dev50c.jsonl then come from `python -m surrogate.predict` (laptop)."""
    from data_build import dev50 as D
    from data_build import multiwoz as MW
    import json
    import zipfile
    pool = D.read_jsonl(pool_path or D.DEFAULT_POOL)
    ids = dev50c_ids(pool)
    with zipfile.ZipFile(zip_path or D.DEFAULT_ZIP) as z:
        data = json.loads(z.read(MW.DATA_MEMBER).decode("utf-8"))
    rows = D.build_rows(data, ids)
    bad = D.check_against_pool(rows, pool)
    if bad:
        raise SystemExit(f"{len(bad)} rows differ from the pool: {bad[:5]}")
    out = Path(out or D.ROOT / "data" / "conversation_dev50c.jsonl")
    MW.write_jsonl(out, rows)
    return out
