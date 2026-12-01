"""wf_v5.4 F1: score v5.1 (real R5 Step 3 + context split, taxi rule on) with the filled D3 human-check sheets. CPU only, no LLM.

python scripts/f1_human_v54.py -> results/wf_v54/f1/{rows_<set>.csv, f1.json, f1.md}
Input: results/wf_v54/f1/human_check_<set>.csv (filled copies of results/wf_v52/d3/human_check_<set>.csv; `real`, `same_as` by hand).
- same_as forms (diary Nov 30): "" | "14" (repeats row 14) | "hotel name" (the attribute it is / repeats; an older column) |
  "... (misnamed)" (real values, wrong name or role) | "mix: a + b" (two roles in one column) | "(fragment)" (part of a column).
  Parts are joined with ";". Repeat links join rows into groups (transitive); each group counts once.
- found L2 with the check: R0.found_l2 on the final columns with the sheet's rejected columns removed. lenient = drop `no` rows;
  strict = also drop misnamed and mix rows. Columns not on the sheet (same as v4.9) keep the automatic verdict.
- R3 link: D1.r3_link (the column holds a Step 3 cluster that took part in an R3 clash question answered "different").
Gold is used only to score and describe; nothing is fed back.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import d1_wrong_v52 as D1  # noqa: E402
import d3_sheet_v52 as D3  # noqa: E402
import g3_nojoin_v50 as G3  # noqa: E402
import mainclaim_v46 as M46  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402

OUT = ROOT / "results" / "wf_v54" / "f1"
KEY = ROOT / "results" / "wf_v52" / "d3"


def parse_same_as(text):
    """{partners: set of row ids, attr: named attribute or "", misnamed, mix, fragment} of one same_as cell."""
    t = (text or "").strip().lower()
    out = {"partners": set(), "attr": "", "misnamed": False, "mix": t.startswith("mix"), "fragment": False}
    if out["mix"]:
        return out
    for p in (p.strip() for p in t.split(";") if p.strip()):
        if p.isdigit():
            out["partners"].add(int(p))
            continue
        for flag in ("misnamed", "fragment"):
            if f"({flag})" in p:
                out[flag] = True
                p = p.replace(f"({flag})", "").strip()
        if p and not re.fullmatch(r"[a-z0-9 \-]+", p):
            raise ValueError(f"same_as not understood: {text!r}")
        out["attr"] = out["attr"] or p
    return out


def row_class(real, sa):
    if real != "yes":
        return "no"
    return "mix" if sa["mix"] else "misnamed" if sa["misnamed"] else "real"


def groups(df):
    """Real rows joined by partner links -> [{ids, kind}], kind: mix > misnamed > older (names an older column) > new."""
    real = df[df["real"] == "yes"].set_index("id")
    parent = {i: i for i in real.index}

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, r in real.iterrows():
        for j in r["sa"]["partners"] & set(real.index):
            parent[find(i)] = find(j)
    out = {}
    for i in real.index:
        out.setdefault(find(i), []).append(i)
    res = []
    for ids in out.values():
        sas = [real.at[i, "sa"] for i in ids]
        kind = ("mix" if any(s["mix"] for s in sas) else "misnamed" if any(s["misnamed"] for s in sas)
                else "older" if any(s["attr"] for s in sas) else "new")
        res.append({"ids": sorted(int(i) for i in ids), "kind": kind})
    return sorted(res, key=lambda g: g["ids"])


def sheet_rows(dev):
    """Filled sheet + key + mention ids / clusters / R3 link per row (checks that the rebuilt D3 rows match the key)."""
    sheet = pd.read_csv(OUT / f"human_check_{dev}.csv", dtype=str, keep_default_na=False)
    key = pd.read_csv(KEY / f"human_check_key_{dev}.csv", dtype=str, keep_default_na=False)
    df = sheet[["id", "entity", "attribute", "real", "same_as"]].merge(key[["id", "cid", "n", "kind", "top_label", "share"]], on="id")
    df["id"], df["cid"], df["real"] = df["id"].astype(int), df["cid"].astype(int), df["real"].str.strip().str.lower()
    if set(df["real"]) - {"yes", "no"}:
        raise SystemExit(f"{dev}: real must be yes / no, got {sorted(set(df['real']))}")
    rebuilt = {(r["entity"], int(r["cid"])): r for r in D3.new_columns(dev)}
    mt = G3.load(dev)[0]
    rows = []
    for r in df.to_dict("records"):
        c = rebuilt[(r["entity"], r["cid"])]
        if c["attribute"] != r["attribute"]:
            raise SystemExit(f"{dev} row {r['id']}: rebuilt name {c['attribute']!r} != sheet {r['attribute']!r}")
        rows.append({**r, "mention_ids": c["mention_ids"], "clusters": " ".join(sorted(set(mt.loc[c["mention_ids"], "cluster_id"])))})
    rows = D1.r3_link(rows, dev)
    df = pd.DataFrame(rows)
    df["sa"] = df["same_as"].map(parse_same_as)
    df["class"] = [row_class(r, s) for r, s in zip(df["real"], df["sa"])]
    return df


def drop_columns(final, dev, drop):
    """final columns without the handover (GT entity, cid) pairs in `drop`."""
    with R0.rule(True):
        ho = M46.handover(final, G3.load(dev)[2])
    by_key = {}
    for ent, doc in ho.items():
        by_key.setdefault(doc["run_key"], set()).update(cid for (e, cid) in drop if e == ent)
    if sum(map(len, by_key.values())) != len(drop):
        raise SystemExit(f"{dev}: {len(drop)} columns to drop, mapped {sum(map(len, by_key.values()))}")
    return {k: [c for c in cols if c["cid"] not in by_key.get(k, set())] for k, cols in final.items()}


def found(dev, df):
    final = C3.variants(dev)[D1.NEW]
    gold_n = sum(len(v) for v in R0.gold_lists(dev, True).values())
    auto = R0.found_l2(final, dev, True, D1.WORK)
    res = {"gold_n": gold_n, "auto": sorted(auto)}
    for name, bad in (("lenient", {"no"}), ("strict", {"no", "misnamed", "mix"})):
        drop = {(e, c) for e, c, k in zip(df["entity"], df["cid"], df["class"]) if k in bad}
        res[name] = sorted(R0.found_l2(drop_columns(final, dev, drop), dev, True, D1.WORK))
    return res


def r3_table(df):
    sub = df[df["r3_different"]]
    return {"rows": len(sub), **{k: int((sub["class"] == k).sum()) for k in ("real", "misnamed", "mix", "no")},
            "ids": sub["id"].tolist()}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res, md = {}, ["# wf_v5.4 F1: v5.1 with the human check (taxi rule on)", ""]
    for dev in C3.SETS:
        df = sheet_rows(dev)
        df.drop(columns=["sa", "mention_ids"]).to_csv(OUT / f"rows_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        f = found(dev, df)
        gs = groups(df)
        res[dev] = {"found": f, "rows": {k: int((df["class"] == k).sum()) for k in ("real", "misnamed", "mix", "no")},
                    "groups": {k: sum(g["kind"] == k for g in gs) for k in ("new", "older", "misnamed", "mix")}, "group_ids": gs,
                    "r3": r3_table(df), "real_other": df[(df["real"] == "yes") & (df["kind"] == "other")][["id", "entity", "attribute"]].to_dict("records")}
    (OUT / "f1.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({d: {k: v for k, v in r.items() if k not in ("group_ids",)} | {"found": {k: len(v) if isinstance(v, list) else v
                     for k, v in r["found"].items()}} for d, r in res.items()}, indent=1))


if __name__ == "__main__":
    main()
