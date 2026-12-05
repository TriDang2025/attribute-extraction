"""wf_v5.7 M2: the dev50c scorer. Gold is read here and nowhere else (pipeline modules never open it: test_dev50c_v57.py).

score_dev50c(root) -> dict for score_final.py (keys: found_off, found_on, gold_off, gold_on, cols, wrong, roles, chains_n, tables, table_f1,
grouping_f1, gt_placed, pk_b, found_on_set). root = the final root; the run is root/dev50c/ours/dev50c (dev50c_v56.pipeline).
Gold: results/wf_v50/g0 (the wf_v5.0 G0 build, in git): gt/gt_levels.csv and graph_v22_dev50c/{gold_attrs.txt, spans/mentions.csv}.
- The server's Step 1a-2 may not give the same mentions as the laptop G0 export (CPU GLiNER). aligned_gt_levels() maps the gold labels onto the
  run's mention ids by (dialogue, char start, char end); identical tables are used as they are. A run mention with no gold twin has no label.
- Found L2 = the span rule of the main-claim scorer (mainclaim_v41.run, mainclaim_v46.entity_map / handover, found = purity 0.6 / coverage 0.10)
  on the context-split columns plus the new loop-2 columns of the run (after F1-F4), taxi rule off / on (r0_taxi_v51.rule). NO human check
  (dev50 / dev50b numbers in the old scorers add one); so dev50c found L2 is a span-only count, a little lower by construction.
- Step 4 = score_final.step4_part (step4_score_v48.rows + step4_score_v49 with L2 ids, main view) with dev50c registered; the loop-2 columns are
  labelled from the run's own files (loop2_v57.scorer_inputs), "spans" view (no human-check fallback).
"""
import contextlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import c3_score_v51 as C3  # noqa: E402
import final_v56 as F  # noqa: E402
import gpu_v48 as G48  # noqa: E402
import loop2_v57 as L57  # noqa: E402
import m5_hooks_v57 as HK  # noqa: E402
import mainclaim_v41 as MCS  # noqa: E402
import mainclaim_v46 as M46  # noqa: E402
import mainclaim_v49 as M49  # noqa: E402
import r0_taxi_v51 as R0  # noqa: E402
import replay_v48 as R48  # noqa: E402
import score_v4 as SCR  # noqa: E402
import step4_score_v49 as V1  # noqa: E402
from s1a import batch_v4 as B  # noqa: E402
from s1a import mainclaim_v41 as MC  # noqa: E402
from s1a import step4_gt as SG  # noqa: E402
from s1a import step4_inputs as I  # noqa: E402
from s1a import step4_score_v43 as SC43  # noqa: E402

DEV = "dev50c"
G0 = ROOT / "results" / "wf_v50" / "g0"
GOLD = {"gt_levels": G0 / "gt" / "gt_levels.csv", "export": G0 / "graph_v22_dev50c"}
KEY = ["dialogue_id", "char_start", "char_end"]
FOUND = "ours"


def _mentions(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, usecols=["mention_id", *KEY])


def aligned_gt_levels(run_mentions, gold_mentions, gt_levels, out):
    """Path of a gt_levels csv whose mention ids are the run's: `gt_levels` itself when the two mention tables agree row for row on
    (mention_id, dialogue, char span), else a copy written to `out` with each gold row moved to the run mention at the same span."""
    run, gold = _mentions(run_mentions), _mentions(gold_mentions)
    if run.equals(gold):
        return Path(gt_levels)
    gt = pd.read_csv(gt_levels, dtype=str, keep_default_na=False)
    twin = run.merge(gold.rename(columns={"mention_id": "gold_id"}), on=KEY, how="left").drop_duplicates("mention_id")
    base = gt.set_index("mention_id")
    empty = {c: "" for c in base.columns}
    rows = [{"mention_id": r.mention_id, **(base.loc[r.gold_id].to_dict() if isinstance(r.gold_id, str) and r.gold_id in base.index else empty)}
            for r in twin.itertuples()]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=list(gt.columns)).to_csv(out, index=False, encoding="utf-8", lineterminator="\n")
    return Path(out)


@contextlib.contextmanager
def own_files(set_dir, work, dev, emap):
    """The scorer's frozen-file inputs point at the run's own files, inside the block (any dev): step4_score_v49.W1 = a scratch folder with the run's
    entity_map.json and an empty human-check key, no frozen handover (step4_inputs.load_handover), loop-2 files of the run (loop2_v57.scorer_inputs)."""
    w1 = Path(work) / "w1"
    (w1 / dev).mkdir(parents=True, exist_ok=True)
    B.write_json(w1 / dev / "entity_map.json", {k: {"stage1": v[0], "gt_entity": v[1], "share": v[2]} for k, v in emap.items()})
    pd.DataFrame(columns=["id", "source", "item_id", "name_match"]).to_csv(w1 / dev / "human_check_key.csv", index=False)
    old = (V1.W1, I.load_handover)
    V1.W1, I.load_handover = w1, lambda *a, **k: {}
    try:
        with L57.scorer_inputs(set_dir):
            yield
    finally:
        V1.W1, I.load_handover = old


