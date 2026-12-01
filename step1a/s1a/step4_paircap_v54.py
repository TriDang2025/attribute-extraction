"""wf_v5.4 F3b: cap the columns shown per table in the Step 4 pair (link) prompts (switch `pair_cols` of s1a/step4_v44.py; off = v4.3 prompts).

Why: a pair prompt lists every column of both tables, so on big corpora it grows past 8K tokens (F3: 6 of 15 pair prompts at 300 columns).
With pair_cols = M, a table with more than M columns shows only its M columns with the most mentions (ties: input order), in input order,
and its header says how many columns it has: "Table x (one row = one x), 40 columns (the 25 with most mentions shown):".
The answer, the schema and everything after the pair call are unchanged; only the prompt text is shorter.
"""


def check(n):
    """n as given by a CLI or config: None or 0 = off, else a whole number >= 1."""
    if n is None or n == 0:
        return None
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"pair_cols must be a whole number >= 1 (0 or none = off), got {n!r}")
    return n


def shown(cols, m):
    """The columns of a table that a pair prompt shows: all when m is None or len <= m, else the m with most mentions, input order kept."""
    if not m or len(cols) <= m:
        return cols
    keep = set(sorted(range(len(cols)), key=lambda i: (-cols[i].get("n_mentions", 0), i))[:m])
    return [c for i, c in enumerate(cols) if i in keep]


def fix_headers(text, tables):
    """Rewrite the header of each capped table: tables = [(name, shown count, total count)]."""
    for name, k, n in tables:
        if k == n:
            continue
        old = f"Table {name} (one row = one {name}), {k} columns:"
        if text.count(old) != 1:
            raise ValueError(f"pair prompt header of {name!r} not found once")
        text = text.replace(old, f"Table {name} (one row = one {name}), {n} columns (the {k} with most mentions shown):")
    return text


def build(builder, x, y, cols_x, cols_y, m):
    """builder(x, y, shown_x, shown_y) -> (text, schema, format) of the chain; returns it with capped tables and fixed headers."""
    sx, sy = shown(cols_x, m), shown(cols_y, m)
    text, schema, fmt = builder(x, y, sx, sy)
    return fix_headers(text, [(x, len(sx), len(cols_x)), (y, len(sy), len(cols_y))]), schema, fmt
