"""wf_v5.7 M6 (diary Dec 6): the final scorer. CPU only, no model call. One command writes ALL the final tables.

python scripts/score_final.py --root <final root, e.g. results/wf_v56> [--tear <tear results>] [--out <folder>]
  -> <root>/score_final/{ours.csv, role_table.csv, tear_vs_ours.csv, tear_overlap.csv, ablation.csv, cost.csv, n300.csv, final_tables.md}
  (--out replaces <root>/score_final; --tear defaults to <root>/tear/results when that exists; TEAR human-check sheets: <out>/tear_sheets, filled
  answers are read back on a rerun, as d4_tear_v52)

Layout read (written by scripts/final_v56.py; a part, set or file that is missing gives a "not run" row, never a crash):
  <root>/ours/<set>/<set>/{ctxsplit/final_columns.json, step4_ARMg/}, <root>/ours/<set>/cost.json   ours (loop 1 + 2)
  <root>/ablation/noex/<set>/...                                                                    no worked examples
  <root>/ablation/loop1/<set>/<set>/step4_ARMg/                                                     loop 1 only (Step 4 on the loop-1 columns)
  <root>/n300/step4/{final/status.json, unguided.json}                                              Step 4 at 300 dialogues
  <tear results>/conversation_<set>/te_tearstar_L3_s0.jsonl                                         TEAR* output (tear_v56.py)
  <root>/dev50c/...                                                                                 scored by dev50c_score_v57.score_dev50c(root)
  A wf_v5.5 style root (<root>/s4/<run>/<set>/ctxsplit/final_columns.json) is read too: every run is a part (K2 numbers).
Tables (all with the chains-finished count n/3 where they hold Step 4):
  ours       per set (dev50, dev50b, dev50c): found L2 taxi rule on / off, cols, wrong cols, roles, chains n/3, tables, table F1, grouping F1,
             GT columns placed, PK right (rule b). Found L2 = r0_taxi_v51.found_l2 through c3_score_v51.score (as score_v55); Step 4 =
             step4_score_v48.rows + step4_score_v49 (L2 ids, placement) on the main view (Y1 rule, spans+hc) as g5_score_v50 / step4_score_v49_v3.
  role_table per attribute of c3_score_v51.ROLE_PAIRS: found, found in the reference run (default results/wf_v51/c3).
  tear_vs_ours  found L2 of ours and TEAR* per set, taxi rule on / off (d4_tear_v52.score_tear).
  tear_overlap  both / ours only / TEAR only / neither, taxi rule on, all gold L2 and split inside / outside TEAR's 35 attribute names
                (e2_fair_tear_v53.group_rows, levels.json full_schema).
  ablation   ours, no examples (noex), loop 1 only, with delta rows against ours. Loop 1 only: found L2 = the loop-1 span finds of the
             same columns (no loop 2, no human check), cols / wrong = ours' (the same loop-1 columns).
  cost       calls, prompt / output tokens, unguided rows per part, set and stage (cost.json), chains n/3.
  n300       Step 4 at 300 dialogues: chains n/3, tables, calls, tokens, unguided.
dev50c adapter: `dev50c_score_v57.score_dev50c(root)` (worker A; root = the final root) must return a dict; the keys named like the ours.csv
columns (found_off, found_on, gold_off, gold_on, cols, wrong, roles, chains_n, tables, table_f1, grouping_f1, gt_placed, pk_b) fill the row, the
optional key found_on_set (set of found attributes, taxi on) feeds the TEAR overlap. Absent module or no <root>/dev50c folder = "not run".
"""
import argparse
import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import d4_tear_v52 as D4  # noqa: E402
import e2_fair_tear_v53 as E2  # noqa: E402
import final_v56 as F  # noqa: E402
import gpu_v48 as G48  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402
import score_v55 as S55  # noqa: E402
import step4_score_v48 as S48  # noqa: E402
import step4_score_v49 as V1  # noqa: E402
import step4_score_v49_v3 as V3  # noqa: E402
import tear_v56 as TV  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import log_v44 as L44  # noqa: E402
from s1a import step4_gt as SG  # noqa: E402
from s1a import step4_score_v43 as SC43  # noqa: E402

