"""wf_v5.2 D6 GPU job (diary Nov 29), called by the notebook colab/S1A_wf52_colab.ipynb (one session, model loaded once). Laptop: --fake.

Glue only; every stage is gpu_v51 (which uses gpu_v50 / gpu_v48), with the same Guarded backend (MAX_CALLS per stage, no unguided row).
 1. guided smoke test: gpu_v51.smoke_test.
 2. GPU record: name + memory -> results/wf_v52/gpu/gpu.json, compared with the GPU of the v5.1 R5 run (R5_GPU, not recorded in the repo: unknown).
 3. Step 3 with R3 + R4 OFF (= the v5.0 Step 3 prompts, regression_check) -> results/wf_v52/gpu/off/<set>/step3. Optional: the R5 setting (R3 + R4 on)
    again on this GPU -> gpu/on_ctrl/<set>/step3 (only to tell GPU noise from the switch effect when the GPU differs).
 4. The cells 11-14 of the v5.1 notebook on the existing R5 Step 3 output (results/wf_v51/r5/<set>/step3, never written): the few files they read are
    copied (seed_rerun) into gpu/r5re/<set>/, then rename + column clash -> r5re/rename/{<set>,run/<set>}, loop 2 replay -> r5re/rename/w2/<set> and
    r5re/<set>/input, Step 4 ARMg seeds 0-2 -> r5re/<set>/step4_ARMg. The v5.1 code writes under its <root>, so the root is the only thing that changes.
"""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import gpu_v51 as G  # noqa: E402
from s1a import step3_v44 as S3  # noqa: E402

GPU = ROOT / "results" / "wf_v52" / "gpu"
OFF, ON_CTRL, RE = GPU / "off", GPU / "on_ctrl", GPU / "r5re"
OFF_SWITCHES = {k: False for k in G.SWITCHES}        # R3 + R4 off = the v5.0 Step 3 prompts
R5_GPU = None                                        # GPU name of the v5.1 R5 run: not in model_load.json / settings (never written); None = unknown
SEED_FILES = ("scores/final_columns.json", "columns.json", "config_used.json")   # of <set>/step3: all that rename / loop 2 / Step 4 read from it


def gpu_status(name, known=R5_GPU):
    """"same" | "different" | "unknown" (known is None) for the GPU name of this session against the GPU of the v5.1 run."""
    if known is None:
        return "unknown"
    return "same" if name.strip() == known.strip() else "different"


def seed_rerun(src=G.R5, dst=RE, sets=G.SETS):
    """Copy the files the v5.1 cells 11-14 read from the R5 Step 3 output of each set into <dst>/<set>/ (src is only read). Raises when one is missing.
    Returns the copied paths."""
    out = []
    for dev in sets:
        for rel in SEED_FILES:
            out.append(_copy(Path(src) / dev / "step3" / rel, Path(dst) / dev / "step3" / rel))
        for f in ("entities.json", "entity_names.json"):
            out.append(_copy(Path(src) / dev / f, Path(dst) / dev / f))
    return out


def _copy(a, b):
    if not a.exists():
        raise FileNotFoundError(f"{a} missing: the R5 Step 3 output must be in git (results/wf_v51/r5)")
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a, b)
    return str(b)


def fake_check(tmp, enc=None, log=lambda *_: None):
    """The D6 flow with the laptop fakes into `tmp`: Step 3 off, Step 3 on (control), then seed + rename + loop 2 + Step 4 on the real R5 Step 3.
    Returns {"off": cost_report, "on_ctrl": ..., "r5re": ...}; raises on any failure."""
    tmp = Path(tmp)
    enc = enc or G.G50.CachedEnc(G.R5, "vectors.npz")
    fb = G.Fakes51()
    G.step3_stage(fb, S3.FakeEncoder(), tmp / "off", switches=OFF_SWITCHES, log=log)
    G.step3_stage(fb, S3.FakeEncoder(), tmp / "on_ctrl", log=log)
    seed_rerun(G.R5, tmp / "r5re")
    G.rename_stage(fb, enc, tmp / "r5re", log=log)
    G.loop2_stage(enc, tmp / "r5re")
    res = G.step4_stage(fb, tmp / "r5re", log=log)
    assert all(len(rows) == len(G.SEEDS) and all(r["ok"] for r in rows) for rows in res.values()), res
    return {k: G.cost_report(tmp / k) for k in ("off", "on_ctrl", "r5re")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake", action="store_true", help="laptop check: the whole D6 flow with fakes (no GPU)")
    ap.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "wf_v52_fake_check")
    a = ap.parse_args()
    if not a.fake:
        ap.error("the real run is the notebook colab/S1A_wf52_colab.ipynb; give --fake")
    if a.out.exists():
        shutil.rmtree(a.out)
    print("regression (switches off = v5.0 Step 3 prompts):", G.regression_check(a.out))
    print("missing inputs:", G.need() or "none")
    print(json.dumps(fake_check(a.out, log=print), indent=1))


if __name__ == "__main__":
    main()
