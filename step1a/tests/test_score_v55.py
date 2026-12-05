"""score_v55 regression: the v5.1 C3 and the real wf_v5.5 P40 outputs reproduce the numbers of the reports (skipped if the data is missing)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import score_v55 as S  # noqa: E402

RES = ROOT / "results"


def need(path):
    if not (path / "dev50").exists() and not (path / "s4").exists():
        pytest.skip(f"{path} missing")


def found(run_dir, tmp_path):
    s = S.scores(run_dir, tmp_path)
    return [len(s[d, True]["found"]) for d in S.SETS]


def test_c3_reference_layout_and_numbers(tmp_path):
    c3 = RES / "wf_v51" / "c3"
    need(c3)
    assert list(S.find_runs(c3)) == ["c3"]
    assert found(c3, tmp_path) == [35, 37]          # v5.1 scorer, taxi rule on (rule off gives 36 | 32)


def test_wf_v55_p40_runs(tmp_path):
    root = RES / "wf_v55"
    need(root)
    runs = S.find_runs(root)
    assert list(runs) == ["a", "b", "c"]
    assert {r: found(d, tmp_path) for r, d in runs.items()} == {"a": [30, 31], "b": [33, 30], "c": [34, 31]}


def test_cost_without_unguided_key_counts_cache():
    d = RES / "wf_v55" / "s4" / "a"
    need(RES / "wf_v55")
    c = S.cost(d)
    assert c["unguided_src"] == "response cache" and c["calls"] == 899