VARIANT = "ARMg"                                      # Step 4 variant of every final run (gpu_v51.VARIANT)
SETS = S55.SETS                                       # dev50, dev50b (the sets with a local scorer); dev50c comes from the adapter
ALL_SETS = (*SETS, "dev50c")
PARTS = {"ours": "ours", "noex": "ablation/noex", "loop1": "ablation/loop1"}
NOT_RUN = "not run"
STEP4_KEYS = ("tables", "table_f1", "grouping_f1", "gt_placed", "pk_b")
ROW_KEYS = ("found_off", "found_on", "gold_off", "gold_on", "cols", "wrong", "roles", "chains_n", *STEP4_KEYS)
NAN = float("nan")


# ---------------------------------------------------------------- layout
def find_parts(root):
    """{part: {set: set folder}} where the set folder holds ctxsplit/ and step4_ARMg (its parent is the folder with cost.json). Legacy roots
    (<root>/s4/<run>/<set>) give one part per run."""
    root = Path(root)
    if (root / "s4").is_dir():
        return {run: {dev: d / dev for dev in SETS if (d / dev).is_dir()} for run, d in S55.find_runs(root).items()}
    out = {}
    for part, sub in PARTS.items():
        sets = {dev: root / sub / dev / dev for dev in SETS if (root / sub / dev / dev).is_dir()}
        out[part] = {dev: d for dev, d in sets.items() if (d / "ctxsplit" / "final_columns.json").exists() or (d / f"step4_{VARIANT}").exists()}
    return out


# ---------------------------------------------------------------- found L2 (loop 1 + 2)
METHOD_REAL = "span, own loop 2"
METHOD_FROZEN = "span + frozen loop 2 + human check"
METHOD_LOOP1 = "span, loop 1 only"


def has_real_loop2(set_dir, dev):
    """True when the run holds its own loop-2 files (written by loop2_v57 through final_v56): loop2/evidence/clusters.json and rename/w2/<dev>/
    merged_columns.json. Such a run is scored with the span rule on its own loop-2 columns (dev50c_score_v57.found_l2), without the frozen
    v4.7 / v4.9 loop-2 finds and the human check of c3_score_v51."""
    set_dir = Path(set_dir)
    return (set_dir / "loop2" / "evidence" / "clusters.json").exists() and (set_dir.parent / "rename" / "w2" / dev / "merged_columns.json").exists()


def own_emap(set_dir, dev):
    """{run entity key: (stage-1 id, GT entity, share)} of the run's own entities.json (mainclaim_v46.entity_map)."""
    import mainclaim_v46 as M46
    return M46.entity_map(dev, B.read_json(Path(set_dir) / "entities.json"))


def frozen_scores(set_dir, dev, work):
    """{taxi rule: c3_score_v51.score dict} of one set folder (frozen loop-2 finds + human check), or None without final columns."""
    p = set_dir / "ctxsplit" / "final_columns.json"
    if not p.exists():
        return None
    final = C3.read_final(p, dev)
    return {taxi: C3.score(final, dev, taxi, work) for taxi in (False, True)}


def span_scores(set_dir, dev, work):
    """{taxi rule: dict(found, cols, wrong)} by dev50c_score_v57.found_l2 (span rule on the ctxsplit columns + the run's own loop-2 columns)."""
    import dev50c_score_v57 as D50
    emap = own_emap(set_dir, dev)
    out = {}
    for taxi in (False, True):
        found, _n, kinds, cols = D50.found_l2(set_dir, work, emap, taxi, dev)
        out[taxi] = {"found": found, "cols": cols, "wrong": kinds["dup"] + kinds["other"]}
    return out


def found_scores(set_dir, dev, work):
    """(scores {taxi rule: dict with found, cols, wrong}, method) of one set folder; (None, METHOD_FROZEN) without final columns. A run with real
    loop 2 gets the span method, anything else (wf_v55 roots) the c3_score_v51 method."""
    if not (set_dir / "ctxsplit" / "final_columns.json").exists():
        return None, METHOD_FROZEN
    if has_real_loop2(set_dir, dev):
        return span_scores(set_dir, dev, work), METHOD_REAL
    return frozen_scores(set_dir, dev, work), METHOD_FROZEN


def roles(found):
    return [a for a in S55.ROLE_ATTRS if a in found]


