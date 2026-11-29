"""wf_v5.2 D5: does a different Step 1a entity segmentation give the gold taxi mentions their own entity? LOOK ONLY, CPU only, nothing adopted.

python scripts/d5_taxi_probe_v52.py [--out results/wf_v53/e4] [--variants base,var_a,var_b,var_c]
  Re-runnable (wf_v5.3 E4): a variant whose <name>.csv and <name>_ent.csv exist is read back, not recomputed; variants.csv is written once
  all four exist. Each variant prints its run time.
  -> <out>/base.csv, var_a.csv, var_b.csv, var_c.csv (one row per predicted segment-entity), <out>/variants.csv (one row per variant)
An entity here = a k-means cluster (k=5, seed 42) of the segment vectors (s1a/mentions._spans); a mention takes the cluster of the segment that
holds its start char. Only the segmentation changes: the mentions are those of results/graph_v22_dev50/spans/mentions.csv, GT = ent_L2 of
step4_inputs.GT_LEVELS["dev50"]. Segments = plug_in.segments (size, merge tau, snap, keyword check), reusing the 5/25 chunk cache.
Variants: base = 5/25 snap merge 0.40 (adopted v3); a = turn pieces (smallest unit, no Chroma) merge 0.40; b = 5/25 snap merge 0.50;
c = turn pieces merge 0.50. The base k-means labels are checked against the `entity` column of mentions.csv (fails fast if they differ).
The encoder cache is not saved (nothing is written outside --out).
"""
import argparse
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pandas as pd  # noqa: E402

import plug_in as PI  # noqa: E402
import relabel as RL  # noqa: E402
from run import build_units, encoder  # noqa: E402
from s1a import step4_inputs as I  # noqa: E402
from s1a import units as U  # noqa: E402

MENTIONS = ROOT / "results" / "graph_v22_dev50" / "spans" / "mentions.csv"
VARIANTS = {"base": "5/25,0.40,on,on", "var_a": "turn,0.40,on,on", "var_b": "5/25,0.50,on,on", "var_c": "turn,0.50,on,on"}
SEED, K, SET = 42, 5, "dev50"


def load_mentions():
    """Span mentions (mentions.csv) with their GT entity (ent_L2); spans as Units-like objects (doc_id, start)."""
    gt = pd.read_csv(ROOT / I.GT_LEVELS[SET], dtype=str, keep_default_na=False, usecols=["mention_id", "ent_L2"])
    m = pd.read_csv(MENTIONS, dtype=str, keep_default_na=False).merge(gt, on="mention_id", how="left")
    m["ent_L2"] = m["ent_L2"].fillna("")
    m["char_start"] = m["char_start"].astype(int)
    return m


def entities_of(m, docs, enc, setting):
    """(segments, entity key per mention row: "E<k>" or "") for one setting string of plug_in.parse_seg."""
    size, tau, snap, kw = PI.parse_seg(setting)
    segs = PI.segments(docs, enc, size, tau, snap, kw)
    clab = RL.segment_clusters(segs, enc, k=min(K, len(segs)), seeds=(SEED,))[SEED]
    piece = PI.piece_of([SimpleNamespace(doc_id=d, start=s) for d, s in zip(m["dialogue_id"], m["char_start"])], segs)
    return segs, [f"E{clab[p]}" if p >= 0 else "" for p in piece], clab, piece


def entity_rows(variant, setting, m, ent, segs, clab, piece):
    """One row per predicted entity: segments, mentions, GT mix, majority GT entity and its share, GT-taxi mentions."""
    rows = []
    seg_n = Counter(f"E{c}" for c in clab)
    seg_taxi = {e: len({p for p, x, g in zip(piece, ent, m["ent_L2"]) if x == e and g == "taxi"}) for e in seg_n}
    for e in sorted(seg_n):
        mix = Counter(g for x, g in zip(ent, m["ent_L2"]) if x == e and g)
        n = sum(mix.values())
        top, top_n = mix.most_common(1)[0] if mix else ("", 0)
        rows.append(dict(variant=variant, setting=setting, entity=e, n_segments=seg_n[e], segments_with_taxi=seg_taxi[e],
                         n_mentions=sum(x == e for x in ent), n_gt_labeled=n, gt_taxi=mix.get("taxi", 0), majority_gt=top,
                         share=round(top_n / n, 3) if n else 0.0, gt_mix="; ".join(f"{k}:{v}" for k, v in mix.most_common())))
    return pd.DataFrame(rows)


