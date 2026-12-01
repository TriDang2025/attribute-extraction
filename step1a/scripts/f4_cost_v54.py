"""wf_v5.4 F4: cost of ONE real run of v5.1 vs corpus size (estimate), with one Step 4 chain instead of 3 seeds. CPU only, no LLM.

python scripts/f4_cost_v54.py [--fig-dir <dir>] -> results/wf_v54/f4/{cost_one_run.csv, f4.md} + <fig-dir>/fig_cost_one_run.{pdf,png}
Same model and inputs as wf_v5.3 E3 (scripts/e3_cost_v53.py, imported): Step 3 scaled by clusters, Step 4 per column, loop 2 fixed.
Change: a real run makes one Step 4 chain (seed 0 of the v5.0 ARMg run on dev50); the 3 seeds (0-2) measure stability only, so the
3-seed total is kept as a second line marked "evaluation only". Step 3 keeps its 3 orders: the vote is part of the method.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import e3_cost_v53 as E3  # noqa: E402
from s1a import log_v44 as L  # noqa: E402

OUT = ROOT / "results" / "wf_v54" / "f4"
SEED0 = "_s0_"


def step4_seed0():
    """Input tokens of the seed-0 chain of the v5.0 ARMg Step 4 run on dev50 (jobs named <chain>_s0_...)."""
    rows = [r for r in L.call_rows(E3.STEP4) if r["prompt_tokens"]]
    seeds = {s for r in rows for s in ("_s0_", "_s1_", "_s2_") if s in r["job"]}
    if seeds != {"_s0_", "_s1_", "_s2_"}:
        raise SystemExit(f"expected 3 seed chains, got {sorted(seeds)}")
    return sum(r["prompt_tokens"] for r in rows if SEED0 in r["job"]), sum(1 for r in rows if SEED0 in r["job"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fig-dir", type=Path, default=OUT)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    w4 = pd.read_csv(E3.W4)
    m3, m4_all, l2 = E3.measured_50()
    m4_one, n_one = step4_seed0()
    one, r1 = E3.estimate(w4, m3, m4_one, l2)
    three, _ = E3.estimate(w4, m3, m4_all, l2)
    est = one.rename(columns={"ours_v51_in": "ours_one_run_in"}).drop(columns=["ours_v45_in"])
    est["ours_3seeds_eval_in"] = three["ours_v51_in"]
    est = est[["dialogues", "clusters", "columns", "step3_in", "step4_in", "loop2_in", "ours_one_run_in", "ours_3seeds_eval_in", "tear_in",
               "tear_how", "step4_ran_in_w4"]]
    est.to_csv(OUT / "cost_one_run.csv", index=False, encoding="utf-8", lineterminator="\n")
    cx1 = E3.crossover(est.assign(ours_v51_in=est["ours_one_run_in"]))
    cx3 = E3.crossover(est.assign(ours_v51_in=est["ours_3seeds_eval_in"]))
    E3.figure(est, a.fig_dir, name="fig_cost_one_run",
              series=[("ours v5.1, one run (estimate)", "ours_one_run_in", "#2a6fdb", "-", (0, -13)),
                      ("ours v5.1, 3 Step 4 seeds (evaluation only)", "ours_3seeds_eval_in", "#8aa6d6", "--", (0, 7))],
              note="v5.1 = Step 3 (R3+R4, 3 orders) + Step 4 + loop 2, scaled from 50 dialogues; Step 4 failed from ~300 in W4 (pass 1 batched in F3).")
    tot1 = m3 + m4_one + l2
    md = ["# wf_v5.4 F4: cost of one real v5.1 run vs corpus size (estimate)", "",
          "Command: `python scripts/f4_cost_v54.py --fig-dir <OneDrive report/3_main/wf_v5.4>` (reuses scripts/e3_cost_v53.py).", "",
          f"Measured at 50 dialogues (dev50), input tokens: Step 3 {m3:,}; Step 4 one chain (seed 0, {n_one} calls) {m4_one:,} "
          f"(3 seeds: {m4_all:,}); loop 2 {l2:,}. One run {tot1:,} vs TEAR {w4['tear_in'][0]:,} (x{tot1 / w4['tear_in'][0]:.2f}); "
          f"with 3 seeds {m3 + m4_all + l2:,} (x{(m3 + m4_all + l2) / w4['tear_in'][0]:.2f}).", "",
          f"Step 4 per column: {r1['step4_per_column']:,.0f} tokens (3 seeds: {m4_all / w4['columns'][0]:,.0f}).", "",
          "## Per size", "", est.drop(columns=["tear_how"]).to_markdown(index=False), "",
          f"**Break-even with TEAR (ours <= TEAR):** one run about {cx1} dialogues; 3 seeds (evaluation only) about {cx3} (wf_v5.3 E3: 141).", "",
          "Estimate: scaled from 50 dialogues; Step 4 at 300+ assumes it runs (pass 1 is now batched, F3; pair prompts still grow); TEAR at "
          "500 / 1000 is a linear extension."]
    (OUT / "f4.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
