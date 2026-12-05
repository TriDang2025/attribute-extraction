"""wf_v5.6 K3: why is the P40 (llama.cpp, Q8_0 GGUF) run a lower than the v5.0 vLLM (bf16) run? CPU only, no model calls.

python scripts/k3_gap_v56.py  -> results/wf_v56/k3/{stage_table.csv, answers_by_family.csv, trace_<variant>_<set>.csv, k3_data.json}
Compares, per Step 3 stage (job family), the answers of the same job on the same prompt (prompt_sha) in
  vLLM  = results/wf_v46/y3/<set>/step3        (the Step 3 that v5.0 / G3 / R0 use; frozen v4.4 code, v4.6 Y3 run)
  P40on = results/wf_v55/s4/a/<set>/step3      (prompt cache on)
  P40off= results/wf_v55_cacheoff/s4/a/<set>/step3
and scores found L2 (r0_taxi_v51.found_l2, taxi rule on as C3 / score_v55; off is stored too) on the final columns after the context split:
  vLLM  = results/wf_v50/g3/ctxsplit/big40/<set>/final_columns.json (r0_taxi_v51.final_v50),
  P40   = results/wf_v55*/s4/a/<set>/ctxsplit/final_columns.json.
The G2 trace (g2_trace_v50.trace_set) is run on each P40 variant for the attributes the vLLM run finds and the P40 run does not.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import g2_trace_v50 as G2  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402
from s1a import mainclaim_v41 as MC  # noqa: E402
import mainclaim_v49 as M49  # noqa: E402

OUT = ROOT / "results" / "wf_v56" / "k3"
SETS = ("dev50", "dev50b")
RES = ROOT / "results"
VARIANTS = {"vLLM": lambda s: RES / "wf_v46" / "y3" / s / "step3",
            "P40on": lambda s: RES / "wf_v55" / "s4" / "a" / s / "step3",
            "P40off": lambda s: RES / "wf_v55_cacheoff" / "s4" / "a" / s / "step3"}
FINAL = {"vLLM": R0.final_v50,
         "P40on": lambda s: json.loads((RES / "wf_v55" / "s4" / "a" / s / "ctxsplit" / "final_columns.json").read_text(encoding="utf-8"))[R0.M46.RUN_OF[s]],
         "P40off": lambda s: json.loads((RES / "wf_v55_cacheoff" / "s4" / "a" / s / "ctxsplit" / "final_columns.json").read_text(encoding="utf-8"))[R0.M46.RUN_OF[s]]}
# response family from the job name; split (assembled by code from splitk) and "a" (assembled from names) are not model calls
FAMILIES = [("names", r"_names_c_"), ("merge_q", r"_mergeq_c_"), ("rescue_n", r"_rescuen_c_"), ("rescue_q", r"_rescueq_c_"),
            ("splitk", r"_splitk_"), ("reconcile", r"^reconcile_"), ("dupcheck", r"^dupcheck_")]
ORDER = [f for f, _ in FAMILIES]


def family(job):
    for f, pat in FAMILIES:
        if re.search(pat, job):
            return f
    return None      # assembled by code


def norm(raw):
    """JSON content of a guided answer (the two backends differ in whitespace only); the stripped text when it is not JSON."""
    try:
        return json.dumps(json.loads(raw), sort_keys=True)
    except ValueError:
        return raw.strip()


def decision(fam, norm_raw):
    """The part of an answer that Step 3 acts on: names / rescue_n = which clusters are "not_attribute"; splitk = number of parts;
    other families = the whole answer."""
    if fam not in ("names", "rescue_n", "splitk"):
        return norm_raw
    try:
        d = json.loads(norm_raw)
    except ValueError:
        return norm_raw
    if fam == "splitk":
        return len(d["parts"]) if d.get("is_mixed") else 0
    return sorted(k for k, v in d.items() if v == "not_attribute")


def read_responses(step3):
    """{(job, run_tag): (prompt_sha, raw, format)} of the model calls (assembled lines have no prompt_sha and are skipped)."""
    out = {}
    for p in sorted((step3 / "responses").glob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            if family(d["job"]) and d.get("prompt_sha"):
                out[(d["job"], d.get("run_tag", ""))] = (d["prompt_sha"], norm(d["raw"]), d.get("finish_reason"))
    return out


def compare(a, b):
    """Per family: jobs in both, same prompt, same prompt & same answer, only in a / only in b."""
    rows = {f: Counter() for f in ORDER}
    for k in set(a) | set(b):
        f = family(k[0])
        if k in a and k in b:
            rows[f]["both"] += 1
            if a[k][0] == b[k][0]:
                rows[f]["same_prompt"] += 1
                rows[f]["same_both"] += a[k][1] == b[k][1]
                rows[f]["same_dec"] += decision(f, a[k][1]) == decision(f, b[k][1])
            else:
                rows[f]["diff_prompt"] += 1
        else:
            rows[f]["only_a" if k in a else "only_b"] += 1
    return rows


def stage_rows(pairs):
    """pairs = {name: (resp_a, resp_b)} per set -> long DataFrame rows."""
    out = []
    for (label, s), (ra, rb) in pairs.items():
        for f, c in compare(ra, rb).items():
            sp = c["same_prompt"]
            out.append({"comparison": label, "set": s, "stage": f, "jobs_both": c["both"], "same_prompt": sp, "diff_prompt": c["diff_prompt"],
                        "only_first": c["only_a"], "only_second": c["only_b"], "same_answer": c["same_both"], "same_decision": c["same_dec"],
                        "same_answer_share": round(c["same_both"] / sp, 3) if sp else ""})
    return pd.DataFrame(out)


def total(df):
    g = df.groupby(["comparison", "stage"], sort=False)[["jobs_both", "same_prompt", "diff_prompt", "only_first", "only_second", "same_answer", "same_decision"]].sum().reset_index()
    g["same_answer_share"] = (g["same_answer"] / g["same_prompt"].where(g["same_prompt"] > 0)).round(3)
    g["same_decision_share"] = (g["same_decision"] / g["same_prompt"].where(g["same_prompt"] > 0)).round(3)
    g["stage"] = pd.Categorical(g["stage"], ORDER, ordered=True)
    return g.sort_values(["comparison", "stage"]).reset_index(drop=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    resp = {(v, s): read_responses(VARIANTS[v](s)) for v in VARIANTS for s in SETS}
    pairs = {}
    for label, (x, y) in {"vLLM_vs_P40on": ("vLLM", "P40on"), "vLLM_vs_P40off": ("vLLM", "P40off"), "P40on_vs_P40off": ("P40on", "P40off")}.items():
        for s in SETS:
            pairs[(label, s)] = (resp[(x, s)], resp[(y, s)])
    per_set = stage_rows(pairs)
    per_set.to_csv(OUT / "answers_by_family.csv", index=False, encoding="utf-8", lineterminator="\n")
    tot = total(per_set)
    tot.to_csv(OUT / "stage_table.csv", index=False, encoding="utf-8", lineterminator="\n")
    print(tot.to_string(index=False))

    # found L2 and the G2 trace of the attributes lost vs vLLM
    cfg = json.loads(MC.NAME_MATCH.read_text(encoding="utf-8"))
    data = {"found": {}, "found_taxi_off": {}, "gold_n": {}, "lost": {}, "extra": {}, "parts": {}}
    traces = {}
    for s in SETS:
        with R0.rule(True):
            gold = M49.found_v49(s)[1]
        data["gold_n"][s] = len(gold)
        found = {v: R0.found_l2(FINAL[v](s), s, True) for v in VARIANTS}     # taxi rule on (as c3_score_v51 / the C3 reference)
        for v in VARIANTS:
            data["found"][f"{v}|{s}"] = sorted(found[v])
            data["found_taxi_off"][f"{v}|{s}"] = len(R0.found_l2(FINAL[v](s), s, False))
        for v in ("P40on", "P40off"):
            lost = sorted(found["vLLM"] - found[v])
            data["lost"][f"{v}|{s}"] = lost
            data["extra"][f"{v}|{s}"] = sorted(found[v] - found["vLLM"])
            d = G2.load(s, step3=VARIANTS[v](s))
            d = (*d[:4], FINAL[v](s), d[5])
            with R0.rule(True):
                tr = G2.trace_set(s, cfg, d, ({"loop2": found[v]}, gold))
            tr = tr[tr["attr"].isin(lost)]
            tr.to_csv(OUT / f"trace_{v}_{s}.csv", index=False, encoding="utf-8", lineterminator="\n")
            traces[(v, s)] = tr
            for r in tr.to_dict("records"):
                key = r["scored_entity"].split(" ")[0]
                cl = r["clusters_best"].split(" ")[0]
                n = {w: sum(p["cluster"] == cl for p in json.loads((VARIANTS[w](s) / "columns.json").read_text(encoding="utf-8"))[R0.M46.RUN_OF[s]][key]["parts"])
                     for w in VARIANTS} if key != "none" else {}
                data["parts"][f"{v}|{s}|{r['attr']}"] = {"cluster": cl, "parts": n}
            print(v, s, "found", len(found[v]), "of", len(gold), "vLLM", len(found["vLLM"]), "lost", lost, "gained", data["extra"][f"{v}|{s}"])
            print(tr[["attr", "stop", "stop_last", "clusters_best", "split_best", "columns_best", "final_best", "loop2"]].to_string(index=False))
    (OUT / "k3_data.json").write_text(json.dumps(data, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
