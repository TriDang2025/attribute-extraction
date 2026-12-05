"""wf_v5.7 M5: laptop test hooks of run_final.sh (TEAR_ENDPOINTS / TEAR_MODEL / TEAR_FAKE_SCORER / TEAR_CAP / DEV50C_SANDBOX): refused on a
server-like env (V56_DEV50C_OK=1), no change when unset, the sandbox never resolves a dev50c data or gold path. No model, no server."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import dev50c_score_v57 as SC  # noqa: E402
import dev50c_v56 as D50C  # noqa: E402
import m5_hooks_v57 as HK  # noqa: E402
import tear_v56 as T  # noqa: E402

HOOK_VARS = ("TEAR_ENDPOINTS", "TEAR_MODEL", "TEAR_FAKE_SCORER", "TEAR_CAP", "DEV50C_SANDBOX", "V56_DEV50C_OK", "TEAR_N")
RUN_FINAL = ROOT.parent / "server" / "run_final.sh"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for v in HOOK_VARS:
        monkeypatch.delenv(v, raising=False)


def test_unset_changes_nothing():
    assert HK.tear_hooks() == {"endpoints": "", "model": "", "fake_scorer": False, "cap": None}
    assert HK.sandbox_name() is None


@pytest.mark.parametrize("var,val", [("TEAR_ENDPOINTS", "http://localhost:1234"), ("TEAR_MODEL", "m"), ("TEAR_FAKE_SCORER", "1"), ("TEAR_CAP", "64")])
def test_tear_hooks_refused_on_a_server_run(monkeypatch, var, val):
    monkeypatch.setenv("V56_DEV50C_OK", "1")
    monkeypatch.setenv(var, val)
    with pytest.raises(SystemExit):
        HK.tear_hooks()


def test_tear_hooks_values_and_fake_scorer_needs_endpoint(monkeypatch):
    monkeypatch.setenv("TEAR_FAKE_SCORER", "1")
    with pytest.raises(SystemExit):
        HK.tear_hooks()
    monkeypatch.setenv("TEAR_ENDPOINTS", "http://localhost:1234")
    monkeypatch.setenv("TEAR_MODEL", "m")
    monkeypatch.setenv("TEAR_CAP", "128")
    assert HK.tear_hooks() == {"endpoints": "http://localhost:1234", "model": "m", "fake_scorer": True, "cap": 128}
    monkeypatch.setenv("TEAR_CAP", "0")
    with pytest.raises(SystemExit):
        HK.tear_hooks()


def test_sandbox_refusals(monkeypatch, tmp_path):
    monkeypatch.setenv("DEV50C_SANDBOX", "dev50c")
    with pytest.raises(SystemExit):                         # only dev50b
        HK.sandbox_name()
    monkeypatch.setenv("DEV50C_SANDBOX", "dev50b")
    assert HK.sandbox_name() == "dev50b"
    with pytest.raises(SystemExit):                         # neither fake nor endpoint
        HK.check_sandbox(False)
    HK.check_sandbox(True)
    monkeypatch.setenv("V56_DEV50C_OK", "1")
    with pytest.raises(SystemExit):                         # server run
        HK.sandbox_name()
    a = SimpleNamespace(command="dev50c", fake=True, endpoints="fake://local")
    for fn in (lambda: D50C.run(a, tmp_path), lambda: SC.score_dev50c(tmp_path)):
        with pytest.raises(SystemExit):
            fn()


def test_tear_run_passes_cap_and_fake_scorer_only_when_set(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(T, "chain", lambda R, s, ep, res, **kw: seen.append((s, ep, kw)) or {"rows": 1})
    monkeypatch.setattr(T, "need", lambda R, s: [])
    a = SimpleNamespace(fake=False, endpoints="http://localhost:1234", model="mm")
    monkeypatch.setenv("TEAR_N", "1")
    T.run(a, ["dev50"], tmp_path)
    kw = seen[-1][2]
    assert kw["scorer_cls"] is None and kw["client_cls"].cap is None and kw["model"] == "mm"
    monkeypatch.setenv("TEAR_ENDPOINTS", "http://localhost:1234")
    monkeypatch.setenv("TEAR_FAKE_SCORER", "1")
    monkeypatch.setenv("TEAR_CAP", "256")
    T.run(a, ["dev50"], tmp_path)
    kw = seen[-1][2]
    assert kw["scorer_cls"] is T.FakeScorer and kw["client_cls"].cap == 256
    assert not (tmp_path / "tear" / "dev50" / "DONE_tear").exists()          # TEAR_N != 50 never marks the part done


def test_tear_dev50c_sandbox_uses_dev50b_files_and_skips_the_guard(monkeypatch, tmp_path):
    import eval.reproduce as R
    key = T.register_dev50c(R, "dev50b")
    assert R.HELD_OUT[key] == R.HELD_OUT["conversation_dev50b"]
    HK.assert_no_dev50c(*R.HELD_OUT[key].values())
    T.register_dev50c(R)
    assert R.HELD_OUT[key]["test"].name == "conversation_dev50c.jsonl"       # unset: unchanged
    seen = []
    monkeypatch.setattr(T, "chain", lambda R_, s, ep, res, **kw: seen.append(s) or {"rows": 1})
    monkeypatch.setattr(T, "need", lambda R_, s: [])
    monkeypatch.setenv("TEAR_N", "1")
    a = SimpleNamespace(fake=False, endpoints="http://localhost:1234", model="mm")
    with pytest.raises(SystemExit):                                          # no sandbox: LM Studio refused for dev50c
        T.run(a, ["dev50c"], tmp_path)
    monkeypatch.setenv("DEV50C_SANDBOX", "dev50b")
    T.run(a, ["dev50c"], tmp_path)
    assert seen == ["dev50c"] and R.HELD_OUT[key] == R.HELD_OUT["conversation_dev50b"]
    T.register_dev50c(R)


def test_sandbox_never_resolves_a_dev50c_path():
    g = HK.sandbox_gold("dev50b")
    paths = [HK.sandbox_texts("dev50b"), *g.values()]
    assert all("dev50c" not in str(p).lower() and "g0" not in Path(p).parts for p in paths)
    with pytest.raises(SystemExit):
        HK.assert_no_dev50c(SC.GOLD["gt_levels"], SC.GOLD["export"])
    with pytest.raises(SystemExit):
        HK.assert_no_dev50c(D50C.CORPUS)


def test_scorer_in_sandbox_refuses_dev50c_gold_and_defaults_to_dev50b(monkeypatch, tmp_path):
    monkeypatch.setenv("DEV50C_SANDBOX", "dev50b")
    with pytest.raises(SystemExit):
        with SC.registered(tmp_path, tmp_path, gold=SC.GOLD):
            pass
    seen = []
    monkeypatch.setattr(SC, "aligned_gt_levels", lambda run, gold_m, gt, out: seen.append((gold_m, gt)) or (_ for _ in ()).throw(RuntimeError("stop")))
    with pytest.raises(RuntimeError):
        with SC.registered(tmp_path, tmp_path):
            pass
    assert "graph_v22_dev50b" in str(seen[0][0]) and "dev50c" not in str(seen[0]).lower()


def test_sandbox_corpus_is_the_dev50b_texts(tmp_path):
    if not HK.sandbox_texts("dev50b").exists():
        pytest.skip("tear/data/conversation_dev50b.jsonl is not on this machine")
    rows = HK.write_corpus("dev50b", tmp_path / "c.jsonl")
    import json
    assert len(rows) == 50 and all(set(json.loads(x)) == {"id", "text"} for x in (tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines())


def test_sandbox_session_links_inside_root_and_restores(tmp_path):
    from s1a import paths
    cache = paths.CACHE
    link = tmp_path / "results" / "graph_v22_dev50c"
    link.parent.mkdir()
    root = tmp_path / "out"
    with HK.sandbox_session(root, "dev50b", link=link) as box:
        assert box.dir == root / "dev50c" / "sandbox" and paths.CACHE == box.dir / "cache"
        (link / "marker.txt").write_text("x")
        assert (box.dir / "graph_v22_dev50c" / "marker.txt").exists()        # a write through the link lands under the root
        with HK.sandbox_session(root, "dev50b", link=link):                  # re-entering reuses the link and leaves it
            pass
        assert link.exists()
    assert not os.path.lexists(link) and paths.CACHE == cache
    assert (root / "dev50c" / "sandbox" / "graph_v22_dev50c" / "marker.txt").exists()   # the data stays under the root


def test_sandbox_session_refuses_a_real_folder(tmp_path):
    link = tmp_path / "graph_v22_dev50c"
    link.mkdir()
    (link / "entities.json").write_text("{}")
    with pytest.raises(SystemExit):
        with HK.sandbox_session(tmp_path / "out", "dev50b", link=link):
            pass
    assert (link / "entities.json").exists()


def _stub_python(tmp_path):
    stub = tmp_path / "pystub.sh"
    stub.write_text('#!/usr/bin/env bash\necho "$@" >> "$STUB_ARGS"\n', encoding="utf-8", newline="\n")
    return stub


def _run_final(tmp_path, extra_env, *args):
    base = {k: v for k, v in os.environ.items() if k not in HOOK_VARS}
    env = {**base, "OUT": (tmp_path / "out").as_posix(), "PY": _stub_python(tmp_path).as_posix(), "STUB_ARGS": (tmp_path / "args.txt").as_posix(), **extra_env}
    return subprocess.run(["bash", str(RUN_FINAL), *args], capture_output=True, text=True, env=env)


def test_run_final_refuses_hooks_on_a_server_run(tmp_path):
    for var in ("TEAR_ENDPOINTS", "TEAR_MODEL", "TEAR_FAKE_SCORER", "TEAR_CAP", "DEV50C_SANDBOX"):
        r = _run_final(tmp_path, {var: "dev50b" if var == "DEV50C_SANDBOX" else "1"}, "--part", "tear")   # no FAKE, no ENDPOINTS = server
        assert r.returncode == 2 and "refused on a server run" in r.stdout, (var, r.stdout, r.stderr)
    assert not (tmp_path / "args.txt").exists()


def test_run_final_tear_jobs_use_tear_endpoint_only_when_set(tmp_path):
    r = _run_final(tmp_path, {"FAKE": "1"}, "--part", "tear")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = (tmp_path / "args.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and all("--fake" in x and "fake://local" in x and "--model" not in x for x in lines)      # unset: as before
    (tmp_path / "args.txt").unlink()
    r = _run_final(tmp_path, {"FAKE": "1", "TEAR_ENDPOINTS": "http://localhost:1234", "TEAR_MODEL": "lms-key"}, "--part", "tear")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = (tmp_path / "args.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and all("--fake" not in x and "--endpoints http://localhost:1234" in x and "--model lms-key" in x for x in lines)
    (tmp_path / "args.txt").unlink()
    r = _run_final(tmp_path, {"FAKE": "1", "TEAR_ENDPOINTS": "http://localhost:1234"}, "--part", "ours")      # other parts keep --fake
    assert r.returncode == 0 and all("--fake" in x and "fake://local" in x for x in (tmp_path / "args.txt").read_text(encoding="utf-8").splitlines())


def test_tear_run_through_a_recorded_reproduce_main(monkeypatch, tmp_path):
    """T.run -> T.chain -> (recorded) reproduce.main: the endpoint, model, answer cap and fake scorer reach the steps; the chain order is unchanged."""
    import eval.reproduce as R
    import tear_reproduction.coherence as COH
    calls, seen = [], {}
    out = tmp_path / "tear" / "results" / "conversation_dev50c"
    files = {"coherence": "coh_L3_s0.json", "integrate": "ar_L3_s0.json", "tearstar": "tearstar_L3_s0.json"}

    def main(argv):
        calls.append(argv[0])
        seen.update(client=R.OpenAICompatibleClient, scorer=COH.CoherenceScorer, argv=argv)
        out.mkdir(parents=True, exist_ok=True)
        if argv[0] in files:
            (out / files[argv[0]]).write_text("{}")
        if argv[0] == "tearstar":
            (out / "te_tearstar_L3_s0.jsonl").write_text('{"id": "a"}\n')
    monkeypatch.setattr(R, "main", main)
    monkeypatch.setattr(T, "need", lambda R_, s: [])
    for k, v in (("TEAR_N", "1"), ("TEAR_ENDPOINTS", "http://localhost:1234"), ("TEAR_MODEL", "lms-key"), ("TEAR_FAKE_SCORER", "1"),
                 ("TEAR_CAP", "512"), ("DEV50C_SANDBOX", "dev50b")):
        monkeypatch.setenv(k, v)
    a = SimpleNamespace(fake=False, endpoints="http://localhost:1234", model="lms-key")
    T.run(a, ["dev50c"], tmp_path)
    assert calls == ["te", "discover", "coherence", "integrate", "tearstar"]
    assert seen["client"].__name__ == "RawChatClientTok" and seen["client"].cap == 512 and seen["scorer"] is T.FakeScorer
    assert seen["argv"][seen["argv"].index("--base-url") + 1] == "http://localhost:1234/v1" and "lms-key" in seen["argv"]
    assert not (tmp_path / "tear" / "dev50c" / "DONE_tear").exists()