# ---------------------------------------------------------------- Step 4
def step4_metrics(df):
    """Main view (Y1 rule) means over the finished chains + chains finished (distinct seeds) of one set's step4_score_v48.rows frame."""
    out = {"chains_n": 0, **dict.fromkeys(STEP4_KEYS, NAN)}
    if df.empty or "finished" not in df:
        return out
    fin = df[df["finished"].astype(bool)]
    out["chains_n"] = int(fin["seed"].nunique())
    ok = fin[fin["gt_view"] == S48.VIEW].to_dict("records") if len(fin) else []
    for key, src in (("tables", "tables"), ("table_f1", "table_f1"), ("grouping_f1", "grouping_f1"), ("gt_placed", "gt_columns_placed"),
                     ("pk_b", "pk_right_b")):
        vals = [S48.share(r, src) for r in ok]
        vals = [v for v in vals if pd.notna(v)]
        out[key] = sum(vals) / len(vals) if vals else NAN
    return out


def step4_part(gt, names, part, dev, set_dir, work):
    """step4_metrics of one set folder. Scored as g5_score_v50: loop-2 columns with L2 ids (step4_score_v49.prepare). A run with real loop 2
    (has_real_loop2) reads its own loop-2 files (dev50c_score_v57.own_files) and uses the "spans" view; otherwise the frozen files and the
    "spans+hc" view; a folder without loop-2 columns in its score map (the loop-1 ablation) is scored without L2 ids. (metrics, l2_view, status)."""
    folder = set_dir / f"step4_{VARIANT}"
    if not (folder / "final" / "status.json").exists():
        return {"chains_n": 0, **dict.fromkeys(STEP4_KEYS, NAN)}, "-", NOT_RUN
    variants = {VARIANT: set_dir.parent}
    real = has_real_loop2(set_dir, dev)
    view = "spans" if real else V3.MAIN          # real loop 2: columns labelled from the run's own files, no human-check fallback
    with contextlib.ExitStack() as st:
        st.enter_context(F.only_sets(dev))
        if real:
            import dev50c_score_v57 as D50
            st.enter_context(D50.own_files(set_dir, work / "own" / part, dev, own_emap(set_dir, dev)))
        run = G48.SETS[dev]
        try:
            prep = {dev: V1.prepare(dev, run, names, variants, work / "l2map" / part)}
            opts = V1.opts_for(prep, view, work / "l2map" / part)
            df = S48.rows(gt, opts=opts, variants=variants)
            df = V1.placement(gt, prep, df, opts, variants, V3.hotel_entities(prep))
        except ValueError:
            df, view = S48.rows(gt, variants=variants), "no L2 ids"
    return step4_metrics(df), view, "ok"


# ---------------------------------------------------------------- table 1: ours / ablation rows
def part_rows(parts, gt, names, work, ref):
    """({(part, set): row dict}, {(part, set): found set, taxi on}, role rows). A part without a set folder has no row."""
    rows, sets_on, roles_csv = {}, {}, []
    for part, sets in parts.items():
        for dev, d in sets.items():
            fs, method = found_scores(d, dev, work / part)
            m, view, status = step4_part(gt, names, part, dev, d, work)
            row = {"part": part, "set": dev, "found_method": method if fs else "-", "step4_status": status, "step4_l2_view": view, **m}
            if fs:
                on, off = fs[True], fs[False]
                gold = {t: sum(len(v) for v in R0.gold_lists(dev, t).values()) for t in (False, True)}
                have, rf = roles(on["found"]), ref[dev, True]["found"] if ref else None
                row.update(found_off=len(off["found"]), found_on=len(on["found"]), gold_off=gold[False], gold_on=gold[True], cols=on["cols"],
                           wrong=on["wrong"], roles=len(have), roles_total=len(S55.ROLE_ATTRS))
                if rf is not None:
                    row["roles_lost_vs_ref"] = "; ".join(x for x in S55.ROLE_ATTRS if x in rf and x not in on["found"])
                    row["roles_gained_vs_ref"] = "; ".join(x for x in S55.ROLE_ATTRS if x in on["found"] and x not in rf)
                sets_on[part, dev] = set(on["found"])
                roles_csv += [{"part": part, "set": dev, "attribute": a, "found": a in on["found"], "found_ref": None if rf is None else a in rf}
                              for a in S55.ROLE_ATTRS]
            rows[part, dev] = row
    if "loop1" in parts and "ours" in parts:      # loop 1 only: found = the span finds of loop 1 on ours' columns (the same columns)
        for dev in parts["loop1"]:
            fs = frozen_scores(parts["ours"].get(dev, Path("none")), dev, work / "loop1")
            if fs:
                row = rows["loop1", dev]
                row.update(found_method=METHOD_LOOP1, found_off=len(fs[False]["loop1"]), found_on=len(fs[True]["loop1"]), gold_off=rows["ours", dev]["gold_off"],
                           gold_on=rows["ours", dev]["gold_on"], cols=fs[True]["cols"], wrong=fs[True]["wrong"])
                sets_on["loop1", dev] = set(fs[True]["loop1"])
    return rows, sets_on, roles_csv


