"""wf_v5.6 K4: scripts/final_v56.py, tear_v56.py, dev50c_v56.py (fake model, no server, no dev50c data)."""
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import dev50c_v56 as D50C  # noqa: E402
import final_v56 as F  # noqa: E402
import gpu_v51 as G51  # noqa: E402
import gpu_v55 as G55  # noqa: E402
import tear_v56 as T  # noqa: E402
from s1a import examples_v43 as EX  # noqa: E402
from s1a import step3_v43 as S3  # noqa: E402
from s1a import step4_v43 as S4V  # noqa: E402

DEV = "dev50b"
MARK = "Worked example"


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """ours, loop1 and noex on dev50b with the fake model into one scratch root (the second ours call must skip everything)."""
    root = tmp_path_factory.mktemp("v56")
    F.main(["ours", "--sets", DEV, "--fake", "--root", str(root)])
    done = lambda: {p.name: p.stat().st_mtime_ns for p in (root / "ours" / DEV / DEV).glob("DONE_*")}  # noqa: E731
    first = done()
    F.main(["ours", "--sets", DEV, "--fake", "--root", str(root)])
    again = done()
    F.main(["loop1", "--sets", DEV, "--fake", "--root", str(root)])
    F.main(["noex", "--sets", DEV, "--fake", "--root", str(root)])
    return root, first, again


def test_ours_runs_every_stage_and_skips_on_rerun(runs):
    root, first, again = runs
    assert set(first) == {"DONE_step3", "DONE_loop2", "DONE_step4"} and first == again
    assert (root / "ours" / DEV / "DONE_post").exists()
    cost = G55.B.read_json(root / "ours" / DEV / "cost.json")
    assert set(cost) == {"step3", "step4", "rename", "loop2", "max_prompt_tokens", "unguided"} and cost["step4"][DEV]["calls"] > 0
    assert cost["unguided"]["step3"][DEV]["unguided"] == 0 and cost["unguided"]["loop2"][DEV]["unguided"] == 0
    assert cost["loop2"][DEV]["calls"] > 0 and cost["max_prompt_tokens"]["loop2"][DEV] > 0
    assert G55.B.read_json(root / "switches.json") == {"naming_context": True, "name_clash": False}


def test_loop1_has_the_loop1_columns_only(runs):
    root, _, _ = runs
    rel = Path("input") / "a_llama44" / G51.SETS[DEV] / "a.columns.json"
    l1 = G55.B.read_json(root / "ablation" / "loop1" / DEV / DEV / rel)
    full = G55.B.read_json(root / "ours" / DEV / DEV / rel)
    assert 0 < len(l1) <= len(full) and all(c["mention_ids"] for c in l1)
    assert (root / "ablation" / "loop1" / DEV / DEV / "DONE_step4").exists()


def prompts(folder):
    """prompt files of a run folder, without the loop2/ copies (the replayed cached loop-2 answers keep their v4.7 prompts)."""
    return [p for p in Path(folder).rglob("*.txt") if "prompts" in p.parts and "loop2" not in p.parts]


def test_no_examples_removes_worked_examples_everywhere_but_the_replayed_loop2(runs):
    root, _, _ = runs
    ours = [p for p in prompts(root / "ours" / DEV) if MARK in p.read_text(encoding="utf-8")]
    noex = [p for p in prompts(root / "ablation" / "noex" / DEV) if MARK in p.read_text(encoding="utf-8")]
    assert ours and not noex
    assert EX.ENABLED is True


def test_examples_off_switch_leaves_default_prompts_identical():
    blocks = [("R1#0", "block")]
    base = "\n\n".join([S3.INSTRUCTION, S3.EXAMPLES_HEAD + "\n\n" + EX.STEP3_EXAMPLE_1 + "\n\n" + EX.STEP3_EXAMPLE_2,
                        "Entity e: batch 1 of 1 (1 clusters in all). Other entities, for context:\no", "block",
                        'Return ONLY one JSON object, nothing before or after it: one key per cluster id (R1#0) and its name as the '
                        'value, like {"R1#0": "<name>"}.']) + "\n"
    assert S3.render_names("e", 1, 1, 1, ["o"], blocks) == base
    with EX.disabled(False):
        assert S3.render_names("e", 1, 1, 1, ["o"], blocks) == base
    with EX.disabled():
        assert "Worked" not in S3.render_names("e", 1, 1, 1, ["o"], blocks) and S4V._example("Pass 1") == ""
    assert S4V._example("Pass 1").startswith("\n" + MARK) and EX.ENABLED


def test_frozen_step3_prompts_unchanged_by_the_switch():
    res = G51.regression_check(tempfile.mkdtemp(), sets={DEV: G51.SETS[DEV]})
    assert res[DEV]["equal"] > 0


