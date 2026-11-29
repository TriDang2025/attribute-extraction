"""wf_v5.2 D1 (+ S0.2 check): list the wrong columns of v5.1 (real Step 3 + context split) that are new compared with v4.9, and link each
one to the R3 clash answers. CPU only, no LLM.

python scripts/d1_wrong_v52.py -> results/wf_v52/s0_check.txt, results/wf_v52/d1/{net_by_label.csv, new_wrong.csv, new_wrong_r3.csv}
- net_by_label: wrong columns per (GT entity, top label, kind), v4.9 vs v5.1, rows that changed (sums to the c3 net count).
- S0.2: the counts of c3_score_v51.score (found L2, wrong columns) must equal results/wf_v51/c3/summary.csv; stops otherwise.
- Wrong column = kind dup or other (G3.score). A v5.1 wrong column is "old" when a v4.9 column of the same GT entity shares >= MATCH of its
  mentions (Jaccard) and is wrong with the same top label; every other v5.1 wrong column is "new". Net count (c3 new_wrong_cols_vs_v49) is
  v5.1 wrong minus v4.9 wrong, so the new list can be longer than the net.
- R3 link: the column holds a Step 3 cluster that took part in an R3 clash question (c3/clash_<set>.csv); answer and names after are copied.
Gold labels are used only to describe (top label, share).
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import g3_nojoin_v50 as G3  # noqa: E402
import mainclaim_v46 as M46  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402

OUT = ROOT / "results" / "wf_v52"
WORK = OUT / "work"
MATCH = 0.5
OLD, NEW = "v4.9 cached", "v5.1 Step 3 + split"


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def columns(final, dev, taxi):
    """{(GT entity, cid): set of mention ids} of the scored entities (handover as G3.score)."""
    emap = G3.load(dev)[2]
    with R0.rule(taxi):
        ho = M46.handover(final, emap)
    return {(ent, c["id"]): set(c["mention_ids"]) for ent, doc in ho.items() for c in doc["columns"]}


def check(dev, finals):
    """S0.2: wrong / found counts per variant and taxi rule must match the C3 summary. Returns the check lines."""
    ref = pd.read_csv(C3.OUT / "summary.csv", keep_default_na=False)
    lines = []
    for name in (OLD, NEW):
        for taxi in (False, True):
            s = C3.score(finals[name], dev, taxi, WORK)
            r = ref[(ref["set"] == dev) & (ref["variant"] == name) & (ref["taxi_rule"] == ("on" if taxi else "off"))].iloc[0]
            got, want = (len(s["found"]), s["cols"], s["wrong"]), (int(r["found_L2"]), int(r["cols"]), int(r["wrong_cols"]))
            if got != want:
                raise SystemExit(f"S0.2 FAIL {dev} {name} taxi={taxi}: (found, cols, wrong) {got} != c3 {want}")
            lines.append(f"ok {dev} {name} taxi {'on' if taxi else 'off'}: found {got[0]}, cols {got[1]}, wrong {got[2]}")
    return lines


def new_wrong(dev, taxi, finals, mt):
    """[rows] of the v5.1 wrong columns with their best v4.9 match and status old / new."""
    rows = {}
    for name in (OLD, NEW):
        _, _, r = R0.found_l2(finals[name], dev, taxi, WORK, detail=True)
        rows[name] = r
    cols = {name: columns(finals[name], dev, taxi) for name in (OLD, NEW)}
    old_by = {(r["entity"], r["cid"]): r for r in rows[OLD]}
    count = {n: Counter((r["entity"], r["label"] or "(none)", r["kind"]) for r in rows[n] if r["kind"] != "gold") for n in (OLD, NEW)}
    net = [{"set": dev, "taxi_rule": "on" if taxi else "off", "entity": k[0], "top_label": k[1], "kind": k[2], "v49": count[OLD][k],
            "v51": count[NEW][k], "delta": count[NEW][k] - count[OLD][k]} for k in sorted(set(count[OLD]) | set(count[NEW]))
           if count[NEW][k] != count[OLD][k]]
    out = []
    for r in rows[NEW]:
        if r["kind"] == "gold":
            continue
        key = (r["entity"], r["label"] or "(none)", r["kind"])
        ids = cols[NEW][(r["entity"], r["cid"])]
        cand = [(jaccard(ids, m), k) for k, m in cols[OLD].items() if k[0] == r["entity"]]
        j, k = max(cand) if cand else (0.0, None)
        o = old_by.get(k, {})
        status = "old" if j >= MATCH and o.get("kind") in ("dup", "other") and o.get("label") == r["label"] else "new"
        texts = Counter(mt.loc[sorted(ids), "text"].str.lower())
        out.append({"set": dev, "taxi_rule": "on" if taxi else "off", "entity": r["entity"], "cid": r["cid"], "name": r["name"], "n": r["n"],
                    "kind": r["kind"], "top_label": r["label"], "share": r["share"], "status": status,
                    "label_delta": count[NEW][key] - count[OLD][key],
                    "v49_match": f"{o.get('name', '')} #{k[1]} ({o.get('kind', '')}, {o.get('label', '')})" if k else "", "jaccard": round(j, 2),
                    "clusters": " ".join(sorted(set(mt.loc[sorted(ids), "cluster_id"]))),
                    "examples": " | ".join(t for t, _ in texts.most_common(4))})
    return out, net


def r3_link(rows, dev):
    """Adds r3_answer / r3_names: the R3 clash questions that touch a cluster of the column."""
    clash = pd.read_csv(C3.OUT / f"clash_{dev}.csv", dtype=str, keep_default_na=False)
    for r in rows:
        cl = set(r["clusters"].split())
        hit = clash[clash["cluster_a"].isin(cl) | clash["cluster_b"].isin(cl)]
        r["r3_questions"] = len(hit)
        r["r3_answers"] = "; ".join(sorted(set(hit["answer"])))
        r["r3_different"] = bool((hit["answer"] == "different").any())
        r["r3_detail"] = " || ".join(f"{h.name_before}: {h.cluster_a}->{h.name_a_after} / {h.cluster_b}->{h.name_b_after} ({h.answer})"
                                     for h in hit.itertuples())
    return rows


def main():
    (OUT / "d1").mkdir(parents=True, exist_ok=True)
    lines, rows, nets, net_rows = [], [], [], []
    for dev in C3.SETS:
        finals = C3.variants(dev)
        lines += check(dev, finals)
        mt = G3.load(dev)[0]
        for taxi in (False, True):
            r, net = new_wrong(dev, taxi, finals, mt)
            rows += r3_link(r, dev)
            net_rows += net
            nets.append(f"{dev} taxi {'on' if taxi else 'off'}: net new wrong {sum(x['delta'] for x in net)}, "
                        f"listed new {sum(x['status'] == 'new' for x in r)}")
    pd.DataFrame(net_rows).to_csv(OUT / "d1" / "net_by_label.csv", index=False, encoding="utf-8", lineterminator="\n")
    (OUT / "s0_check.txt").write_text("\n".join(lines + [""] + nets) + "\n", encoding="utf-8", newline="\n")
    df = pd.DataFrame(rows)
    df.drop(columns=[c for c in df.columns if c.startswith("r3_")]).to_csv(OUT / "d1" / "new_wrong.csv", index=False, encoding="utf-8", lineterminator="\n")
    df.to_csv(OUT / "d1" / "new_wrong_r3.csv", index=False, encoding="utf-8", lineterminator="\n")
    print("\n".join(lines + [""] + nets))


if __name__ == "__main__":
    main()
