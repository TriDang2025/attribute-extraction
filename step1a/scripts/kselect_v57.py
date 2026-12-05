"""wf_v5.7 M2: number of Step 1a entity groups k by the eigengap rule (wf_v5.4 F2, diary Dec 6) instead of the fixed k = 5 of s1a/mentions._spans.

eigengap_k() patches relabel.segment_clusters (the only place k enters Step 1a-2) inside the block: k = argmax over k in KS of the gap
lambda_{k+1} - lambda_k of the normalised Laplacian of the symmetric 10-NN cosine graph of the segment vectors (f2_k_entities_v54.eigengaps, not
copied; ties -> the smaller k). F2 picked k = 5 on dev50 and dev50b, so those runs are unchanged. The choice is appended to `record`.
"""
import contextlib

KS = tuple(range(3, 9))


def pick(x, ks=KS):
    """(k, {k: gap}) of segment vectors x; only k < number of segments are tried."""
    import f2_k_entities_v54 as F2
    ks = [k for k in ks if k < len(x)]
    gaps, _ = F2.eigengaps(x, ks)
    return max(gaps, key=gaps.get), gaps


@contextlib.contextmanager
def eigengap_k(record=None, log=print):
    import relabel as RL
    orig = RL.segment_clusters
    record = [] if record is None else record

    def chosen(segs, enc, k=5, seeds=(0, 1, 2)):
        kk, gaps = pick(enc.encode([c.text for c in segs]))
        record.append({"k": kk, "segments": len(segs), "gaps": {str(a): round(float(g), 4) for a, g in gaps.items()}})
        log(f"eigengap k = {kk} ({len(segs)} segments)")
        return orig(segs, enc, k=kk, seeds=seeds)
    RL.segment_clusters = chosen
    try:
        yield record
    finally:
        RL.segment_clusters = orig