def test_only_sets_restores_the_shared_dict():
    before = dict(G51.SETS)
    with F.only_sets("dev50", extra={"devx": "rx"}) as s:
        assert s is G55.SETS is G51.G50.SETS and dict(s) == {"dev50": before["dev50"], "devx": "rx"}
    assert dict(G51.SETS) == before


def test_register_refuses_other_switches(tmp_path):
    F.register(tmp_path, False, True)
    assert G55.RUNS[F.FINAL] == {"naming_context": True, "name_clash": False}
    with pytest.raises(SystemExit):
        F.register(tmp_path, True, True)


def test_part_dispatch(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(F, "pipeline", lambda *a, **k: seen.append("ours"))
    monkeypatch.setattr(F, "noex", lambda *a, **k: seen.append("noex"))
    monkeypatch.setattr(F, "loop1", lambda *a, **k: seen.append("loop1"))
    monkeypatch.setattr(F, "n300", lambda *a, **k: seen.append("n300") or {})
    monkeypatch.setattr(T, "run", lambda *a, **k: seen.append("tear"))
    monkeypatch.setattr(D50C, "run", lambda *a, **k: seen.append("dev50c"))
    for c in ("ours", "noex", "loop1", "n300", "tear", "dev50c"):
        F.main([c, "--sets", "dev50b", "--fake", "--root", str(tmp_path)])
    assert seen == ["ours", "noex", "loop1", "n300", "tear", "dev50c"]
    with pytest.raises(SystemExit):
        F.main(["ours", "--sets", "dev50c", "--fake", "--root", str(tmp_path)])


def test_run_final_script_rejects_unknown_part():
    r = subprocess.run(["bash", str(ROOT.parent / "server" / "run_final.sh"), "--part", "nope"], capture_output=True, text=True)
    assert r.returncode == 2


def test_dev50c_guard(monkeypatch):
    D50C.guard(True)
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(SystemExit):                         # the laptop
        D50C.guard(False, "http://127.0.0.1:8080")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("V56_DEV50C_OK", raising=False)
    with pytest.raises(SystemExit):                         # no confirmation
        D50C.guard(False, "http://127.0.0.1:8080")
    monkeypatch.setenv("V56_DEV50C_OK", "1")
    with pytest.raises(SystemExit):                         # LM Studio port
        D50C.guard(False, "http://localhost:1234")
    D50C.guard(False, "http://127.0.0.1:8080")


def test_dev50c_corpus_and_tear_ids_are_the_same_50(tmp_path):
    import eval.reproduce as R
    pool = [{"id": f"P{i}", "text": f"User: t{i}"} for i in range(300)]
    rows = D50C.build_corpus(pool, tmp_path / "c.jsonl")
    ids = {r["id"] for r in rows}
    assert len(ids) == 50 and ids == set(T.dev50c_ids(pool)) and ids <= R.eval_pool_ids(pool) and all("table" not in r for r in rows)


def test_tear_chain_order_and_skips(tmp_path):
    calls = []
    out = tmp_path / "conversation_dev50"
    R = SimpleNamespace(RESULTS=None)
    files = {"coherence": "coh_L3_s0.json", "integrate": "ar_L3_s0.json", "tearstar": "tearstar_L3_s0.json"}

    def main(argv):
        calls.append(argv[0])
        out.mkdir(parents=True, exist_ok=True)
        if argv[0] in files:
            (out / files[argv[0]]).write_text("{}")
        if argv[0] == "tearstar":
            (out / "te_tearstar_L3_s0.jsonl").write_text('{"id": "a"}\n' * 2)
    R.main = main
    info = T.chain(R, "dev50", "http://127.0.0.1:8080", tmp_path, n=2, log=lambda *_: None)
    assert calls == ["te", "discover", "coherence", "integrate", "tearstar"] and info["rows"] == 2 and R.RESULTS == tmp_path
    calls.clear()
    T.chain(R, "dev50", "http://127.0.0.1:8080", tmp_path, n=2, log=lambda *_: None)
    assert calls == ["te", "discover"]                      # te / discover resume by themselves; the rest is done
    import tear_reproduction.coherence as COH
    assert COH.CoherenceScorer.__name__ == "CoherenceScorer"   # the endpoint patch is undone


def test_tear_registers_dev50c_as_held_out():
    import eval.reproduce as R
    key = T.register_dev50c(R)
    assert key in R.DATA and key in R.HELD_OUT and R.HELD_OUT[key]["test"].name == "conversation_dev50c.jsonl"
    want = [R.HELD_OUT[key]["test"], R.HELD_OUT[key]["previews"]]   # wf_v5.7 M3 built them on the laptop: need() lists exactly the missing ones
    got = T.need(R, "dev50c")
    assert all((str(p) in got) != p.exists() for p in want)
