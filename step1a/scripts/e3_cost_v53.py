"""wf_v5.3 E3: LLM cost of the v5.1 pipeline vs corpus size (estimate) and the crossover with TEAR. CPU only, no LLM.

python scripts/e3_cost_v53.py [--fig-dir <dir>] -> results/wf_v53/e3/{cost_split.csv, cost_v51.csv, e3.md} + <fig-dir>/fig_cost_v51.{pdf,png}
Measured at 50 dialogues (dev50, input tokens): v5.1 Step 3 (results/wf_v51/c3/step3_calls.csv, R3 + R4 on), Step 4 v5.0 ARMg 3 seeds
(results/wf_v50/g5/dev50/step4_ARMg), loop 2 (results/wf_v47/z4/run1/dev50/loop2/cost.json; v5.1 replays it). Sizes 50-1000 from the
wf_v4.5 W4 cost test (results/wf_v45/w4/cost.csv: clusters, columns, Step 3 / Step 4 input tokens of v4.5, TEAR estimate).
Model (estimate):
- Step 3 grows with the clusters: v5.1 = v4.5 W4 Step 3 tokens x (v5.1 / v4.5 at 50). Linear fit a + b * clusters reported as the split.
- Step 4 grows with the columns: the measured tokens per column at 50 x the W4 column count. Step 4 failed from about 300-500 dialogues
  in W4, so those points are what it would cost if it ran.
- Loop 2: one question set per entity, so taken as fixed (the 50-dialogue cost; entities stay about 5).
- No part grows with the number of dialogues directly: prompts hold a capped number of examples per cluster.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from s1a import log_v44 as L  # noqa: E402

OUT = ROOT / "results" / "wf_v53" / "e3"
W4 = ROOT / "results" / "wf_v45" / "w4" / "cost.csv"
STEP3 = ROOT / "results" / "wf_v51" / "c3" / "step3_calls.csv"
STEP4 = ROOT / "results" / "wf_v50" / "g5" / "dev50" / "step4_ARMg"
LOOP2 = ROOT / "results" / "wf_v47" / "z4" / "run1" / "dev50" / "loop2" / "cost.json"
FIG = ROOT.parents[0] / "fig"


def measured_50():
    """(Step 3, Step 4, loop 2) input tokens of v5.1 on dev50 (50 dialogues)."""
    s3 = pd.read_csv(STEP3)
    step3 = int(s3[(s3["run"] == "v5.1") & (s3["set"] == "dev50")]["prompt_tokens"].sum())
    step4 = sum(r["prompt_tokens"] for r in L.call_rows(STEP4) if r["prompt_tokens"])
    loop2 = json.loads(LOOP2.read_text(encoding="utf-8"))["total"]["prompt_tokens"]
    return step3, step4, loop2


def estimate(w4, step3_50, step4_50, loop2):
    """Per size: v5.1 estimate of each part and the total, with TEAR's estimate."""
    r3 = step3_50 / w4.loc[w4["dialogues"] == 50, "step3_in"].iloc[0]
    per_col = step4_50 / w4.loc[w4["dialogues"] == 50, "columns"].iloc[0]
    r4 = step4_50 / w4.loc[w4["dialogues"] == 50, "step4_in"].iloc[0]
    out = pd.DataFrame({"dialogues": w4["dialogues"], "clusters": w4["clusters"], "columns": w4["columns"]})
    out["step3_in"] = (w4["step3_in"] * r3).round().astype(int)
    out["step4_in"] = (w4["columns"] * per_col).round().astype(int)
    out["loop2_in"] = loop2
    out["ours_v51_in"] = out[["step3_in", "step4_in", "loop2_in"]].sum(axis=1)
    out["ours_v45_in"] = w4["tokens_in"]
    out["tear_in"] = w4["tear_in"]
    out["tear_how"] = w4["tear_how"]
    out["step4_ran_in_w4"] = w4["step4"]
    return out, {"r3": r3, "r4": r4, "step4_per_column": per_col}


def split(w4, ratios):
    """Linear fits: Step 3 = a + b * clusters (v5.1-scaled), Step 4 = per column; loop 2 fixed."""
    y = w4["step3_in"] * ratios["r3"]
    b, a = np.polyfit(w4["clusters"], y, 1)
    return [{"part": "Step 3", "grows_with": "clusters", "fixed": round(a), "per_unit": round(b), "unit": "cluster"},
            {"part": "Step 4 (3 seeds)", "grows_with": "columns", "fixed": 0, "per_unit": round(ratios["step4_per_column"]),
             "unit": "column"},
            {"part": "loop 2", "grows_with": "entities (about fixed)", "fixed": None, "per_unit": None, "unit": "run"}]


def crossover(est):
    """First size where ours <= TEAR, by linear interpolation between the sizes (None when never)."""
    d = est["ours_v51_in"] - est["tear_in"]
    for i in range(1, len(est)):
        if d.iloc[i - 1] > 0 >= d.iloc[i]:
            x0, x1 = est["dialogues"].iloc[i - 1], est["dialogues"].iloc[i]
            return round(x0 + (x1 - x0) * d.iloc[i - 1] / (d.iloc[i - 1] - d.iloc[i]))
    return None if d.iloc[0] > 0 else int(est["dialogues"].iloc[0])


