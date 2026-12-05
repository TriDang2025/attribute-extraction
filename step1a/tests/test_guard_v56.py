"""wf_v5.6 guard policy (scripts/gpu_v51.py): an unguided row is kept, warned about once and counted; stops only above UNGUIDED_MAX_SHARE;
finish_reason "error" always raises; STRICT_GUIDED=1 = v5.5 rule; cost.json carries the unguided counts. No GPU, no LLM."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gpu_v51 as G  # noqa: E402
import gpu_v55 as G55  # noqa: E402
from test_gpu_v51 import StubBackend, write_row  # noqa: E402


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("STRICT_GUIDED", raising=False)
    monkeypatch.setenv("ALLOW_UNGUIDED", "0")               # the old server switch is ignored
    G._WARNED.clear()


def fill(folder, n_ok, n_bad):
    for i in range(n_ok):
        write_row(folder, f"ok{i}")
    for i in range(n_bad):
        write_row(folder, f"bad{i}", guided=False)


def test_unguided_row_is_kept_warned_once_and_counted(tmp_path, capsys):
    fill(tmp_path, 99, 0)
    G.Guarded(StubBackend(guided=False), 100, "t").run(tmp_path, [{"job": "u1"}])     # 1 of 100 rows = 1%
    G.Guarded(StubBackend(guided=False), 100, "t").run(tmp_path, [{"job": "u2"}])     # 2 of 101: still <= 2%
    assert capsys.readouterr().out.count("WARNING") == 1
    c = G.unguided_count(tmp_path)
    assert c["rows"] == 101 and c["unguided"] == 2 and c["share"] == pytest.approx(2 / 101)
    assert G.assert_guided(tmp_path)["unguided"] == 2


def test_over_two_percent_raises(tmp_path):
    fill(tmp_path, 96, 4)                                    # 4%
    with pytest.raises(G.GuidedError):
        G.assert_guided(tmp_path)
    with pytest.raises(G.GuidedError):
        G.Guarded(StubBackend(), 100, "t").run(tmp_path, [{"job": "x"}])


@pytest.mark.parametrize("row", [{"finish_reason": "error"}, {"guided_finish_reason": "error"}])
def test_finish_reason_error_always_raises(tmp_path, row):
    fill(tmp_path, 200, 0)
    with pytest.raises(G.GuidedError):
        G.Guarded(StubBackend(**row), 1000, "t").run(tmp_path, [{"job": "e"}])


def test_strict_guided_raises_on_first_unguided_row(tmp_path, monkeypatch):
    monkeypatch.setenv("STRICT_GUIDED", "1")
    fill(tmp_path, 500, 0)
    with pytest.raises(G.GuidedError):
        G.Guarded(StubBackend(guided=False), 1000, "t").run(tmp_path, [{"job": "u"}])
    with pytest.raises(G.GuidedError):
        G.assert_guided(tmp_path)


def test_cost_json_has_unguided_key(tmp_path):
    write_row(tmp_path / "dev50" / "step3", "a", prompt_tokens=10, output_tokens=2, batch_seconds=1.0, batch_size=2)
    write_row(tmp_path / "dev50" / "step3", "b", guided=False, prompt_tokens=10, output_tokens=2, batch_seconds=1.0, batch_size=2)
    res = G.cost_report(tmp_path, {"dev50": "c_n50"})
    assert "unguided" not in res                            # cost_report callers loop over its stages
    rep = G.unguided_report(tmp_path, {"dev50": "c_n50"})
    assert rep["step3"]["dev50"] == {"rows": 2, "unguided": 1, "share": 0.5}
    assert rep["step4"]["dev50"] == {"rows": 0, "unguided": 0, "share": 0.0}
    json.dumps(rep)
