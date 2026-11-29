"""python colab/make_nb52.py .  (from step1a/). Builds colab/S1A_wf52_colab.ipynb (wf_v5.2 D6) from the wf_v5.1 notebook: the same GPU check and setup
cells (branch wf-v5.2, batch-invariant vLLM, Llama-3.1-8B setting llama8b, engine seed 0), then scripts/gpu_v52.py: guided smoke test, GPU record,
Step 3 with R3 + R4 off (+ optional R5-on control), and the v5.1 cells 11-14 (rename, clash, loop 2 replay, Step 4 ARMg) on the existing R5 Step 3."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nbtools import cell, read_cells, swap, text, write_notebook  # noqa: E402

step1a = Path(sys.argv[1])
src = step1a / "colab" / "S1A_wf51_colab.ipynb"
v51 = read_cells(src)     # 0 intro, 1 gpu, 2 clone, 3-6 setup, 7 load, 8 backend, 9 smoke, 10 data, 11 enc, 12 step3, 13 rename, 14 loop2, 15 step4, 16 end

intro = """# wf_v5.2 D6 GPU session (diary Nov 29): Step 3 with R3 + R4 off, and the v5.1 R5 cells 11-14 that never ran
Code: GitHub `TriDang2025/attribute-extraction`, branch `wf-v5.2`, folder `step1a/`. **wf-v5.2 must be pushed before this run** (cell 1 clones it;
only after the user's OK, Claude does not push). Results in `results/wf_v52/gpu/` (new folders only; `results/wf_v51/r5/` is only read).

Model: Llama-3.1-8B-Instruct, bf16, vLLM, temperature 0, guided JSON (setting `llama8b`), batch-invariant mode on, engine seed 0 (as wf_v5.0 / v5.1).
Runtime: **A100 (40 GB or more)**; cell 0 checks it. One GPU session: model load about 5 min, then model time per `results/wf_v52/d6/gpu_plan.md`.

Everything guided; a guided call with `finish_reason` "error" or a row that is not guided stops the cell (no unguided fallback), MAX_CALLS per stage.
- **Cell 7 smoke test:** one tiny guided call. If it fails, stop, copy the output and tell Claude (do not run the next cells).
- **Cell 10 GPU record:** GPU name -> `results/wf_v52/gpu/gpu.json`; says whether it is the GPU of the v5.1 R5 run (unknown: that run did not record it).
- **Cell 11 Step 3 off:** R3 + R4 off (= v5.0 Step 3 prompts) -> `gpu/off/<set>/step3`. Optional **cell 12** (RUN_CONTROL): R3 + R4 on again on
  this GPU -> `gpu/on_ctrl/<set>/step3`, to tell GPU noise from the switch effect (the v5.1 R5 run is not repeated otherwise).
- **Cell 13 rename + column clash**, **cell 14 loop 2 replay (CPU)**, **cell 15 Step 4 ARMg seeds 0-2**: the v5.1 cells 11-13 on the existing R5 Step 3
  (`results/wf_v51/r5/<set>/step3`, read only; the few files they read are copied to `gpu/r5re/`), outputs in `gpu/r5re/`.
- **Cell 16:** `results/wf_v52/gpu/settings.json` and `calls.csv` files; then **Runtime > Disconnect and delete runtime**, and tell Claude "GPU done".
- Cells 1-6: setup, as in wf_v5.1. Cell 2 installs, then restart the session, rerun cells 0-1 and skip cell 2.
  Cell 3 (models) must run before any other cell imports `s1a`.
- After a crash: rerun cells 0-1, 3-9 and the cell that failed (answered calls are cached per folder).
- Colab Secrets `HF_TOKEN` and `GH_TOKEN`, notebook access on. Never put a token in a cell.
"""
clone = swap(text(v51[2]), [("wf-v5.1", "wf-v5.2")], "clone cell")
load = swap(text(v51[7]), [("results/wf_v51/r5/model_load.json", "results/wf_v52/gpu/model_load.json")], "model load cell")
smoke = swap(text(v51[9]), [("import gpu_v51 as G", "import gpu_v52 as D\nG = D.G")], "smoke cell")
data = text(v51[10]) + """assert not [p for p in (G.R5 / d / "step3" / "scores" / "final_columns.json" for d in G.SETS) if not p.exists()], "R5 Step 3 output missing in git"
print({"off switches": D.OFF_SWITCHES, "R5 gpu (known)": D.R5_GPU})
"""
enc = text(v51[11])
gpu = """#@title 10. GPU record -> results/wf_v52/gpu/gpu.json (name and memory from cell 0), compared with the GPU of the v5.1 R5 run
import json, pathlib
status = D.gpu_status(name)
pathlib.Path("results/wf_v52/gpu").mkdir(parents=True, exist_ok=True)
pathlib.Path("results/wf_v52/gpu/gpu.json").write_text(json.dumps({"gpu": name, "memory_mib": int(mib), "v51_r5_gpu": D.R5_GPU, "same_as_v51_r5": status}, indent=1) + "\\n")
print("GPU:", name, mib, "MiB | v5.1 R5 GPU:", D.R5_GPU, "->", status)
if status != "same":
    print("GPU differs or the v5.1 GPU is unknown: set RUN_CONTROL in cell 12 to True (R5 setting again on this GPU)")
"""
step3 = """#@title 11. Step 3 with R3 + R4 OFF (= v5.0 Step 3 prompts, same model and settings as R5) -> results/wf_v52/gpu/off/<set>/step3
MAX_CALLS = 900  #@param {type:"integer"}
import subprocess
res3_off = G.step3_stage(backend, enc3, root=D.OFF, switches=D.OFF_SWITCHES, max_calls=MAX_CALLS)
p = subprocess.run(["bash", "colab/sync.sh", "push-results", "wf_v52 D6 Step 3 off", "wf_v52"], capture_output=True, text=True)
print(p.stdout.strip() or p.stderr[-500:])
"""
ctrl = """#@title 12. Optional control: Step 3 with R3 + R4 ON again on this GPU -> results/wf_v52/gpu/on_ctrl/<set>/step3 (only when the GPU differs from v5.1)
RUN_CONTROL = False  #@param {type:"boolean"}
MAX_CALLS = 900  #@param {type:"integer"}
import subprocess
if RUN_CONTROL:
    res3_ctrl = G.step3_stage(backend, enc3, root=D.ON_CTRL, max_calls=MAX_CALLS)
    p = subprocess.run(["bash", "colab/sync.sh", "push-results", "wf_v52 D6 Step 3 on control", "wf_v52"], capture_output=True, text=True)
    print(p.stdout.strip() or p.stderr[-500:])
else:
    print("skipped")
"""
rename = """#@title 13. (v5.1 cell 11) Context split big40, G4-style rename (R4 snippets, names schema v1 without regex), column clash check -> results/wf_v52/gpu/r5re/rename/<set>
MAX_CALLS = 60  #@param {type:"integer"}
import subprocess
D.seed_rerun()        # copies the few R5 Step 3 files these cells read into gpu/r5re/ (r5/ itself is never written)
res_rename = G.rename_stage(backend, vec_enc, root=D.RE, max_calls=MAX_CALLS)
for dev, r in res_rename.items():
    print(dev, "renamed:", [(x["entity"], x["cid"], x["old"], "->", x["new"]) for x in r["renamed"] if x["renamed"]])
    print(dev, "clash renames:", [(x["entity"], x["cid"], x["old"], "->", x["new"]) for x in r["clash"]])
p = subprocess.run(["bash", "colab/sync.sh", "push-results", "wf_v52 D6 rename and clash", "wf_v52"], capture_output=True, text=True)
print(p.stdout.strip() or p.stderr[-500:])
"""
loop2 = swap(text(v51[14]), [("12. Loop 2", "14. Loop 2"), ("G.loop2_stage(vec_enc)", "G.loop2_stage(vec_enc, root=D.RE)"),
                             ("results/wf_v51/r5/<set>/input", "results/wf_v52/gpu/r5re/<set>/input")], "loop 2 cell")
step4 = swap(text(v51[15]), [("13. Step 4", "15. Step 4"), ("G.step4_stage(backend, max_calls=MAX_CALLS)", "G.step4_stage(backend, root=D.RE, max_calls=MAX_CALLS)"),
                             ("results/wf_v51/r5/<set>/step4_ARMg", "results/wf_v52/gpu/r5re/<set>/step4_ARMg"),
                             ("wf_v51 R5 Step 4 variant ARMg", "wf_v52 D6 Step 4 variant ARMg"), ('"wf_v51"]', '"wf_v52"]')], "step 4 cell")
end = """#@title 16. vLLM settings, call counts, GPU session time -> results/wf_v52/gpu/settings.json, then disconnect
import json, os, time, subprocess
def _seed():
    try:
        return llm.llm_engine.model_config.seed
    except Exception as e:
        return f"not readable: {type(e).__name__}"
costs = {"off": G.cost_report(D.OFF), "r5re": G.cost_report(D.RE)}
if RUN_CONTROL:
    costs["on_ctrl"] = G.cost_report(D.ON_CTRL)
def _tot(c, k):
    return sum(x[k] for d in c.values() for x in d.values())
info = {"vllm": vllm.__version__, "batch": BATCH, "batch_invariant_env": os.environ.get("VLLM_BATCH_INVARIANT"), "engine_seed": _seed(),
        "temperature": 0, "model": MODEL, "revision": REVISION, "smoke": [fin, txt], "gpu": name, "gpu_status_vs_v51": status,
        "switches_off_run": D.OFF_SWITCHES, "switches_r5": G.SWITCHES, "context_split": G.CTX, "step4_variant": G.VARIANT, "control_run": RUN_CONTROL,
        "loop2": "replayed on CPU (W2 replay of the cached v4.7 z4 run-1 loop-2 files), not re-asked",
        "chains": {f"{v} {d}": [(x["run"], x["ok"], x["tables"]) for x in rows] for (v, d), rows in res4.items()},
        "calls": costs, "total_calls": {k: {s: sum(x["calls"] for x in d.values()) for s, d in c.items()} for k, c in costs.items()},
        "total_tokens_in": {k: _tot(c, "prompt_tokens") for k, c in costs.items()}, "total_tokens_out": {k: _tot(c, "output_tokens") for k, c in costs.items()},
        "unguided_rows": {f"{k} {s} {d}": len(G.G50.unguided_rows(f(root, d))) for k, root in (("off", D.OFF), ("r5re", D.RE)) + ((("on_ctrl", D.ON_CTRL),) if RUN_CONTROL else ())
                          for s, f in G.STAGES for d in G.SETS if f(root, d).exists()},
        "laptop_vector_fallback_texts": vec_enc.fallback_texts,
        "gpu_session_seconds": round(time.time() - _T_SESSION, 1), "model_load_seconds": L44.load_time("results/wf_v52/gpu/model_load.json")}
open("results/wf_v52/gpu/settings.json", "w").write(json.dumps(info, indent=1, default=str) + "\\n")
print(json.dumps(info, indent=1, default=str))
assert not any(info["unguided_rows"].values()), "some rows are not guided: tell Claude"
p = subprocess.run(["bash", "colab/sync.sh", "push-results", "wf_v52 D6 settings and session time", "wf_v52"], capture_output=True, text=True)
print(p.stdout.strip() or p.stderr[-500:])
print("Done: Runtime > Disconnect and delete runtime, then tell Claude 'GPU done'")
"""
cells = [cell("markdown", intro), v51[1], cell("code", clone), *v51[3:7], cell("code", load), v51[8], cell("code", smoke), cell("code", data),
         cell("code", enc), cell("code", gpu), cell("code", step3), cell("code", ctrl), cell("code", rename), cell("code", loop2), cell("code", step4),
         cell("code", end)]
out = step1a / "colab" / "S1A_wf52_colab.ipynb"
write_notebook(src, cells, out)
print("wrote", out, len(cells), "cells")