def dev50c_row(root):
    """(row dict, found set or None) of dev50c through worker A's adapter, or a "not run" row (no module, no <root>/dev50c)."""
    row = {"part": "ours", "set": "dev50c", "found_method": "-", "step4_status": NOT_RUN}
    if not (Path(root) / "dev50c").is_dir():
        return row, None
    try:
        import dev50c_score_v57 as D50
    except ImportError:
        return row, None
    res = dict(D50.score_dev50c(root))
    found = res.pop("found_on_set", None)
    return {**row, "found_method": METHOD_REAL, "step4_status": "ok", **{k: v for k, v in res.items() if k in ROW_KEYS}}, found


# ---------------------------------------------------------------- TEAR
def tear_file(tear_dir, dev):
    return Path(tear_dir) / f"conversation_{dev}" / f"te_tearstar_L{TV.LEVEL}_s{TV.SEED}.jsonl"


def tear_scores(tear_dir, out):
    """{set: {taxi: dict(gold, span, human, cols)}} for the sets with a TEAR* output file (d4_tear_v52.score_tear, as d4_tear_v52.main)."""
    todo = [dev for dev in ALL_SETS if tear_dir and tear_file(tear_dir, dev).exists()]
    if not todo:
        return {}
    from s1a import gt_ext as G
    import mainclaim_v41 as MCS
    spans, _ = MCS.load_spans(MCS.SPANS)
    tear_map = json.loads(MCS.TEAR_MAP.read_text(encoding="utf-8"))
    db_idx = G.db_index(G.load_db(MCS.DB)) if MCS.DB.exists() else None
    sheets = out / "tear_sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    res = {}
    for dev in todo:
        rows = D4.read_jsonl(tear_file(tear_dir, dev))
        for taxi in (False, True):
            rule = "on" if taxi else "off"
            sheet_path = sheets / f"human_check_tear_{dev}_{rule}.csv"
            try:
                gold, span, _cand, human, cols, sheet, key = D4.score_tear(rows, dev, taxi, spans, tear_map, db_idx, sheet_path)
            except Exception as e:      # dev50c needs the sealed-set scorer setup (adapter of workers A / B): shown in the table, not hidden
                res.setdefault(dev, {})[taxi] = {"error": f"{type(e).__name__}: {e}"[:160]}
                continue
            sheet.to_csv(sheet_path, index=False, encoding="utf-8", lineterminator="\n")
            res.setdefault(dev, {})[taxi] = {"gold": gold, "found": span | human, "columns": len(cols)}
    return res


def tear_vs_ours(ours, tear):
    """tear_vs_ours rows: found L2 (k/n) of ours and TEAR*, taxi rule off / on, per set."""
    out = []
    for o in ours:
        dev = o["set"]
        r = {"set": dev, "ours_off": o["found_l2_taxi_off"], "ours_on": o["found_l2_taxi_on"]}
        t = tear.get(dev)
        for taxi in (False, True):
            k = "on" if taxi else "off"
            s = (t or {}).get(taxi)
            if s is None:
                r[f"tear_{k}"] = NOT_RUN
            elif "error" in s:
                r[f"tear_{k}"] = "error: " + s["error"]
            else:
                r[f"tear_{k}"] = cell_kn(len(s["found"]), sum(len(v) for v in s["gold"].values()))
        r["tear_columns"] = (t or {}).get(True, {}).get("columns", NOT_RUN)
        out.append(r)
    return out