def figure(est, fig_dir, series=None, name="fig_cost_v51",
           note="v5.1 = Step 3 (R3+R4) + Step 4 (3 seeds) + loop 2, scaled from 50 dialogues; Step 4 failed from ~300 in W4."):
    """Cost line chart; series = [(label, column of est, colour, line style, label offset)] (default: v5.1 and v4.5), saved as <name>.pdf/.png."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    x = est["dialogues"]
    lin = est["tear_how"].str.startswith("linear")
    series = series or [("ours v5.1 (estimate)", "ours_v51_in", "#2a6fdb", "-", (0, 7)),
                        ("ours v4.5 (measured)", "ours_v45_in", "#8aa6d6", "--", (0, -13))]
    for label, col, c, ls, off in series:
        y = est[col]
        ax.plot(x, y / 1e6, ls, color=c, marker="o", label=label)
        for xi, yi in zip(x, y):
            ax.annotate(f"{yi / 1e6:.2f}M", (xi, yi / 1e6), textcoords="offset points", xytext=off, ha="center", fontsize=7, color=c)
    ax.plot(x[~lin], est["tear_in"][~lin] / 1e6, "-", color="#d4572a", marker="o", label="TEAR (estimate)")
    ax.plot(x[lin | lin.shift(-1, fill_value=False)], est["tear_in"][lin | lin.shift(-1, fill_value=False)] / 1e6, ":", color="#d4572a")
    ax.scatter(x[lin], est["tear_in"][lin] / 1e6, facecolors="none", edgecolors="#d4572a", zorder=3, label="TEAR (linear extension)")
    for xi, yi in zip(x, est["tear_in"]):
        ax.annotate(f"{yi / 1e6:.2f}M", (xi, yi / 1e6), textcoords="offset points", xytext=(-8, 2), ha="right", fontsize=7, color="#d4572a")
    ax.set_xlabel("dialogues")
    ax.set_ylabel("LLM input tokens (millions)")
    ax.set_xscale("log")
    ax.set_xticks(list(x))
    ax.set_xticklabels([str(v) for v in x])
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("LLM input tokens vs corpus size", fontsize=10)
    fig.text(0.01, 0.01, note, fontsize=6.5, color="#555")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(fig_dir / f"{name}.{ext}", dpi=150)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fig-dir", type=Path, default=OUT)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    w4 = pd.read_csv(W4)
    m3, m4, l2 = measured_50()
    est, ratios = estimate(w4, m3, m4, l2)
    if est.loc[0, "step3_in"] != m3:
        raise SystemExit("Step 3 at 50 does not reproduce the measured value")
    sp = split(w4, ratios)
    pd.DataFrame(sp).to_csv(OUT / "cost_split.csv", index=False, encoding="utf-8", lineterminator="\n")
    est.to_csv(OUT / "cost_v51.csv", index=False, encoding="utf-8", lineterminator="\n")
    cx, cx45 = crossover(est), crossover(est.assign(ours_v51_in=est["ours_v45_in"]))
    figure(est, a.fig_dir)
    md = ["# wf_v5.3 E3: cost of the v5.1 pipeline vs corpus size (estimate)", "",
          f"Measured at 50 dialogues (dev50), input tokens: Step 3 {m3:,} (v4.5: {w4['step3_in'][0]:,}, x{ratios['r3']:.3f}), "
          f"Step 4 3 seeds {m4:,} (v4.5: {w4['step4_in'][0]:,}, x{ratios['r4']:.3f}), loop 2 {l2:,} (new since v4.6). "
          f"Total {m3 + m4 + l2:,} vs TEAR {w4['tear_in'][0]:,} (x{(m3 + m4 + l2) / w4['tear_in'][0]:.2f}).", "",
          "## Split", "", pd.DataFrame(sp).to_markdown(index=False), "",
          "Step 3 fit is over the 6 W4 sizes (scaled to v5.1). Its intercept is negative, so there is no real fixed part: instructions "
          "are repeated in every call, and bigger clusters get bigger blocks, so the cost is about the per-cluster rate. Nothing grows with the dialogues directly; clusters grow slower than dialogues "
          f"({w4['clusters'].iloc[0]} -> {w4['clusters'].iloc[-1]} for 50 -> 1000), columns too ({w4['columns'].iloc[0]} -> {w4['columns'].iloc[-1]}).", "",
          "## Per size", "", est.drop(columns=["tear_how"]).to_markdown(index=False), "",
          f"**Crossover (ours <= TEAR):** v5.1 about {cx} dialogues (estimate); v4.5 was about {cx45}.", "",
          "Estimate: v5.1 parts are scaled from 50 dialogues; Step 4 at 300+ assumes it runs (it failed in W4); TEAR at 500 / 1000 is a "
          "linear extension. The real scaling run comes later."]
    (OUT / "e3.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
