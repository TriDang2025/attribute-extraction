"""wf_v5.2 D6 driver (scripts/gpu_v52.py): GPU comparison, seed copy, switches off. No GPU, no LLM."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gpu_v52 as D  # noqa: E402


def test_gpu_status():
    assert D.gpu_status("NVIDIA A100-SXM4-40GB") == "unknown"          # the v5.1 run did not record its GPU
    assert D.gpu_status("NVIDIA A100-SXM4-40GB", known="NVIDIA A100-SXM4-40GB ") == "same"
    assert D.gpu_status("NVIDIA A100-SXM4-80GB", known="NVIDIA A100-SXM4-40GB") == "different"


def test_off_switches_are_all_off_and_cover_r5_switches():
    assert D.OFF_SWITCHES == {"naming_context": False, "name_clash": False}


def test_seed_rerun_copies_only_the_read_files_and_never_writes_src(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    for rel in D.SEED_FILES:
        p = src / "d" / "step3" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(rel, encoding="utf-8")
    for f in ("entities.json", "entity_names.json"):
        (src / "d" / f).write_text(f, encoding="utf-8")
    before = sorted(p.relative_to(src) for p in src.rglob("*"))
    out = D.seed_rerun(src, dst, sets={"d": "run"})
    assert len(out) == len(D.SEED_FILES) + 2 and (dst / "d" / "step3" / "columns.json").read_text(encoding="utf-8") == "columns.json"
    assert sorted(p.relative_to(src) for p in src.rglob("*")) == before


def test_seed_rerun_fails_fast_on_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        D.seed_rerun(tmp_path / "none", tmp_path / "dst", sets={"d": "run"})


def test_new_folders_are_not_the_r5_folder():
    for p in (D.OFF, D.ON_CTRL, D.RE):
        assert D.G.R5 not in (p, *p.parents)
