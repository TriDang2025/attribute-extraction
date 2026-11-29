"""wf_v5.2 D7: draft paper figures (examples, not text). CPU only, no LLM, no GPU. Re-runnable.

python scripts/d7_figures_v52.py [--report DIR]
Outputs
  results/wf_v52/d7/{example.json, role_data.json}                      data behind D7.1 and D7.4
  <report DIR>/{fig_pipeline,fig_role,fig_cost}.{pdf,png}, tab_progress.md   (DIR default: OneDrive report/3_main/wf_v5.2)
  D7.1 example.json: one dev50 hotel dialogue (PMUL4578, turns 10-12) where loop 2 adds "parking": text, loop-1 spans, clusters, v5.1 column
       names (c3 ctxsplit final_columns.json), the loop-2 parking column and the table row built from these column values.
  D7.2 fig_pipeline: text -> spans -> clusters -> names -> loop 2 -> table row, with the values of example.json.
  D7.3 tab_progress.md: found L2 per version v4.6..v5.1, read from the result files below (no typed numbers except the notes).
  D7.4 fig_role: the train time cluster before / after the context split; data = c3_score_v51.figure_data (imported).
  D7.5 fig_cost: LLM input tokens vs dialogues, ours vs TEAR estimate, from results/wf_v45/w4/{cost.csv, tear_estimate.json}.
Inputs (read only): results/graph_v22_dev50/{docs.jsonl, spans/mentions.csv, spans/clusters.csv}, results/wf_v51/c3/{summary.csv,
  dev50/ctxsplit/final_columns.json}, results/wf_v48/w1/{w1.csv, dev50/loop2_clusters.json}, results/wf_v49/v2/v2.csv.
Only dev50 / dev50b are read.
"""
import argparse
import json
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
from s1a import rolenames_v51 as RN  # noqa: E402

RES = ROOT / "results"
OUT = RES / "wf_v52" / "d7"
REPORT = Path("C:/Users/nguye/OneDrive/Desktop/Work/TEAR/report/3_main/wf_v5.2")
DEV, DIALOGUE, TURNS = "dev50", "PMUL4578", (10, 11, 12)
LOOP2_CLUSTER, LOOP2_MENTION = "L2_accommodation#12", 1072
MENTIONS = {237: "west", 238: "hotel", 239: "guesthouse"}      # loop-1 spans of the hotel turns (mentions.csv ids)
INK, MUTED, BLUE, ORANGE, GREY = "#0b0b0b", "#52514e", "#2a78d6", "#d9701c", "#9a9990"


# ---------------------------------------------------------------- D7.1 example
def build_example():
    docs = {j["dialogue_id"]: j for j in map(json.loads, (RES / "graph_v22_dev50" / "docs.jsonl").read_text(encoding="utf-8").splitlines())}
    lines = docs[DIALOGUE]["text"].split("\n")
    mt = pd.read_csv(RES / "graph_v22_dev50" / "spans" / "mentions.csv", dtype=str, keep_default_na=False)
    mt["mention_id"] = mt["mention_id"].astype(int)
    cl = pd.read_csv(RES / "graph_v22_dev50" / "spans" / "clusters.csv", dtype=str, keep_default_na=False).set_index("cluster_id")
    final = json.loads((RES / "wf_v51" / "c3" / "dev50" / "ctxsplit" / "final_columns.json").read_text(encoding="utf-8"))["c_n50"]
    cols = {c["cid"]: c for e, cs in final.items() for c in cs if e == "accommodation"}
    spans, columns = [], []
    for i, label in MENTIONS.items():
        r = mt[mt["mention_id"] == i].iloc[0]
        assert r["text"] == label and r["dialogue_id"] == DIALOGUE, (i, r["text"])
        col = next(c for c in cols.values() if i in c["mention_ids"])
        c = cl.loc[r["cluster_id"]]
        spans.append({"mention_id": i, "turn": int(r["turn"]), "text": r["text"], "context": r["context"], "cluster_id": r["cluster_id"],
                      "cluster_n_mentions": int(c["n_mentions"]), "cluster_top_values": c["top_values"].split("|")[:5],
                      "column": f"{col['name']} (#{col['cid']})"})
        columns.append({"cid": col["cid"], "name": col["name"], "n_mentions": col["n_mentions"], "top_values": col["top_values"][:4]})
    l2 = next(c for c in json.loads((RES / "wf_v48" / "w1" / DEV / "loop2_clusters.json").read_text(encoding="utf-8")) if c["id"] == LOOP2_CLUSTER)
    m2 = next(m for m in l2["mentions"] if m["mention_id"] == LOOP2_MENTION)
    assert m2["dialogue_id"] == DIALOGUE and m2["text"] == "free parking"
    loop2 = {"cluster": LOOP2_CLUSTER, "name": l2["name"], "n_mentions": l2["n_mentions"], "top_values": l2["top_values"],
             "mention": {k: m2[k] for k in ("mention_id", "turn", "text", "context")},
             "found_by": "loop 2 (v4.7 run 1); human check: Hotel parking (wf_v4.8 W1, items 8 and 16)"}
    by = {s["text"]: s["column"].split(" (")[0] for s in spans}
    table = {"columns": [by["west"], by["guesthouse"], l2["name"]], "row": ["west", "guesthouse", "free parking"],
             "note": "row built from the column values of this dialogue; Step 4 table placement is not shown"}
    return {"set": DEV, "dialogue_id": DIALOGUE, "text_turns": {t: lines[t] for t in TURNS}, "spans": spans, "columns": columns,
            "loop2_parking": loop2, "table": table,
            "why": "loop 1 finds area and type but misses 'free parking'; loop 2 adds it, and the value is in one short sentence"}