@contextlib.contextmanager
def registered(set_dir, work, dev=DEV, gold=None):
    """dev50c as a set of the scorer modules (gold from `gold`, default GOLD), restored after: gpu_v48 SETS, GT_LEVELS (aligned to the run's mention
    ids), gold_attrs.txt of the run folder, RUN_OF tables, no frozen handover / W1 files, loop-2 files of the run. set_dir = <ours>/<dev>."""
    sb = HK.sandbox_name()                             # DEV50C_SANDBOX (laptop test): dev50b gold, never the dev50c gold
    if sb:
        HK.check_sandbox(True)
        gold = gold or HK.sandbox_gold(sb)
        HK.assert_no_dev50c(*gold.values())
    gold = gold or GOLD
    work = Path(work)
    run_dir = ROOT / "results" / f"graph_v22_{dev}"
    gt = aligned_gt_levels(run_dir / "spans" / "mentions.csv", Path(gold["export"]) / "spans" / "mentions.csv", gold["gt_levels"], work / "gt_levels.csv")
    (run_dir / "gold_attrs.txt").write_text((Path(gold["export"]) / "gold_attrs.txt").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    keys = B.read_json(Path(set_dir) / "entities.json")
    old = (dict(I.GT_LEVELS), dict(M46.RUN_OF), dict(R48.RUN_OF), dict(MC.STEP3_FOUND), V1.W1, I.load_handover, dict(SCR.GT_LEVELS))
    I.GT_LEVELS[dev] = SCR.GT_LEVELS[dev] = str(gt)
    M46.RUN_OF[dev], R48.RUN_OF[dev], MC.STEP3_FOUND[dev] = dev, dev, (0, 0)
    try:
        emap = M46.entity_map(dev, keys)
        with F.only_sets(extra={dev: dev}), own_files(set_dir, work, dev, emap):
            yield emap
    finally:
        I.GT_LEVELS.clear(), I.GT_LEVELS.update(old[0])
        M46.RUN_OF.clear(), M46.RUN_OF.update(old[1])
        R48.RUN_OF.clear(), R48.RUN_OF.update(old[2])
        MC.STEP3_FOUND.clear(), MC.STEP3_FOUND.update(old[3])
        V1.W1, I.load_handover = old[4], old[5]
        SCR.GT_LEVELS.clear(), SCR.GT_LEVELS.update(old[6])


def found_l2(set_dir, work, emap, taxi, dev=DEV):
    """(found set, gold count, column rows kinds, column count) of the span rule on the context-split columns + new loop-2 clusters of the run."""
    from collections import Counter

    import g3_nojoin_v50 as G3
    set_dir, d = Path(set_dir), Path(work) / ("on" if taxi else "off")
    final = B.read_json(set_dir / "ctxsplit" / "final_columns.json")[M46.RUN_OF.get(dev, dev)]
    handover, mt, labels, gold = MC.load_set(dev)
    with R0.rule(taxi):
        gold = MC.load_set(dev)[3]
        ho = M46.handover(final, emap)
        d.mkdir(parents=True, exist_ok=True)
        clusters = B.read_json(set_dir / "loop2" / "evidence" / "clusters.json")
        new = {cid for cs in B.read_json(set_dir.parent / "rename" / "w2" / dev / "columns_l2.json").values() for c in cs
               if c.get("status") == "new" for cid in c["clusters"]}
        keep = {emap[k][0] for k in emap if emap[k][1] in (*M46.GOLD_ENTITIES, *(["taxi"] if taxi else []))}
        rows = [{**c, "entity": c["stage1_entity"]} for c in (clusters.get("clusters") if isinstance(clusters, dict) else clusters)
                if c["id"] in new and c["stage1_entity"] in keep]
        B.write_json(d / "loop2_clusters.json", rows)
        MCS.run(dev, d / "loop2_clusters.json", None, MCS.SPANS, d / "mc", handover=ho)
        with patch.object(M49, "W1", d / "mc"):
            marks, _ = M49.found_marks(dev)
        _, krows = G3.score(final, emap, mt, labels, gold)
    kinds = Counter(r["kind"] for r in krows)
    return set(marks["loop2"]), sum(len(v) for v in gold.values()), kinds, len(krows)


def score_dev50c(root, dev=DEV, gold=None):
    """The dict of the module doc. Raises FileNotFoundError when the run is not there. In the DEV50C_SANDBOX test the run folder is the sandbox's
    (m5_hooks_v57 junction) and the gold is dev50b's."""
    sb = HK.sandbox_name()
    if sb is None:
        return _score(root, dev, gold)
    HK.check_sandbox(True)
    with HK.sandbox_session(root, sb):
        return _score(root, dev, gold)


def _score(root, dev, gold):
    set_dir = Path(root) / "dev50c" / "ours" / dev
    if not (set_dir / "ctxsplit" / "final_columns.json").exists():
        raise FileNotFoundError(f"{set_dir}/ctxsplit/final_columns.json: dev50c has not run")
    work = Path(root) / "dev50c" / "score_work"
    import score_final as SF
    with registered(set_dir, work, dev, gold) as emap:
        res = {}
        for taxi in (False, True):
            found, n, kinds, cols = found_l2(set_dir, work, emap, taxi, dev)
            res[taxi] = (found, n, kinds, cols)
        gt_names = SG.gt_names(SC43.load_gt(ROOT))
        m, _view, _status = SF.step4_part(SC43.load_gt(ROOT), gt_names, FOUND, dev, set_dir, work)
    on, off = res[True], res[False]
    role_attrs = [a for pair in C3.ROLE_PAIRS for a in pair]
    return {"found_off": len(off[0]), "found_on": len(on[0]), "gold_off": off[1], "gold_on": on[1], "cols": on[3],
            "wrong": on[2]["dup"] + on[2]["other"], "roles": sum(a in on[0] for a in role_attrs),
            "chains_n": int(m["chains_n"]), "tables": m["tables"], "table_f1": m["table_f1"], "grouping_f1": m["grouping_f1"],
            "gt_placed": m["gt_placed"], "pk_b": m["pk_b"], "found_on_set": on[0]}