def overlap_rows(sets_on, tear, dev50c_found):
    """Per set and group (all gold L2 / inside / outside TEAR's 35 names): both / ours only / TEAR only / neither, taxi rule on."""
    lv = json.loads(E2.LEVELS.read_text(encoding="utf-8"))
    full = set(lv["full_schema"])
    out = []
    for dev in ALL_SETS:
        s = (tear.get(dev) or {}).get(True)
        mine = sets_on.get(("ours", dev), dev50c_found if dev == "dev50c" else None)
        if not s or "error" in s or mine is None:
            out.append({"set": dev, "group": "all", "status": NOT_RUN if not s else "error" if "error" in s else "ours set not available"})
            continue
        ov = pd.DataFrame([{"set": dev, "entity": e, "attribute": a, "ours_found": a in mine, "tear_found": a in s["found"]}
                           for e, attrs in s["gold"].items() for a in attrs])
        g = E2.group_rows(ov, full, set())
        names = {"all gold L2": "all", "in TEAR's 35 names": "inside TEAR's 35", "outside TEAR's 35": "outside TEAR's 35"}
        for grp, d in g.groupby("group", sort=False):
            if grp in names:
                kind = d.apply(lambda r: "both" if r.ours_found and r.tear_found else "ours only" if r.ours_found
                               else "TEAR only" if r.tear_found else "neither", axis=1).value_counts()
                out.append({"set": dev, "group": names[grp], "n": len(d), **{k: int(kind.get(k, 0)) for k in ("both", "ours only", "TEAR only", "neither")},
                            "status": "ok"})
    return out


# ---------------------------------------------------------------- ablation
def ablation_rows(rows):
    """ours, noex, loop1 rows per set, each followed by its delta row against ours (numeric columns; "not run" when a side is missing)."""
    num = ("found_off", "found_on", "cols", "wrong", "roles", "chains_n", *STEP4_KEYS)
    out = []
    for dev in SETS:
        base = rows.get(("ours", dev))
        for part in PARTS:
            r = rows.get((part, dev))
            if r is None:
                out.append({"set": dev, "row": part, "step4_status": NOT_RUN})
                continue
            out.append({"set": dev, "row": part, **{k: r.get(k, NAN) for k in (*num, "found_method", "step4_l2_view")}, "step4_status": r["step4_status"]})
            if part != "ours":
                ok = base is not None and r["step4_status"] == "ok" and base["step4_status"] == "ok"
                out.append({"set": dev, "row": f"{part} minus ours", "step4_status": "ok" if ok else NOT_RUN,
                            **({k: round(float(r.get(k, NAN)) - float(base.get(k, NAN)), 4) for k in num} if base is not None else {})})
    return out


# ---------------------------------------------------------------- cost
def unguided_of(c, stage, dev):
    u = (c.get("unguided") or {}).get(stage, {}).get(dev)
    return u.get("unguided") if isinstance(u, dict) else u


def cost_rows(parts, rows):
    """One row per part, set and stage of <set folder parent>/cost.json (+ an `all stages` row), with the chains n/3 of the part and set."""
    out = []
    for part, sets in parts.items():
        for dev, d in sets.items():
            chains, p = f"{rows[part, dev]['chains_n']}/{len(G48.SEEDS)}", d.parent / "cost.json"
            if not p.exists():
                out.append({"part": part, "set": dev, "stage": "all", "chains_finished": chains, "status": "no cost.json"})
                continue
            c = B.read_json(p)
            stages = [(s, v[dev]) for s, v in c.items() if s != "unguided" and isinstance(v, dict) and dev in v]
            out += [{"part": part, "set": dev, "stage": s, "calls": v["calls"], "prompt_tokens": v["prompt_tokens"], "output_tokens": v["output_tokens"],
                     "unguided": unguided_of(c, s, dev), "chains_finished": chains, "status": "ok"} for s, v in stages]
            tot = {k: sum(v[k] for _, v in stages) for k in ("calls", "prompt_tokens", "output_tokens")}
            ug = [unguided_of(c, s, dev) for s, _ in stages]
            out.append({"part": part, "set": dev, "stage": "all stages", **tot, "unguided": None if None in ug else sum(ug), "chains_finished": chains,
                        "status": "ok"})
    return out


