# wf_v5.2 D4.5: GPU estimate for TEAR with Llama-3.1-8B on dev50 + dev50b

All numbers are **estimates**.
- Calls and tokens: wf_v4.5 W4 `results/wf_v45/w4/tear_estimate.json` (TEAR's own prompt builders on the first 50 pool dialogues,
  times the measured attempts and output sizes of our 200-text TEAR run).
- Time: the 200-text L4 run of 2026-10-19 (Llama-3-8B; extraction median 7.65 s per text) and the 2026-10-18 benchmark (about 100 s per
  text for all steps).
- Llama-3.1-8B has the same size as Llama-3-8B, so I assume the same speed. Not measured.

| setting | per set (50 texts): calls | tokens in / out | L4 time | both sets: calls | tokens in / out | L4 time |
|---|---|---|---|---|---|---|
| level full, extraction only | 51 | 193K / 5K | ~7 min | 101 | 387K / 10K | ~14 min |
| level 3 + recommendation (discover, definitions, judgements) | 109 | 399K / 9.4K | ~85 min | 218 | 797K / 19K | ~170 min |

- Plus setup: about 5 min on a known GPU type (20–30 min on a new one), and 1–2 min per set for the BART previews.
- An A100 should be faster (guess: 1.5–2×), not measured.
- Compared with ours at 50 dialogues (wf_v4.5): 625 calls, 566K / 25K tokens. TEAR at level 3 + recommendation is 109 calls, 399K / 9.4K
  tokens per set (estimate). So we use 5.7× the calls and 1.42× the input tokens.
- To decide: level full only (cheap, but TEAR is given the whole schema, so it is not a discovery baseline) or level 3 + recommendation
  (the fair baseline for "new attributes", about 3 GPU hours on an L4 for both sets). This also needs the D4.1 hold-out fix.