# ---------------------------------------------------------------- drawing helpers
def box(ax, x, y, w, h, title, body, fc="#f3f2ee", ec=GREY, body_size=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015", fc=fc, ec=ec, lw=1))
    ax.text(x + 0.012, y + h - 0.02, title, va="top", fontsize=9.5, fontweight="bold", color=INK)
    ax.text(x + 0.012, y + h - 0.085, body, va="top", fontsize=body_size, color=INK, linespacing=1.35)


def arrow(ax, x0, x1, y):
    ax.add_patch(FancyArrowPatch((x0, y), (x1, y), arrowstyle="-|>", mutation_scale=12, color=MUTED, lw=1.2))


def wrap(s, n):
    return "\n".join(textwrap.fill(p, n) for p in s.split("\n"))


# ---------------------------------------------------------------- D7.2 pipeline
def fig_pipeline(ex, path):
    fig, ax = plt.subplots(figsize=(14, 3.3))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    w, gap, y, h = 0.145, 0.02, 0.12, 0.84
    xs = [0.015 + i * (w + gap) for i in range(6)]
    sp = {s["text"]: s for s in ex["spans"]}
    t = ex["text_turns"]
    l2 = ex["loop2_parking"]
    cl = lambda k: ", ".join(sp[k]["cluster_top_values"][:3])  # noqa: E731
    bodies = [
        ("1  Text", wrap(f"{t[10]}\n\n{t[12]}", 24), "#f3f2ee"),
        ("2  Spans", "loop 1 finds:\n  west\n  guesthouse\n\nnot found:\n  free parking", "#f3f2ee"),
        ("3  Clusters", "similar spans grouped:\n\n" + wrap(f"A: {cl('west')} ...", 25) + "\n\n" + wrap(f"B: {cl('guesthouse')} ...", 25), "#f3f2ee"),
        ("4  Names", f"cluster A  ->  \"{sp['west']['column'].split(' (')[0]}\"\ncluster B  ->  \"{sp['guesthouse']['column'].split(' (')[0]}\"\n\n"
                     "(names of the 8B model)", "#f3f2ee"),
        ("5  Loop 2", f"asks again for gaps:\nnew column\n  \"{l2['name']}\"\n  {l2['n_mentions']} mentions\n\nfinds in this dialogue:\n  \"free parking\"", "#e6f0fb"),
        ("6  Table", "\n".join(f"{c}: {v}" for c, v in zip(ex["table"]["columns"], ex["table"]["row"])) + "\n\n(hotel row)", "#e6f0fb"),
    ]
    for i, (x, (title, body, fc)) in enumerate(zip(xs, bodies)):
        box(ax, x, y, w, h, title, body, fc=fc, ec=BLUE if fc != "#f3f2ee" else GREY)
        if i:
            arrow(ax, xs[i - 1] + w + 0.002, x - 0.002, y + h / 2)
    ax.text(0.005, 0.03, f"Real example: {ex['set']} dialogue {ex['dialogue_id']}. Blue boxes = what loop 2 adds.", fontsize=8.5, color=MUTED)
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(path.with_suffix(".png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- D7.4 role
def fig_role(fig_data, path):
    a1, a2 = C3.FIG_PAIR
    o = fig_data["old"]
    panels = [(f"v5.0 Step 3: \"{o['name']}\"", o["n"], o["n1"], o["n2"], [f"{a}: {s}" for a, s in o["snippets"]], "before the split")]
    panels += [(f"v5.1: \"{c['name']}\"", c["n"], c["n1"], c["n2"], c["snippets"], "after the split") for c in fig_data["new"][:2]]
    fig, axs = plt.subplots(1, len(panels), figsize=(4.7 * len(panels), 3.4))
    for ax, (title, n, n1, n2, snips, tag) in zip(axs, panels):
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")
        ax.add_patch(FancyBboxPatch((0.01, 0.01), 0.98, 0.98, boxstyle="round,pad=0.005,rounding_size=0.02", fc="#f3f2ee", ec=GREY, lw=1))
        ax.text(0.04, 0.95, title, va="top", fontsize=10, fontweight="bold", color=INK)
        ax.text(0.04, 0.88, f"{n} mentions, {tag}", va="top", fontsize=8.5, color=MUTED)
        x = 0.04
        for k, color, lab in ((n1, BLUE, a1), (n2, ORANGE, a2)):
            ww = 0.92 * k / n
            if k:
                ax.add_patch(plt.Rectangle((x, 0.70), ww, 0.08, fc=color, ec="none"))
            x += ww
        ax.add_patch(plt.Rectangle((x, 0.70), 0.96 - x, 0.08, fc="#d4d3cc", ec="none"))
        ax.text(0.04, 0.665, f"{n1} {a1}", color=BLUE, fontsize=8.5, va="top", fontweight="bold")
        ax.text(0.5, 0.665, f"{n2} {a2}", color=ORANGE, fontsize=8.5, va="top", fontweight="bold")
        ax.text(0.04, 0.58, "\n\n".join(wrap(s, 40) for s in snips), va="top", fontsize=8.5, color=INK, linespacing=1.3)
    fig.text(0.01, 0.01, f"Real {fig_data['set']} train time column; value in [ ]. Grey = other roles.", fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(path.with_suffix(".png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- D7.5 cost
def fig_cost(path):
    cost = pd.read_csv(RES / "wf_v45" / "w4" / "cost.csv")
    est = json.loads((RES / "wf_v45" / "w4" / "tear_estimate.json").read_text(encoding="utf-8"))
    for _, r in cost.iterrows():
        assert est[str(int(r["dialogues"]))]["tokens_in"] == r["tear_in"], r["dialogues"]
    n, ours, tear = cost["dialogues"], cost["tokens_in"], cost["tear_in"]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.plot(n, ours, "-o", color=BLUE, lw=2, ms=7, label="Ours (measured)")
    k = int((n <= 300).sum())
    ax.plot(n[:k], tear[:k], "-o", color=ORANGE, lw=2, ms=7, label="TEAR (estimate)")
    ax.plot(n[k - 1:], tear[k - 1:], "--", color=ORANGE, lw=2)
    ax.plot(n[k:], tear[k:], "o", mfc="white", mec=ORANGE, mew=2, ms=7, label="TEAR (linear extension from 300)")
    for x, a, b in zip(n, ours, tear):
        up = a >= b
        ax.annotate(f"{a:,}", (x, a), textcoords="offset points", xytext=(0, 9 if up else -16), ha="center", fontsize=8, color=BLUE)
        ax.annotate(f"{b:,}", (x, b), textcoords="offset points", xytext=(0, -16 if up else 9), ha="center", fontsize=8, color=ORANGE)
    ax.set_ylim(-250_000, None)
    ax.set_xscale("log")
    ax.set_xticks(list(n))
    ax.set_xticklabels([str(int(v)) for v in n])
    ax.minorticks_off()
    ax.set_xlabel("Dialogues")
    ax.set_ylabel("LLM input tokens")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1e6:.0f}M" if v else "0"))
    ax.grid(axis="y", color="#e4e3dd", lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    fig.text(0.01, 0.005, "Ours: Step 4 fails from 300 dialogues (2/3 at 300, 0/3 at 500, aborted at 1000); tokens are those spent.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(path.with_suffix(".png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- D7.3 progress table
def frac(k, n):
    return f"{int(k)}/{int(n)} ({int(k) / int(n):.3f})"


def progress_table(path):
    """Found L2 per version. Taxi rule: v5.0 and v5.1 (and the v4.9 re-score) have off and on, earlier versions are taxi off only."""
    gold = {"dev50": 40, "dev50b": 41}
    sm = pd.read_csv(RES / "wf_v51" / "c3" / "summary.csv")
    w1 = pd.read_csv(RES / "wf_v48" / "w1" / "w1.csv")
    v2 = pd.read_csv(RES / "wf_v49" / "v2" / "v2.csv")

    def s(variant, taxi, dev):
        return int(sm[(sm["variant"] == variant) & (sm["taxi_rule"] == taxi) & (sm["set"] == dev)]["found_L2"].iloc[0])

    def w(dev, col):
        return int(w1[(w1["set"] == dev) & (w1["source"] == "loop2")][col].iloc[0])

    def v(dev, col):
        return int(v2[(v2["set"] == dev) & (v2["source"] == "loop2")][col].iloc[0])

    na = "n/a"
    f = lambda k, d: frac(k, gold[d]) if k is not None else na  # noqa: E731
    rows = [
        ("v4.6", "Entity names by LLM, loop 2 added (spans only)", (w("dev50", "found_k"), w("dev50b", "found_k")), None,
         "w1.csv found_k (loop 2, spans; = v4.6 and v4.7); report wf_v4.6_report_nov17.md"),
        ("v4.7", "Loop 2 re-tuned (vote 1/3, separate names); same found by spans", (w("dev50", "found_k"), w("dev50b", "found_k")), None,
         "w1.csv found_k; report wf_v4.7_report_nov19.md"),
        ("v4.8", "Human check counts loop-2 internet and parking", (w("dev50", "found_human_k"), w("dev50b", "found_human_k")), None,
         "w1.csv found_human_k; v2.csv found_human_k_v48"),
        ("v4.9", "Human-check rows mapped to gold names (+ Train requested people)", (v("dev50", "found_human_k_v49"), v("dev50b", "found_human_k_v49")),
         (s("v4.9 cached", "on", "dev50"), s("v4.9 cached", "on", "dev50b")), "v2.csv found_human_k_v49; taxi on: c3/summary.csv (v4.9 cached)"),
        ("v5.0", "Context split of big two-role clusters", (s("v5.0", "off", "dev50"), s("v5.0", "off", "dev50b")),
         (s("v5.0", "on", "dev50"), s("v5.0", "on", "dev50b")), "c3/summary.csv (v5.0); report wf_v5.0_report_nov23.md"),
        ("v5.1", "Real Step 3 with name-clash question + context in naming, then split", (s("v5.1 Step 3 + split", "off", "dev50"),
         s("v5.1 Step 3 + split", "off", "dev50b")), (s("v5.1 Step 3 + split", "on", "dev50"), s("v5.1 Step 3 + split", "on", "dev50b")),
         "c3/summary.csv (v5.1 Step 3 + split); report wf_v5.1_report_nov25.md"),
    ]
    lines = ["# wf_v5.2 D7.3: found L2 per version, v4.6 to v5.1", "",
             "Found L2 (loops 1 + 2) of the gold L2 attributes: dev50 has 40, dev50b has 41.", "",
             "Taxi rule: v5.0 and v5.1 are scored with it off and on (R0, taxi gold attributes scored on the matching predicted entity, adopted in v5.1). "
             "Earlier versions were scored with it off only; the v4.9 'on' value is a re-score of the cached v4.9 columns in the v5.1 C3 table. n/a = not scored.", "",
             "| Version | What changed | dev50, taxi off | dev50b, taxi off | dev50, taxi on | dev50b, taxi on | Source (under step1a/results/ or OneDrive report/3_main/) |",
             "|---|---|---|---|---|---|---|"]
    for ver, what, off, on, src in rows:
        lines.append(f"| {ver} | {what} | {f(off[0], 'dev50')} | {f(off[1], 'dev50b')} | "
                     f"{f(on[0], 'dev50') if on else na} | {f(on[1], 'dev50b') if on else na} | {src} |")
    lines += ["", "Notes:",
              "- v4.6 and v4.7 count spans only (the gold span file has no yes/no values such as parking); from v4.8 the human check counts too, so the "
              "step v4.7 to v4.8 is a scoring change, not a pipeline change.",
              "- v5.1 numbers come from the real Step 3 run scored on the laptop; rename, column clash and Step 4 had not run. Part of the v5.0 to v5.1 "
              "gain may be run noise (v5.0 Step 3 ran without batch-invariant mode).", ""]
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", type=Path, default=REPORT)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    a.report.mkdir(parents=True, exist_ok=True)
    ex = build_example()
    (OUT / "example.json").write_text(json.dumps(ex, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    fig_pipeline(ex, a.report / "fig_pipeline")
    role = C3.figure_data("dev50", RN.text_source("dev50"))
    (OUT / "role_data.json").write_text(json.dumps(role, indent=1, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")
    fig_role(role, a.report / "fig_role")
    fig_cost(a.report / "fig_cost")
    progress_table(a.report / "tab_progress.md")
    print("done:", a.report)


if __name__ == "__main__":
    main()