def n300_row(root):
    """Step 4 at 300 dialogues: chains n/3, tables per finished chain, calls and tokens of the cached rows, unguided rows."""
    d = Path(root) / "n300" / "step4"
    p = d / "final" / "status.json"
    if not p.exists():
        return {"set": "n300", "stage": "step4", "chains_finished": f"0/{len(G48.SEEDS)}", "status": NOT_RUN}
    chains = [r for r in B.read_json(p) if r.get("kind", "main") == "main"]
    ok = [r for r in chains if r["ok"]]
    t = L44.call_totals([r for r in L44.call_rows(d) if r["prompt_tokens"] is not None])
    ug = B.read_json(d / "unguided.json") if (d / "unguided.json").exists() else None
    return {"set": "n300", "stage": "step4", "chains_finished": f"{len(ok)}/{len(G48.SEEDS)}", "tables": sum(r["tables"] for r in ok) / len(ok) if ok else NAN,
            "calls": t["calls"], "prompt_tokens": t["prompt_tokens"], "output_tokens": t["output_tokens"], "unguided": None if ug is None else ug["unguided"],
            "status": "ok"}


# ---------------------------------------------------------------- output
def cell_kn(k, n):
    return "-" if k is None or pd.isna(k) else f"{int(k)}/{int(n)}"


def with_cells(r):
    """A row with the k/n cells of found L2 and the chains n/3 next to the numbers."""
    return {**r, "found_l2_taxi_off": cell_kn(r.get("found_off"), r.get("gold_off")), "found_l2_taxi_on": cell_kn(r.get("found_on"), r.get("gold_on")),
            "chains_finished": f"{r.get('chains_n', 0)}/{len(G48.SEEDS)}"}


def ours_table(rows, dev50c):
    """ours.csv rows: one per set (dev50c from the adapter). A legacy root (wf_v5.5 runs) lists every run's rows instead."""
    if dev50c is None:
        return [with_cells(r) for r in rows.values()]
    return [with_cells(dev50c if dev == "dev50c" else rows.get(("ours", dev), {"part": "ours", "set": dev, "step4_status": NOT_RUN})) for dev in ALL_SETS]


