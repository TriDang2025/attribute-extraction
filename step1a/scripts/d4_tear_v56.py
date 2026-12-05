"""wf_v5.6 K4: the wf_v5.2 D4 TEAR scorer (d4_tear_v52) for dev50c as well.

python scripts/d4_tear_v56.py --tear dev50=<te_tearstar_L3_s0.jsonl> --tear dev50b=... [--tear dev50c=...] [--sets dev50,dev50b,dev50c]
Only the set table changes: d4_tear_v52.SPLIT_OF gets dev50c (its gold-as-TEAR rows come from split.dialogues("dev50c", unseal=True)), restricted
to --sets. The scoring of a TEAR output is D4's (score_tear_v36 + mainclaim_v41.tear_items + the human-check sheet), unchanged. For dev50c it needs
the dev50c scorer setup (dev50c_v56.register_scoring and the handover files) and is for the final check only; "ours" columns (found L2 of v5.1) exist
only for dev50 / dev50b, so for other sets the ours_* columns are 0. NOT run on dev50c.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import d4_tear_v52 as D4  # noqa: E402

D4.SPLIT_OF = {**D4.SPLIT_OF, "dev50c": ("dev50c", None)}
_fake_rows, _ours = D4.fake_rows, D4.ours


def fake_rows(set_name, out):
    """As D4.fake_rows; the dev50c ids need the unseal flag of split.dialogues."""
    if set_name != "dev50c":
        return _fake_rows(set_name, out)
    from s1a import split as SP
    SP_dialogues, SP.dialogues = SP.dialogues, lambda s, limit=None, unseal=False: SP_dialogues(s, limit, unseal=True)
    try:
        return _fake_rows(set_name, out)
    finally:
        SP.dialogues = SP_dialogues


def ours(set_name, taxi):
    return _ours(set_name, taxi) if set_name in ("dev50", "dev50b") else (set(), 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sets", default="dev50,dev50b,dev50c")
    a, rest = ap.parse_known_args(argv)
    keep = [s for s in a.sets.split(",") if s]
    D4.SPLIT_OF = {k: v for k, v in D4.SPLIT_OF.items() if k in keep}
    D4.fake_rows, D4.ours = fake_rows, ours
    sys.argv = [sys.argv[0], *rest]
    D4.main()


if __name__ == "__main__":
    main()
