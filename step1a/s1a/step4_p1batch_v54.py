"""wf_v5.4 F3: pass 1 of Step 4 in batches of columns (switch `p1_batch` of s1a/step4_v44.py; off = the single pass-1 prompt, untouched).

Why: pass 1 lists every column in one prompt, so it grows with the corpus (the cost claim at 300+ dialogues needs Step 4 to run there).
With p1_batch = N and more than N columns:
1. the columns (frozen order) are cut into consecutive batches of N. Each batch is one job "<chain>_p1_b<k>": the plain pass-1 prompt and
   schema of v4.3 (step4_v43.build_p1 on the batch columns, format s43_p1), so each batch proposes tables for its columns;
2. code joins the proposals: names are slugged as pass 1 does (step4_v43.p1_names); two names are one candidate when they are equal or equal
   after a final "s" is dropped. Each candidate keeps the headings (Step 1a entity) of the batches that proposed it and their count;
3. one short call "<chain>_p1_pick" (format s54_pick) picks the final list: 1 to MAX_TABLES of the candidate names (guided enum).
The pick answer has the pass-1 shape {"tables": [...]}, so everything after pass 1 is unchanged. With N columns or fewer the chain has the
single pass-1 job of v4.3. A chain stops at pass 1 when a batch or the pick answer is missing or unparsable (as for the single answer).
"""
from collections import Counter

from . import nov16_v41 as NV
from . import step4_prompts as SP
from . import step4_v43 as V
from .log_v43 import RepairLog

PICK_FORMAT = "s54_pick"
PICK_MAX_TOKENS = 200
NV.PLAIN_FORMATS = tuple(dict.fromkeys(NV.PLAIN_FORMATS + (PICK_FORMAT,)))

INSTRUCTION_PICK = """\
A corpus of dialogues was analysed into columns (kinds of information people give). The columns were split into {n_batches} batches, and for each
batch a list of tables of a relational database was proposed. Below are the proposed tables, joined by name: for each, how many batches proposed it
and the headings of the columns in those batches (a heading is a first guess of what the columns are about; it may be wrong).
Task: choose the final list of tables of the database: between 1 and {cap} of the names below. Drop a name that repeats another one or is part of
another one, and keep a table that holds several columns about the same thing or event. Use only the names below.
{json_only} Shape (the names here are made up): {{"tables": ["name_1", "name_2"]}}

Proposed tables ({n_cand}):
"""


def check(n):
    """n as given by a CLI or config: None or 0 = off, else a whole number >= 2."""
    if n is None or n == 0:
        return None
    if isinstance(n, bool) or not isinstance(n, int) or n < 2:
        raise ValueError(f"p1_batch must be a whole number >= 2 (0 or none = off), got {n!r}")
    return n


def batched(chain, cols):
    """True when the chain runs pass 1 in batches (switch on and more columns than one batch)."""
    return bool(chain.get("p1_batch")) and len(cols) > chain["p1_batch"]


def split(cols, n):
    return [cols[i:i + n] for i in range(0, len(cols), n)]


def job_name(cid, b):
    return f"{cid}_p1_b{b}"


def pick_name(cid):
    return f"{cid}_p1_pick"


def prompts(cols, cid, n):
    """[(job name, text, schema, format, batch columns)] of the batch jobs."""
    return [(job_name(cid, b), *V.build_p1(bc), "s43_p1", bc) for b, bc in enumerate(split(cols, n))]


def _key(name):
    return name[:-1] if len(name) > 3 and name.endswith("s") else name


def join(out, chain, cols, log=None, where=""):
    """([candidate dicts {name, batches, headings}], None) from the batch answers, or (None, why)."""
    log = log or RepairLog()
    cands = {}
    batches = split(cols, chain["p1_batch"])
    for b, bc in enumerate(batches):
        parsed, why = V._answer(out, job_name(chain["id"], b))
        if why:
            return None, f"batch b{b}: {why}"
        heads = Counter(SP._entity(c) for c in bc)
        for n in V.p1_names(parsed, log, f"{where}:b{b}"):
            c = cands.setdefault(_key(n), {"name": n, "batches": 0, "headings": Counter()})
            if c["name"] != n:
                log.add("p1_join_name", where, f"{n!r} -> {c['name']!r}")
            c["batches"] += 1
            c["headings"].update(heads)
    if not cands:
        return None, "no table name in any batch"
    return sorted(cands.values(), key=lambda c: -c["batches"]), None     # stable: ties keep the order of first appearance


def build_pick(cands, n_batches):
    """(prompt, schema) of the pick call."""
    cap = min(V.MAX_TABLES, len(cands))
    lines = [f"- {c['name']}: proposed by {c['batches']} of {n_batches} batches; headings: "
             + ", ".join(h for h, _ in c["headings"].most_common()) for c in cands]
    text = (INSTRUCTION_PICK.format(n_batches=n_batches, cap=cap, json_only=V._JSON_ONLY, n_cand=len(cands)) + "\n".join(lines)
            + "\n\nReturn the JSON object now.\n")
    names = [c["name"] for c in cands]
    return text, V._obj({"tables": {"type": "array", "items": {"enum": names}, "minItems": 1, "maxItems": cap}})


def answer(out, chain, cols, log=None, where=""):
    """(parsed pass-1 answer, None) or (None, why): the single "<chain>_p1" answer, or the pick answer restricted to the candidates."""
    if not batched(chain, cols):
        return V._answer(out, f"{chain['id']}_p1")
    cands, why = join(out, chain, cols, log, where)
    if why:
        return None, why
    parsed, why = V._answer(out, pick_name(chain["id"]))
    if why:
        return None, f"pick: {why}"
    names = {c["name"] for c in cands}
    raw = parsed.get("tables") if isinstance(parsed, dict) else None
    kept = [x for x in raw if x in names] if isinstance(raw, list) else []
    if log is not None and isinstance(raw, list) and len(kept) != len(raw):
        log.add("p1_pick_unknown", where, f"{len(raw) - len(kept)} names not among the candidates")
    return {"tables": kept}, None