def md_num(v):
    """A number for the markdown tables: whole numbers without decimals, others with 3, NaN / None as "-"."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "-"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(int(v)) if float(v).is_integer() else f"{v:.3f}"
    return v


def md_table(rows, cols):
    df = pd.DataFrame(rows)
    df = df.reindex(columns=[c for c in cols if c in df]).astype(object).map(md_num)
    return df.to_markdown(index=False)


OURS_COLS = ["part", "set", "found_l2_taxi_on", "found_l2_taxi_off", "cols", "wrong", "roles", "chains_finished", "tables", "table_f1", "grouping_f1",
             "gt_placed", "pk_b", "found_method", "step4_l2_view", "step4_status"]


def to_csv(rows, path):
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def write_md(path, root, tables, ref):
    ours, ab, ov, tv, cost, n300 = (tables[k] for k in ("ours", "ablation", "overlap", "tear_vs_ours", "cost", "n300"))
    md = [f"# Final tables of {root}", "",
          "Found L2, taxi rule on / off; cols and wrong cols with the taxi rule on. Method per row in `found_method`: "
          f"`{METHOD_REAL}` = runs with real loop 2: span rule on the ctxsplit columns + the run's own loop-2 columns, NO human check "
          "(dev50c_score_v57.found_l2; comparable across dev50, dev50b, dev50c); "
          f"`{METHOD_FROZEN}` = older roots such as wf_v55 (r0_taxi_v51.found_l2; NOT comparable with the first); `{METHOD_LOOP1}` = loop-1 ablation. "
          "Roles lost / gained are against the reference run, whose method is the frozen one. Step 4: main view (Y1 rule; view in `step4_l2_view`: "
          "`spans` = real loop 2 labelled from the run's own files, `spans+hc` = frozen files), mean over the finished chains; chains finished n/3 = seeds 0-2 that ran to the end; GT placed = share of GT columns "
          "placed; PK = primary keys right, rule b. `not run` = the part is missing in the root.", "",
          "## 1. Ours", "", md_table(ours, OURS_COLS), "",
          f"Roles = found of the {len(S55.ROLE_ATTRS)} attributes of c3_score_v51.ROLE_PAIRS (taxi rule on); per attribute, lost / gained against "
          f"{ref}: `role_table.csv`. Lost / gained in the table below.", "",
          md_table([r for r in ours if "roles_lost_vs_ref" in r], ["part", "set", "roles_lost_vs_ref", "roles_gained_vs_ref"]) or "", "",
          "## 2. TEAR vs ours", "", "Found L2 (k/gold), TEAR* = the final TEAR level 3 + recommendation output scored like ours (d4_tear_v52).", "",
          md_table(tv, ["set", "ours_on", "tear_on", "ours_off", "tear_off", "tear_columns"]), "",
          "Overlap (taxi rule on; both / ours only / TEAR only / neither), inside and outside TEAR's 35 attribute names:", "",
          md_table(ov, ["set", "group", "n", "both", "ours only", "TEAR only", "neither", "status"]), "",
          "## 3. Ablations (deltas against ours, same metrics)", "",
          "Loop 1 only: found L2 = the loop-1 span finds of ours' columns (no loop 2, no human check); cols / wrong are ours'. "
          "Loop 1 only is scored without L2 ids (it has no loop-2 columns).", "",
          md_table(ab, ["set", "row", "found_on", "found_off", "cols", "wrong", "roles", "chains_n", "tables", "table_f1", "grouping_f1", "gt_placed",
                        "pk_b", "found_method", "step4_l2_view", "step4_status"]), "",
          "`chains_n` = chains finished out of 3.", "",
          "## 4. Cost", "", "Calls and tokens per part, set and stage (cost.json; rows assembled by code are not calls). unguided = rows answered without "
          "guided decoding (cost.json `unguided`).", "",
          md_table(cost, ["part", "set", "stage", "calls", "prompt_tokens", "output_tokens", "unguided", "chains_finished", "status"]), "",
          "Step 4 at 300 dialogues:", "",
          md_table([n300], ["set", "stage", "chains_finished", "tables", "calls", "prompt_tokens", "output_tokens", "unguided", "status"]), ""]
    Path(path).write_text("\n".join(md), encoding="utf-8", newline="\n")
    return "\n".join(md)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--tear", type=Path, help="TEAR results folder (conversation_<set>/te_tearstar_L3_s0.jsonl); default <root>/tear/results")
    ap.add_argument("--ref", type=Path, default=S55.REF, help="reference run of the role table (default results/wf_v51/c3)")
    ap.add_argument("--out", type=Path, help="output folder (default <root>/score_final)")
    a = ap.parse_args(argv)
    root, out = a.root, a.out or a.root / "score_final"
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    tear_dir = a.tear or (root / "tear" / "results" if (root / "tear" / "results").is_dir() else None)
    parts = find_parts(root)
    ref = S55.scores(a.ref, work / "ref") if (a.ref / SETS[0] / "ctxsplit" / "final_columns.json").exists() else None
    gt = SC43.load_gt(ROOT)
    names = SG.gt_names(gt)
    rows, sets_on, role_rows = part_rows(parts, gt, names, work, ref)
    legacy = (root / "s4").is_dir()
    d50c, d50c_found = (None, None) if legacy else dev50c_row(root)
    ours = ours_table(rows, d50c)
    tear = tear_scores(tear_dir, out)
    tables = {"ours": ours, "roles": role_rows, "tear_vs_ours": tear_vs_ours(ours, tear),
              "overlap": overlap_rows(sets_on, tear, d50c_found), "ablation": ablation_rows(rows) if not legacy else [],
              "cost": cost_rows(parts, rows), "n300": n300_row(root)}
    for name, fname in (("ours", "ours"), ("roles", "role_table"), ("tear_vs_ours", "tear_vs_ours"), ("overlap", "tear_overlap"), ("ablation", "ablation"),
                        ("cost", "cost")):
        to_csv(tables[name], out / f"{fname}.csv")
    to_csv([tables["n300"]], out / "n300.csv")
    print(write_md(out / "final_tables.md", root, tables, a.ref))


if __name__ == "__main__":
    main()
