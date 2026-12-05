"""wf_v5.7 M3: tiny end-to-end test of the TEAR part (te -> discover -> coherence -> integrate -> tearstar) on the first N dev50 dialogues.

python scripts/tear_tiny_v57.py [--n 5] [--endpoint http://localhost:1234] [--model llama-3.2-1b-instruct] [--out results/wf_v57/m3/tiny] [--score]
Laptop version of tear_v56.chain: same code path (reproduce.main, chat through our own template on /completions), with two differences that
are the only reasons it is a test and not a result: (1) previews = results/wf_v57/m3/previews_dev50_first5.jsonl (BART, first 5 texts only),
(2) the coherence scorer is a FAKE (deterministic pseudo-scores): LM Studio has no llama-server /tokenize and grammar-forced /completion.
Every step resumes. Load the model first: lms load llama-3.2-1b-instruct --context-length 8192 --gpu off --ttl 259200 --yes
--score: scores te_tearstar with d4_tear_v56.py (found L2 of the 5 texts; tiny and meaningless as a number, it only proves the chain).
"""
import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import tear_template_v57 as TT  # noqa: E402
import tear_v56 as T  # noqa: E402

OUT = ROOT / "results" / "wf_v57" / "m3" / "tiny"


class FakeScorer:
    """CoherenceScorer stand-in: score = md5 of the candidate name mapped to (0, 1). Same score() signature."""

    def __init__(self, **kw):
        pass

    def score(self, dataset, schema, candidates, permutations=10, seed=0):
        return {c: (int(hashlib.md5(c.encode("utf-8")).hexdigest()[:6], 16) + 1) / 0x1000001 for c in candidates}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--endpoint", default="http://localhost:1234")
    ap.add_argument("--model", default="llama-3.2-1b-instruct")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--previews", type=Path, default=TT.OUT / "previews_dev50_first5.jsonl")
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=1024, help="cap on every chat answer (a 1B model runs on without it); 0 = TEAR unchanged")
    a = ap.parse_args(argv)
    import eval.reproduce as R
    from s1a.openai_v55 import load_tokenizer
    R.HELD_OUT["conversation_dev50"] = {**R.HELD_OUT["conversation_dev50"], "previews": a.previews}
    info = T.chain(R, "dev50", a.endpoint, a.out / "results", n=a.n, client_cls=TT.raw_client_class(load_tokenizer(), cap=a.max_tokens or None),
                   scorer_cls=FakeScorer, model=a.model)
    print(info)
    if a.score:
        import d4_tear_v56 as D
        D.main(["--sets", "dev50", "--tear", f"dev50={info['te_tearstar']}", "--out", str(a.out / "d4")])


if __name__ == "__main__":
    main()
