"""wf_v5.7 M3: tear_template_v57 (our template on /completions for TEAR chat), tear_v56.chain hooks, tiny-run fake scorer."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import tear_template_v57 as TT  # noqa: E402
import tear_tiny_v57 as TINY  # noqa: E402
import tear_v56 as T  # noqa: E402
from s1a import nov16_v41 as NV  # noqa: E402
from s1a import openai_v55 as O  # noqa: E402


@pytest.fixture(scope="module")
def tok():
    return O.load_tokenizer()


def test_raw_prompt_is_our_template_without_bos(tok):
    user = "Extract a table.\nText: hello"
    text = TT.raw_prompt(tok, None, user)
    assert not text.startswith(TT.BOS) and NV.chat_text(tok, user) == TT.BOS + text
    assert text.endswith("<|start_header_id|>assistant<|end_header_id|>\n\n") and user in text


def test_raw_chat_client_sends_completions_with_tear_sampling(tok):
    sent = []
    cls = TT.raw_client_class(tok)
    c = cls("http://x/v1", "m", seed=7)
    c._post = lambda path, payload: (sent.append((path, payload)), {"choices": [{"text": " ans \n"}]})[1]
    assert c.chat(None, "hi", max_tokens=8) == "ans"
    path, p = sent[0]
    assert path == "/completions" and "messages" not in p and p["prompt"] == TT.raw_prompt(tok, None, "hi")
    assert (p["temperature"], p["top_p"], p["seed"], p["max_tokens"]) == (0.5, 0.5, 7, 8)


def test_raw_chat_client_empty_answer_is_an_error(tok):
    c = TT.raw_client_class(tok)("http://x/v1", "m")
    c._post = lambda path, payload: {"choices": [{"text": "  "}]}
    with pytest.raises(RuntimeError):
        c.chat(None, "hi")


def test_builtin_template_differs_by_ipython_header_unless_tools_null(tok):
    tmpl = (ROOT.parent / "server" / "tokenizer_llama31" / "tokenizer_config.json")
    import json
    template = json.loads(tmpl.read_text(encoding="utf-8"))["chat_template"].replace(
        "{%- if not tools is defined %}\n    {%- set tools = none %}\n{%- endif %}\n", "")
    ours = tok.apply_chat_template([{"role": "user", "content": "q"}], tokenize=False, add_generation_prompt=True)
    assert TT.render_builtin(template, "q", tools="none") == ours
    assert "Environment: ipython" in TT.render_builtin(template, "q", tools="undefined")


def test_chain_patches_client_and_scorer_and_restores(tmp_path):
    seen = {}
    import tear_reproduction.coherence as COH
    orig = COH.CoherenceScorer
    R = SimpleNamespace(RESULTS=None, OpenAICompatibleClient="orig")

    def main(argv):
        seen.setdefault("calls", []).append(argv[0])
        seen.setdefault("client", R.OpenAICompatibleClient)
        seen.setdefault("scorer", COH.CoherenceScorer)
        if "--model" in argv:
            seen["model"] = argv[argv.index("--model") + 1]
    R.main = main
    T.chain(R, "dev50", "http://e", tmp_path, n=1, log=lambda *_: None, client_cls="RAW", scorer_cls=TINY.FakeScorer, model="m1", stop_after="discover")
    assert seen["calls"] == ["te", "discover"] and seen["client"] == "RAW" and seen["scorer"] is TINY.FakeScorer and seen["model"] == "m1"
    assert R.OpenAICompatibleClient == "orig" and COH.CoherenceScorer is orig


def test_fake_scorer_is_deterministic_probability():
    s = TINY.FakeScorer().score("Conversation", ["a"], ["x", "y"])
    assert s == TINY.FakeScorer().score("Conversation", ["a"], ["x", "y"]) and all(0 < v < 1 for v in s.values()) and s["x"] != s["y"]


def test_tear_n_env_limits_texts_and_does_not_mark_done(tmp_path, monkeypatch):
    import eval.reproduce as R
    import gpu_v55 as G55
    got = {}
    monkeypatch.setenv("TEAR_N", "2")
    monkeypatch.setattr(T, "need", lambda R_, s: [])
    monkeypatch.setattr(T, "chain", lambda R_, s, e, res, n=50, **kw: got.update(n=n, model=kw["model"]) or {"rows": n})
    monkeypatch.setattr(G55, "mark", lambda *a: got.update(marked=True))
    T.run(SimpleNamespace(fake=False, endpoints="http://e", model="mm"), ["dev50"], tmp_path)
    assert got == {"n": 2, "model": "mm"}
    assert R.DATA
