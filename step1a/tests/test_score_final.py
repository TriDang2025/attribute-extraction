"""score_final (wf_v5.7 M6): all final tables on fake-model outputs of final_v56.py (dev50b ours / noex / loop1 / n300, gold-as-TEAR for dev50b),
missing parts give "not run" rows, and the real wf_v55 outputs give back the K2 numbers (skipped if the data is missing)."""
import json
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import d4_tear_v52 as D4  # noqa: E402
import final_v56 as F  # noqa: E402
import score_final as SF  # noqa: E402

DEV = "dev50b"
RES = ROOT / "results"
TABLES = ("ours", "role_table", "tear_vs_ours", "tear_overlap", "ablation", "cost", "n300")


@pytest.fixture(scope="module")
def fake(tmp_path_factory):
    """(final root, score_final output folder): the fake runs of dev50b + n300 + a gold-as-TEAR file, scored."""
    root, out = tmp_path_factory.mktemp("final"), tmp_path_factory.mktemp("score")
    for cmd in ("ours", "loop1", "noex"):
        F.main([cmd, "--sets", DEV, "--fake", "--root", str(root)])
    F.main(["n300", "--fake", "--root", str(root)])
    d = root / "tear" / "results" / f"conversation_{DEV}"
    d.mkdir(parents=True)
    rows = D4.fake_rows(DEV, out)
    (d / SF.tear_file(root, DEV).name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    SF.main(["--root", str(root), "--out", str(out / "tables")])
    return root, out / "tables"


def read(out, name):
    return pd.read_csv(out / f"{name}.csv")


def test_all_tables_written(fake):
    _, out = fake
    for t in TABLES:
        assert (out / f"{t}.csv").exists()
    md = (out / "final_tables.md").read_text(encoding="utf-8")
    assert all(h in md for h in ("## 1. Ours", "## 2. TEAR vs ours", "## 3. Ablations", "## 4. Cost"))


def test_chains_n_of_3_in_every_step4_table(fake):
    _, out = fake
    o = read(out, "ours").set_index("set")
    assert o.loc[DEV, "chains_finished"] == "3/3" and o.loc["dev50", "chains_finished"] == "0/3"
    assert o.loc[DEV, "found_l2_taxi_on"].endswith("/41") and o.loc[DEV, "step4_status"] == "ok"
    ab = read(out, "ablation")
    assert set(ab[ab["row"].isin(SF.PARTS)].query("set == @DEV")["chains_n"]) == {3}
    cost = read(out, "cost")
    assert set(cost[cost["set"] == DEV]["chains_finished"]) == {"3/3"}
    assert read(out, "n300").iloc[0]["chains_finished"] == "3/3"
    md = (out / "final_tables.md").read_text(encoding="utf-8")
    assert "chains_finished" in md and "chains_n" in md


def test_missing_set_and_parts_are_not_run(fake):
    _, out = fake
    o = read(out, "ours").set_index("set")
    assert o.loc["dev50", "step4_status"] == "not run" and o.loc["dev50c", "step4_status"] == "not run"
    ab = read(out, "ablation")
    assert set(ab[ab["set"] == "dev50"]["step4_status"]) == {"not run"}
    t = read(out, "tear_vs_ours").set_index("set")
    assert t.loc["dev50", "tear_on"] == "not run" and t.loc["dev50c", "tear_on"] == "not run"


def test_ablation_deltas_are_consistent(fake):
    _, out = fake
    ab = read(out, "ablation").query("set == @DEV").set_index("row")
    for part in ("noex", "loop1"):
        for k in ("found_on", "found_off", "cols", "wrong", "chains_n", "tables", "table_f1", "grouping_f1", "gt_placed", "pk_b"):
            assert ab.loc[f"{part} minus ours", k] == pytest.approx(ab.loc[part, k] - ab.loc["ours", k], abs=1e-3)
    assert ab.loc["noex", "found_on"] == ab.loc["ours", "found_on"] and ab.loc["loop1", "cols"] == ab.loc["ours", "cols"]


def test_tear_and_overlap(fake):
    _, out = fake
    t = read(out, "tear_vs_ours").set_index("set")
    assert t.loc[DEV, "tear_on"].endswith("/41") and int(t.loc[DEV, "tear_columns"]) == 35
    ov = read(out, "tear_overlap").query("set == @DEV and status == 'ok'").set_index("group")
    kinds = ["both", "ours only", "TEAR only", "neither"]
    assert (ov[kinds].sum(axis=1) == ov["n"]).all()
    assert list(ov.index) == ["all", "inside TEAR's 35", "outside TEAR's 35"]
    assert ov.loc["all", "n"] == ov.loc["inside TEAR's 35", "n"] + ov.loc["outside TEAR's 35", "n"]
    assert all(ov.loc["all", k] == ov.loc["inside TEAR's 35", k] + ov.loc["outside TEAR's 35", k] for k in kinds)
    assert ov.loc["outside TEAR's 35", "TEAR only"] == 0                      # gold-as-TEAR never has a name outside its 35


def test_cost_rows_and_unguided(fake):
    root, out = fake
    c = read(out, "cost").query("part == 'ours' and set == @DEV").set_index("stage")
    cj = json.loads((root / "ours" / DEV / "cost.json").read_text(encoding="utf-8"))
    assert c.loc["step4", "calls"] == cj["step4"][DEV]["calls"] and c.loc["step4", "unguided"] == 0
    assert c.loc["all stages", "calls"] == c[c.index != "all stages"]["calls"].sum()
    assert read(out, "n300").iloc[0]["calls"] > 0


def test_empty_root_gives_not_run_rows(tmp_path):
    SF.main(["--root", str(tmp_path / "nothing"), "--out", str(tmp_path / "out")])
    assert set(read(tmp_path / "out", "ours")["step4_status"]) == {"not run"}
    assert read(tmp_path / "out", "n300").iloc[0]["status"] == "not run"
    assert "not run" in (tmp_path / "out" / "final_tables.md").read_text(encoding="utf-8")


def test_dev50c_adapter(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "dev50c").mkdir(parents=True)
    mod = types.SimpleNamespace(score_dev50c=lambda r: {"found_on": 20, "gold_on": 41, "found_off": 18, "gold_off": 41, "cols": 70, "wrong": 30,
                                                          "chains_n": 3, "table_f1": 0.8, "found_on_set": {"x"}})
    monkeypatch.setitem(sys.modules, "dev50c_score_v57", mod)
    SF.main(["--root", str(root), "--out", str(tmp_path / "out")])
    o = read(tmp_path / "out", "ours").set_index("set")
    assert o.loc["dev50c", "found_l2_taxi_on"] == "20/41" and o.loc["dev50c", "chains_finished"] == "3/3" and o.loc["dev50c", "table_f1"] == 0.8


def test_wf_v55_gives_the_k2_numbers(tmp_path):
    root = RES / "wf_v55"
    if not (root / "s4").exists():
        pytest.skip(f"{root} missing")
    SF.main(["--root", str(root), "--out", str(tmp_path)])
    o = read(tmp_path, "ours")
    got = {r: [o[(o["part"] == r) & (o["set"] == d)].iloc[0]["found_l2_taxi_on"] for d in ("dev50", "dev50b")] for r in ("a", "b", "c")}
    assert got == {"a": ["30/40", "31/41"], "b": ["33/40", "30/41"], "c": ["34/40", "31/41"]}


def test_real_loop2_parts_use_the_span_method(fake):
    """Runs with real loop 2 (final_v56 fake run; needs GLiNER: run with the chunking venv python) are scored by span rule + own loop-2 columns,
    labelled from their own files ("spans" view); the loop-1 ablation keeps its own method; nothing mixes silently (found_method per row)."""
    root, out = fake
    for part in ("ours", "noex"):
        assert SF.has_real_loop2(root / SF.PARTS[part] / DEV / DEV, DEV)
    o = read(out, "ours").set_index("set")
    assert o.loc[DEV, "found_method"] == SF.METHOD_REAL and o.loc[DEV, "step4_l2_view"] == "spans"
    ab = read(out, "ablation").query("set == @DEV").set_index("row")
    assert ab.loc["ours", "found_method"] == ab.loc["noex", "found_method"] == SF.METHOD_REAL
    assert ab.loc["ours", "step4_l2_view"] == ab.loc["noex", "step4_l2_view"] == "spans"
    assert ab.loc["loop1", "found_method"] == SF.METHOD_LOOP1 and not SF.has_real_loop2(root / "ablation" / "loop1" / DEV / DEV, DEV)
    md = (out / "final_tables.md").read_text(encoding="utf-8")
    assert SF.METHOD_REAL in md and SF.METHOD_FROZEN in md


def test_span_found_is_the_dev50c_method_and_feeds_the_overlap(fake):
    root, out = fake
    d = root / "ours" / DEV / DEV
    s = SF.span_scores(d, DEV, out / "work_check")
    ours = read(out, "ours").set_index("set")
    assert f"{len(s[True]['found'])}/" in ours.loc[DEV, "found_l2_taxi_on"] and ours.loc[DEV, "cols"] == s[True]["cols"] and ours.loc[DEV, "wrong"] == s[True]["wrong"]
    ov = read(out, "tear_overlap").query("set == @DEV and group == 'all'").iloc[0]
    assert ov["both"] + ov["ours only"] == len(s[True]["found"])


def test_wf_v55_rows_are_marked_frozen(tmp_path):
    if not (RES / "wf_v55" / "s4").exists():
        pytest.skip("wf_v55 missing")
    SF.main(["--root", str(RES / "wf_v55"), "--out", str(tmp_path)])
    assert set(read(tmp_path, "ours")["found_method"]) == {SF.METHOD_FROZEN}
