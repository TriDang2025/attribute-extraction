"""wf_v5.7 M1 / M2: eigengap k, gold alignment, loop-2 stage plumbing, and "no pipeline step opens the gold" (fake model, no server)."""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import dev50c_score_v57 as SC  # noqa: E402
import dev50c_v56 as D50C  # noqa: E402
import final_v56 as F  # noqa: E402
import gpu_v48 as G48  # noqa: E402
import gpu_v51 as G51  # noqa: E402
import kselect_v57 as KS  # noqa: E402
import loop2_v57 as L57  # noqa: E402

GOLD_PATTERNS = ("wf_v50/g0", "gt_levels", "gold_attrs", "gold_values", "/gold/")
PIPELINE_MODULES = ("final_v56", "dev50c_v56", "loop2_v57", "kselect_v57")


def test_eigengap_picks_the_number_of_blobs():
    rng = np.random.default_rng(0)
    centres = np.eye(8)[:4]
    x = np.vstack([c + 0.05 * rng.standard_normal((30, 8)) for c in centres])
    k, gaps = KS.pick(x / np.linalg.norm(x, axis=1, keepdims=True))
    assert k == 4 and set(gaps) == {3, 4, 5, 6, 7, 8}


def test_eigengap_patch_changes_k_only_inside_the_block():
    import relabel as RL
    orig = RL.segment_clusters
    with KS.eigengap_k(log=lambda *_: None) as rec:
        assert RL.segment_clusters is not orig
    assert RL.segment_clusters is orig and rec == []


def test_aligned_gt_levels_identity_and_remap(tmp_path):
    cols = ["mention_id", "dialogue_id", "char_start", "char_end"]
    gold = pd.DataFrame([["1", "D", "0", "5"], ["2", "D", "6", "9"]], columns=cols)
    gt = pd.DataFrame({"mention_id": ["1", "2"], "ent_L2": ["hotel", "train"], "gt_L2": ["Hotel name", "Train id"]})
    for n, d in (("g.csv", gold), ("gt.csv", gt)):
        d.to_csv(tmp_path / n, index=False)
    same = tmp_path / "r_same.csv"
    gold.to_csv(same, index=False)
    assert SC.aligned_gt_levels(same, tmp_path / "g.csv", tmp_path / "gt.csv", tmp_path / "o.csv") == tmp_path / "gt.csv"
    run = pd.DataFrame([["10", "D", "6", "9"], ["11", "D", "0", "5"], ["12", "D", "20", "25"]], columns=cols)
    run.to_csv(tmp_path / "r.csv", index=False)
    out = pd.read_csv(SC.aligned_gt_levels(tmp_path / "r.csv", tmp_path / "g.csv", tmp_path / "gt.csv", tmp_path / "o.csv"), dtype=str, keep_default_na=False)
    assert out.set_index("mention_id")["gt_L2"].to_dict() == {"10": "Train id", "11": "Hotel name", "12": ""}


def test_pipeline_sources_do_not_name_the_gold():
    for m in PIPELINE_MODULES:
        src = (ROOT / "scripts" / f"{m}.py").read_text(encoding="utf-8")
        code = re.sub(r'"""[\s\S]*?"""', "", src)
        assert not [p for p in GOLD_PATTERNS if p in code], (m, [p for p in GOLD_PATTERNS if p in code])


@pytest.fixture(scope="module")
def opened(tmp_path_factory):
    """Paths opened for reading during a fake `ours` run (audit hook), plus the root."""
    seen = []

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, Path)) and (len(args) < 2 or "r" in str(args[1]) or args[1] is None):
            seen.append(str(args[0]))
    sys.addaudithook(lambda e, a: hook(e, a) if RECORD[0] else None)
    root = tmp_path_factory.mktemp("v57")
    RECORD[0] = True
    try:
        F.main(["ours", "--sets", "dev50b", "--fake", "--root", str(root)])
    finally:
        RECORD[0] = False
    return root, seen


RECORD = [False]


def test_ours_run_opens_no_gold_file(opened):
    _, seen = opened
    assert len(seen) > 100
    assert not [p for p in seen if "wf_v50/g0" in p.replace("\\", "/")]   # the dev50c gold folder (dev50 / dev50b gold files are read by the old stages)


def test_loop2_is_real_in_ours(opened):
    root, _ = opened
    l2 = root / "ours" / "dev50b" / "dev50b" / "loop2"
    assert (l2 / "step1b" / "review.json").exists() and (l2 / "columns_l2.json").exists() and (l2 / "cost.json").exists()
    assert (root / "ours" / "dev50b" / "rename" / "w2" / "dev50b" / "columns_l2.json").exists()   # F1-F4 replay on the real loop-2 files


def test_loop1_at_and_scorer_inputs_restore_constants(tmp_path):
    before = (G48.LOOP1, G51.LOOP1, G48.W2)
    with L57.loop1_at(tmp_path):
        assert G48.LOOP1 == G51.LOOP1 == tmp_path
    with L57.scorer_inputs(tmp_path / "x" / "dev50b"):
        assert G48.LOOP1 == tmp_path / "x" and G48.W2 == tmp_path / "x" / "rename" / "w2"
    assert (G48.LOOP1, G51.LOOP1, G48.W2) == before


def test_dev50c_pipeline_signature_and_guard():
    D50C.guard(True)
    assert callable(D50C.prepare) and callable(SC.score_dev50c)
