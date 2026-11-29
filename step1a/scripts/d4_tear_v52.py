"""wf_v5.2 D4: score a TEAR output exactly like our pipeline today (found L2 with the human-check rule, taxi rule off / on), plus the
overlap table with v5.1. CPU only, no TEAR run.

python scripts/d4_tear_v52.py [--tear dev50=<te_tear.jsonl> --tear dev50b=<...>] [--out results/wf_v52/d4]
  no --tear for a set = the gold-as-TEAR test: TEAR's own gold tables of the set (tear/data/conversation/pool.jsonl rows of the set's ids)
  written in TEAR's output format to <out>/fake_<set>.jsonl. This is TEAR's ceiling under the scorer (wf_v4.1 dry run: 28/40 | 28/41).
-> <out>/{tear_<set>_<rule>.csv (one row per gold attribute: tear span / name-match candidate / ours), tear_cols_<set>_<rule>.csv,
   human_check_tear_<set>_<rule>.csv + key, overlap.csv (counts), overlap_template.csv (per attribute: both / ours only / TEAR only /
   neither), d4_scores.csv, old_run_check.txt}

Adapter = the existing wf_v3.6 / v4.1 path, no new mapping: score_tear_v36.score (each TEAR header = one column; cells value-matched to the
MultiWOZ 2.2 spans of the same dialogue, column label = majority (domain, slot)) -> mainclaim_v41.tear_items (found = a column whose label
is a gold attribute of its entity; header domain -> entity, taxi -> its own entity under taxi_v51.taxi_scoring) -> the blind human-check
sheet of the new columns with the name match (mainclaim_v41.sheet_rows, same rule as ours: counts only when marked real).
Ours = v5.1 Step 3 + context split, found L2 as c3_score_v51 (span rule + v4.9 human check).
Gold labels are used only for scoring.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import d1_wrong_v52 as D1  # noqa: E402
import mainclaim_v41 as MCS  # noqa: E402
import score_tear_v36 as ST  # noqa: E402
from s1a import gt_ext as G  # noqa: E402
from s1a import mainclaim_v41 as M  # noqa: E402
from s1a import split as SP  # noqa: E402
from s1a import taxi_v51 as T  # noqa: E402
from s1a import tear_cols as TC  # noqa: E402

OUT = ROOT / "results" / "wf_v52" / "d4"
TEAR = ROOT.parent / "tear"
POOL = TEAR / "data" / "conversation" / "pool.jsonl"
OLD_RUN = TEAR / "results" / "conversation" / "te_tear_Lfull_s0.jsonl"
SPLIT_OF = {"dev50": ("dev", 50), "dev50b": ("dev50b", None)}


def read_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def fake_rows(set_name, out):
    """TEAR output rows {id, table} = TEAR's gold tables of the set's dialogues (written to out/fake_<set>.jsonl)."""
    ids = {G.dialogue_key(d["id"]) for d in SP.dialogues(*SPLIT_OF[set_name])}
    rows = [{"id": r["id"], "table": r["table"]} for r in read_jsonl(POOL) if G.dialogue_key(r["id"]) in ids]
    if len(rows) != len(ids):
        raise SystemExit(f"{set_name}: {len(rows)} pool rows for {len(ids)} ids")
    (out / f"fake_{set_name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return rows


def score_tear(rows, set_name, taxi, spans, tear_map, db_idx, sheet_path):
    """(gold {entity: [attr]}, found span set, name-match candidates {attr}, human found set, columns DataFrame, sheet, key)."""
    with T.taxi_scoring(taxi):
        gold = M.load_set(set_name)[3]
        cols, _, _, _ = ST.score(rows, spans, tear_map, db_idx, ())
        found, new, _ = M.tear_items(cols, M.tear_values(rows), gold)
        summ = [{"source": "tear", "found": found, "new": new}]
        sheet, key = M.sheet_rows(summ, gold, json.loads(M.NAME_MATCH.read_text(encoding="utf-8")))
        old = pd.read_csv(sheet_path, dtype=str, keep_default_na=False) if sheet_path.exists() else None
        sheet = M.merge_answers(sheet, old)
        answers = dict(zip(sheet["id"], sheet["real"].map(M.parse_real)))
        human = M.human_found(summ, key, answers).get("tear", {})
    span = {a for s in found.values() for a in s}
    cand = {r["name_match"] for r in key.to_dict("records") if r["name_match"]}
    return gold, span, cand - span, {a for s in human.values() for a in s}, cols, sheet, key


def ours(set_name, taxi):
    """found L2 of v5.1 (Step 3 + context split) and its wrong-column count, as c3."""
    s = C3.score(C3.variants(set_name)[D1.NEW], set_name, taxi, D1.WORK)
    return s["found"], s["wrong"]


def old_run_check():
    """Format check of the old TEAR reproduction output (200 test texts, Llama-3-8B, L4 2026-10-19): it parses with tear_cols.tear_cells and
    every header is a schema attribute. Test texts have no MultiWOZ 2.2 spans here, so it cannot be scored."""
    if not OLD_RUN.exists():
        return f"old run not found: {OLD_RUN}"
    rows = read_jsonl(OLD_RUN)
    cells = TC.tear_cells(rows)
    full = set(json.loads((TEAR / "data" / "conversation" / "levels.json").read_text(encoding="utf-8"))["full_schema"])
    heads = {h for _, h, _ in cells}
    return (f"{OLD_RUN.relative_to(TEAR.parent)}: {len(rows)} rows, {len(cells)} cells, {len(heads)} headers, "
            f"{len(heads - full)} outside the 35-attribute schema {sorted(heads - full)}; parse ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tear", action="append", default=[], help="<set>=<TEAR output .jsonl>; default: gold-as-TEAR test")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    given = dict(x.split("=", 1) for x in a.tear)
    spans, _ = MCS.load_spans(MCS.SPANS)
    tear_map = json.loads(MCS.TEAR_MAP.read_text(encoding="utf-8"))
    db_idx = G.db_index(G.load_db(MCS.DB)) if MCS.DB.exists() else None
    scores, overlap = [], []
    for set_name in SPLIT_OF:
        src = given.get(set_name)
        rows = read_jsonl(src) if src else fake_rows(set_name, out)
        for taxi in (False, True):
            rule = "on" if taxi else "off"
            sheet_path = out / f"human_check_tear_{set_name}_{rule}.csv"
            gold, span, cand, human, cols, sheet, key = score_tear(rows, set_name, taxi, spans, tear_map, db_idx, sheet_path)
            mine, wrong = ours(set_name, taxi)
            tear_all = span | human
            sheet.to_csv(sheet_path, index=False, encoding="utf-8", lineterminator="\n")
            key.to_csv(out / f"human_check_tear_key_{set_name}_{rule}.csv", index=False, encoding="utf-8", lineterminator="\n")
            cols.to_csv(out / f"tear_cols_{set_name}_{rule}.csv", index=False, encoding="utf-8", lineterminator="\n")
            per = []
            for ent, attrs in gold.items():
                for g in attrs:
                    t, o = g in tear_all, g in mine
                    per.append({"set": set_name, "taxi_rule": rule, "entity": ent, "attribute": g, "tear_span": g in span,
                                "tear_check_candidate": g in cand, "tear_found": t, "ours_found": o,
                                "group": "both" if t and o else "ours only" if o else "TEAR only" if t else "neither"})
            pd.DataFrame(per).to_csv(out / f"tear_{set_name}_{rule}.csv", index=False, encoding="utf-8", lineterminator="\n")
            overlap += per
            n = sum(len(v) for v in gold.values())
            kinds = cols["kind"].value_counts().to_dict() if "kind" in cols else {}
            scores.append({"set": set_name, "taxi_rule": rule, "source": src or "gold-as-TEAR test", "gold_n": n,
                           "tear_found_span": len(span), "tear_found_with_check": len(tear_all), "tear_check_candidates": len(cand),
                           "tear_columns": len(cols), "tear_new_columns": len(key), "tear_kinds": json.dumps(kinds),
                           "ours_found_L2": len(mine), "ours_wrong_cols": wrong})
    pd.DataFrame(scores).to_csv(out / "d4_scores.csv", index=False, encoding="utf-8", lineterminator="\n")
    ov = pd.DataFrame(overlap)
    ov.to_csv(out / "overlap_template.csv", index=False, encoding="utf-8", lineterminator="\n")
    ov.groupby(["set", "taxi_rule", "group"]).size().unstack(fill_value=0).reset_index().to_csv(
        out / "overlap.csv", index=False, encoding="utf-8", lineterminator="\n")
    (out / "old_run_check.txt").write_text(old_run_check() + "\n", encoding="utf-8", newline="\n")
    print(pd.DataFrame(scores).drop(columns=["source", "tear_kinds"]).to_string(index=False))
    print(pd.read_csv(out / "overlap.csv").to_string(index=False))
    print((out / "old_run_check.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
