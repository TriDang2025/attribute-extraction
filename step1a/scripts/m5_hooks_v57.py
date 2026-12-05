"""wf_v5.7 M5: laptop-only test hooks for `bash server/run_final.sh` (all-parts wave mode on the laptop). Every hook is off when its variable is
unset and is REFUSED when V56_DEV50C_OK=1 (run_final.sh sets it on a server run, i.e. when ENDPOINTS is unset).

- TEAR_ENDPOINTS=<url> [TEAR_MODEL=<lms key>]   run_final.sh: the tear jobs get no --fake and use this endpoint (LM Studio) instead (shell side).
- TEAR_FAKE_SCORER=1   tear_v56 uses tear_v56.FakeScorer instead of the llama-server coherence scorer; needs TEAR_ENDPOINTS.
- TEAR_CAP=<n>         cap on the max_tokens of every TEAR chat answer (tear_template_v57.raw_client_class cap); unset = TEAR unchanged.
- DEV50C_SANDBOX=dev50b   the dev50c part (and tear dev50c) run on the dev50b texts under the dev50c names and code path; the scorer reads dev50b
  gold. Allowed only with fake or an endpoint (laptop). Writes only under <root>/dev50c/sandbox: the repo path results/graph_v22_dev50c (fixed in
  the frozen modules) is a directory junction to <root>/dev50c/sandbox/graph_v22_dev50c while the session runs, and removed after; the bge-m3 cache
  is a copy under the sandbox (s1a.paths.CACHE). A real folder at results/graph_v22_dev50c makes the sandbox refuse.
"""
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

SERVER_ENV = "V56_DEV50C_OK"
SANDBOXES = ("dev50b",)
TEAR_DATA = ROOT.parent / "tear" / "data"
RUN_LINK = ROOT / "results" / "graph_v22_dev50c"       # where the frozen modules look for the dev50c Step 1a-2 run


def on_server():
    return os.environ.get(SERVER_ENV) == "1"


def refuse_on_server(hook):
    if on_server():
        raise SystemExit(f"{hook} is a laptop test hook: refused on a server run ({SERVER_ENV}=1)")


# ---------------------------------------------------------------- TEAR hooks
def tear_hooks(env=None):
    """{"endpoints", "model", "fake_scorer", "cap"} of the TEAR_* variables ("" / False / None when unset). Refused on a server run."""
    env = os.environ if env is None else env
    ep, model = env.get("TEAR_ENDPOINTS", "").strip(), env.get("TEAR_MODEL", "").strip()
    fake, cap = env.get("TEAR_FAKE_SCORER", "") == "1", env.get("TEAR_CAP", "").strip()
    for name, val in (("TEAR_ENDPOINTS", ep), ("TEAR_MODEL", model), ("TEAR_FAKE_SCORER", fake), ("TEAR_CAP", cap)):
        if val:
            refuse_on_server(name)
    if fake and not ep:
        raise SystemExit("TEAR_FAKE_SCORER=1 needs TEAR_ENDPOINTS (laptop test only)")
    if cap and not (cap.isdigit() and int(cap) > 0):
        raise SystemExit(f"TEAR_CAP={cap!r}: a positive integer")
    return {"endpoints": ep, "model": model, "fake_scorer": fake, "cap": int(cap) if cap else None}


# ---------------------------------------------------------------- dev50c sandbox
def sandbox_name():
    """DEV50C_SANDBOX ("dev50b") or None when unset. Refused on a server run."""
    v = os.environ.get("DEV50C_SANDBOX", "").strip()
    if not v:
        return None
    refuse_on_server("DEV50C_SANDBOX")
    if v not in SANDBOXES:
        raise SystemExit(f"DEV50C_SANDBOX={v!r}: one of {SANDBOXES}")
    return v


def check_sandbox(laptop):
    """laptop = a fake model or an endpoint is in use (the script passes fake or endpoints); otherwise refused."""
    if not laptop:
        raise SystemExit("DEV50C_SANDBOX needs FAKE=1 or ENDPOINTS (laptop test)")


def sandbox_dir(root):
    return Path(root) / "dev50c" / "sandbox"


def assert_no_dev50c(*paths):
    """The sandbox never resolves a dev50c data or gold path."""
    bad = [str(p) for p in paths if "dev50c" in str(p).replace("\\", "/").lower()]
    if bad:
        raise SystemExit(f"sandbox refuses dev50c paths: {bad}")


def sandbox_texts(name):
    """tear/data/conversation_<name>.jsonl (id, text, ...): the texts that stand in for dev50c."""
    p = TEAR_DATA / f"conversation_{name}.jsonl"
    assert_no_dev50c(p)
    return p


def sandbox_gold(name):
    """The gold the scorer reads in the sandbox ({"gt_levels", "export"} of dev50b): never results/wf_v50/g0 (dev50c)."""
    from s1a import step4_inputs as I
    g = {"gt_levels": ROOT / I.GT_LEVELS[name], "export": ROOT / "results" / f"graph_v22_{name}"}
    assert_no_dev50c(*g.values())
    return g


def write_corpus(name, dest):
    """{"id","text"} rows of the sandbox texts -> dest (the dev50c corpus file of the sandbox); 50 distinct ids."""
    rows = [json.loads(x) for x in sandbox_texts(name).read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [{"id": r["id"], "text": r["text"]} for r in rows]
    if len(rows) != 50 or len({r["id"] for r in rows}) != 50:
        raise SystemExit(f"sandbox corpus {name}: {len(rows)} rows, expected 50 distinct ids")
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return rows


def _link(link, target):
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def _unlink(link):
    try:
        os.rmdir(link)                                  # a junction / empty dir: removes the link only
    except OSError:
        os.unlink(link)


@contextlib.contextmanager
def sandbox_session(root, name, link=None):
    """Inside the block: results/graph_v22_dev50c is a junction to <root>/dev50c/sandbox/graph_v22_dev50c and s1a.paths.CACHE is a copy of the
    bge-m3 cache under the sandbox; both restored / removed after. Yields SimpleNamespace(dir, corpus). A real (non-link) folder at the link
    path is refused: it may be a real dev50c run. Re-entering with the link already there (same target) reuses it and leaves it."""
    link = Path(link or RUN_LINK)
    box = sandbox_dir(root)
    target, cache = box / "graph_v22_dev50c", box / "cache"
    assert_no_dev50c(sandbox_texts(name))
    target.mkdir(parents=True, exist_ok=True)
    made = False
    if link.exists() or os.path.lexists(link):
        if os.path.realpath(link) != os.path.realpath(target):
            raise SystemExit(f"{link} exists and is not the sandbox link ({target}): refusing, it may be a real dev50c run")
    else:
        _link(link, target)
        made = True
    from s1a import paths
    old_cache = paths.CACHE
    try:
        src = old_cache / "bge-m3.pkl"
        if not (cache / "bge-m3.pkl").exists() and src.exists():
            cache.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, cache / "bge-m3.pkl")
        paths.CACHE = cache
        yield SimpleNamespace(dir=box, corpus=box / "dev50c.jsonl", name=name)
    finally:
        paths.CACHE = old_cache
        if made:
            _unlink(link)
