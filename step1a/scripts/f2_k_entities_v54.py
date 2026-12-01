"""wf_v5.4 F2: choose the number of Step 1a entity groups k automatically? LOOK ONLY, CPU only, nothing adopted.

python scripts/f2_k_entities_v54.py [--sets dev50,dev50b] [--ks 3-8]  -> results/wf_v54/f2/{k_<set>.csv, ent_<set>.csv, f2.json}
- Segments = the adopted Step 1a setting (plug_in.DEFAULT_SEG: 5/25 snapped, merge 0.40, keyword check), built once per set and cached
  with their bge-m3 vectors in work/<set>/segs.npz (re-runs skip the slow merge step). Entities = k-means (seed 42, n_init 10) of the
  segment vectors, as relabel.segment_clusters; a mention takes the entity of the segment that holds its start char (as d5_taxi_probe).
- Check: k = 5 must reproduce the `entity` column of results/graph_v22_<set>/spans/mentions.csv (stops otherwise).
- Two generic rules on the segment vectors only (no gold): silhouette (cosine) of the k-means labels, pick = max; eigengap of the
  normalised Laplacian of a symmetric 10-nearest-neighbour cosine graph (von Luxburg 2007), pick = argmax over k of lambda_{k+1} - lambda_k.
- Described with gold (ent_L2 of the GT levels): entity purity (labelled mentions in their entity's majority GT entity), taxi entity
  (an entity whose majority is taxi), entity sizes (segments, mentions).
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.sparse.csgraph import laplacian  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.metrics import silhouette_score  # noqa: E402
from sklearn.neighbors import kneighbors_graph  # noqa: E402

import entity_seg as ES  # noqa: E402
import plug_in as PI  # noqa: E402
from run import encoder, single_docs  # noqa: E402
from s1a import paths  # noqa: E402
from s1a import split as SPL  # noqa: E402
from s1a import step4_inputs as I  # noqa: E402
from s1a import units as U  # noqa: E402

OUT = ROOT / "results" / "wf_v54" / "f2"
SEED, BASE_K, KNN = 42, 5, 10
SPLIT = {"dev50": "dev", "dev50b": "dev50b"}


def segments(dev, enc_box):
    """(segment rows [(doc_id, start, end)], vectors) of the adopted setting; cached in work/<set>/segs.npz."""
    f = OUT / "work" / dev / "segs.npz"
    if f.exists():
        z = np.load(f, allow_pickle=False)
        return [(d, int(s), int(e)) for d, s, e in zip(z["doc"], z["start"], z["end"])], z["x"]
    t0 = time.time()
    docs = {d.doc_id: d for d in single_docs(SPL.dialogues(SPLIT[dev], 50))}
    docs = {d: v for d, v in docs.items() if d in U.load_tables(paths.TEAR_DATA, list(docs))}
    enc = enc_box.setdefault("enc", encoder())
    size, tau, snap, kw = PI.parse_seg(PI.DEFAULT_SEG)
    cache = PI.CHUNKS if dev == "dev50" else OUT / "work" / dev / "chunks"
    if dev != "dev50":
        ES.load_chunks(cache, docs, enc, size)
    segs = PI.segments(docs, enc, size, tau, snap, kw, cache)
    x = np.asarray(enc.encode([c.text for c in segs]))
    enc.save()
    f.parent.mkdir(parents=True, exist_ok=True)
    np.savez(f, doc=np.array([c.doc_id for c in segs]), start=np.array([c.start for c in segs]), end=np.array([c.end for c in segs]), x=x)
    print(f"{dev}: {len(segs)} segments, {time.time() - t0:.0f}s", flush=True)
    return [(c.doc_id, c.start, c.end) for c in segs], x


def mentions(dev):
    gt = pd.read_csv(ROOT / I.GT_LEVELS[dev], dtype=str, keep_default_na=False, usecols=["mention_id", "ent_L2"])
    m = pd.read_csv(ROOT / "results" / f"graph_v22_{dev}" / "spans" / "mentions.csv", dtype=str, keep_default_na=False)
    m = m.merge(gt, on="mention_id", how="left")
    m["ent_L2"] = m["ent_L2"].fillna("")
    return m


def eigengaps(x, ks):
    """{k: lambda_{k+1} - lambda_k} of the normalised Laplacian of the symmetric kNN cosine graph (eigenvalues ascending, 1-based)."""
    a = kneighbors_graph(x, KNN, metric="cosine", mode="distance", include_self=False).toarray()
    a = np.where(a > 0, 1.0 - a, 0.0)
    a = np.maximum(a, a.T)
    lam = np.sort(np.linalg.eigvalsh(laplacian(a, normed=True)))
    return {k: float(lam[k] - lam[k - 1]) for k in ks}, lam[: max(ks) + 1].round(4).tolist()


def describe(dev, k, lab, piece, m):
    """(k row, entity rows) of one k."""
    ent = np.array([lab[p] if p >= 0 else -1 for p in piece])
    rows, right, n_lab = [], 0, 0
    for e in range(k):
        mix = Counter(g for x, g in zip(ent, m["ent_L2"]) if x == e and g)
        n = sum(mix.values())
        top, top_n = mix.most_common(1)[0] if mix else ("", 0)
        right, n_lab = right + top_n, n_lab + n
        rows.append({"set": dev, "k": k, "entity": f"E{e}", "segments": int((lab == e).sum()), "mentions": int((ent == e).sum()),
                     "majority_gt": top, "share": round(top_n / n, 3) if n else 0.0, "gt_mix": "; ".join(f"{a}:{b}" for a, b in mix.most_common())})
    majors = [r["majority_gt"] for r in rows]
    return {"set": dev, "k": k, "purity": round(right / n_lab, 3), "taxi_entity": "yes" if "taxi" in majors else "no",
            "gt_entities_covered": len(set(majors) - {""}), "sizes_segments": " ".join(str(r["segments"]) for r in rows),
            "sizes_mentions": " ".join(str(r["mentions"]) for r in rows)}, rows


def run_set(dev, ks, enc_box):
    segs, x = segments(dev, enc_box)
    m = mentions(dev)
    piece = PI.piece_of([SimpleNamespace(doc_id=d, start=int(s)) for d, s in zip(m["dialogue_id"], m["char_start"])],
                        [SimpleNamespace(doc_id=d, start=s, end=e) for d, s, e in segs])
    gaps, lam = eigengaps(x, ks)
    krows, erows = [], []
    for k in sorted(set(ks) | {BASE_K}):
        lab = KMeans(k, n_init=10, random_state=SEED).fit_predict(x)
        if k == BASE_K:
            got = [f"E{lab[p]}" if p >= 0 else "" for p in piece]
            if got != m["entity"].tolist():
                bad = sum(a != b for a, b in zip(got, m["entity"]))
                raise SystemExit(f"{dev}: k=5 entities differ from mentions.csv on {bad}/{len(m)} mentions")
        if k not in ks:
            continue
        r, e = describe(dev, k, lab, piece, m)
        krows.append({**r, "silhouette": round(float(silhouette_score(x, lab, metric="cosine")), 4), "eigengap": round(gaps[k], 4)})
        erows += e
    df = pd.DataFrame(krows)
    picks = {"silhouette": int(df.loc[df["silhouette"].idxmax(), "k"]), "eigengap": int(df.loc[df["eigengap"].idxmax(), "k"])}
    return df, pd.DataFrame(erows), {"segments": len(segs), "picks": picks, "eigenvalues": lam}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sets", default="dev50,dev50b")
    ap.add_argument("--ks", default="3-8")
    a = ap.parse_args()
    lo, hi = map(int, a.ks.split("-"))
    ks = list(range(lo, hi + 1))
    OUT.mkdir(parents=True, exist_ok=True)
    res, box = {}, {}
    for dev in a.sets.split(","):
        df, ent, info = run_set(dev.strip(), ks, box)
        df.to_csv(OUT / f"k_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        ent.to_csv(OUT / f"ent_{dev}.csv", index=False, encoding="utf-8", lineterminator="\n")
        res[dev] = info
        print(f"== {dev}: {info['segments']} segments, picks {info['picks']}\n{df.to_string(index=False)}\n", flush=True)
    (OUT / "f2.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