def summary(variant, setting, df):
    """One variant row: taxi entity yes/no, taxi mentions in the taxi entity / restaurant entities, entity count, purity, mentions moved."""
    n_lab = df["n_gt_labeled"].sum()
    taxi_ents = df[df["majority_gt"] == "taxi"]
    by_gt = lambda g: int(df[df["majority_gt"] == g]["gt_taxi"].sum())  # noqa: E731
    return dict(variant=variant, setting=setting, taxi_entity="yes" if len(taxi_ents) else "no",
                taxi_in_taxi=by_gt("taxi"), taxi_in_restaurant=by_gt("restaurant"), taxi_total=int(df["gt_taxi"].sum()),
                entities=len(df), purity=round(sum(round(s * n) for s, n in zip(df["share"], df["n_gt_labeled"])) / n_lab, 3),
                **{f"{g}_share": ";".join(f"{e}:{s}" for e, s, mg in zip(df['entity'], df['share'], df['majority_gt']) if mg == g) for g in
                   ("hotel", "train", "restaurant", "attraction", "taxi")})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "wf_v53" / "e4")
    ap.add_argument("--variants", default=",".join(VARIANTS), help="comma list of " + ", ".join(VARIANTS))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    chosen = [v.strip() for v in args.variants.split(",") if v.strip()]
    if not set(chosen) <= set(VARIANTS):
        raise SystemExit(f"unknown variants {sorted(set(chosen) - set(VARIANTS))}")
    m = load_mentions()
    docs = enc = None
    for name in chosen:
        if (args.out / f"{name}.csv").exists() and (args.out / f"{name}_ent.csv").exists():
            print(f"{name}: done before, skipped", flush=True)
            continue
        if enc is None:
            t0 = time.time()
            docs, _, _ = build_units(50)
            docs = {d: v for d, v in docs.items() if d in U.load_tables(PI.paths.TEAR_DATA, list(docs))}
            enc = encoder()
            print(f"setup {time.time() - t0:.0f}s", flush=True)
        t0 = time.time()
        segs, ent, clab, piece = entities_of(m, docs, enc, VARIANTS[name])
        if name == "base" and ent != [e if e else "" for e in m["entity"]]:
            raise SystemExit("base k-means labels differ from mentions.csv entity")
        df = entity_rows(name, VARIANTS[name], m, ent, segs, clab, piece).assign(n_segments_total=len(segs))
        df.to_csv(args.out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
        pd.DataFrame({"mention_id": m["mention_id"], "entity": ent}).to_csv(args.out / f"{name}_ent.csv", index=False, encoding="utf-8",
                                                                         lineterminator="\n")
        print(f"{name} {VARIANTS[name]}: {len(segs)} segments, {time.time() - t0:.0f}s\n"
              f"{df.drop(columns='setting').to_string(index=False)}\n", flush=True)
    if not all((args.out / f"{n}_ent.csv").exists() for n in VARIANTS):
        print("variants.csv waits for all four variants")
        return
    summ = []
    for name, setting in VARIANTS.items():
        df = pd.read_csv(args.out / f"{name}.csv", keep_default_na=False)
        ent = pd.read_csv(args.out / f"{name}_ent.csv", dtype=str, keep_default_na=False)["entity"].tolist()
        summ.append((df, ent, name, setting, int(df["n_segments_total"].iloc[0])))
    base_ent = summ[0][1]
    base_df = summ[0][0]
    bmaj = dict(zip(base_df["entity"], base_df["majority_gt"]))
    rows = []
    for df, ent, name, setting, n_seg in summ:
        major = dict(zip(df["entity"], df["majority_gt"]))
        r = summary(name, setting, df)
        r["mentions_moved"] = sum(1 for x, b in zip(ent, base_ent) if b and major.get(x, "") != bmaj.get(b, ""))
        r["segments"] = n_seg
        rows.append(r)
    pd.DataFrame(rows).to_csv(args.out / "variants.csv", index=False, encoding="utf-8", lineterminator="\n")
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
