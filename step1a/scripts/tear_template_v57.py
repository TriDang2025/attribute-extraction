"""wf_v5.7 M3: TEAR chat calls with OUR pinned Llama-3.1 template (the one s1a/openai_v55 sends to /v1/completions), plus the offline template check.

- RawChatClient: tear_reproduction.client.OpenAICompatibleClient with chat() sent as raw text to <base>/completions. The text is
  nov16_v41.chat_text (pinned tokenizer server/tokenizer_llama31) without its leading <|begin_of_text|> (the server adds it), the same rule as
  openai_v55.OpenAIBackend._body. TEAR's sampling (temperature 0.5, top_p 0.5, seed, max_tokens) is passed on unchanged.
- render_builtin / compare: what the GGUF's embedded chat template gives for the same prompt (jinja2, offline), vs ours.
python scripts/tear_template_v57.py [--n 5] [--gguf PATH]  -> results/wf_v57/m3/template_check.{md,json}
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEAR = ROOT.parent / "tear"
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
if str(TEAR) not in sys.path:
    sys.path.append(str(TEAR))

from s1a import nov16_v41 as NV  # noqa: E402
from s1a import openai_v55 as O  # noqa: E402
from tear_reproduction.client import OpenAICompatibleClient  # noqa: E402

OUT = ROOT / "results" / "wf_v57" / "m3"
GGUF31 = Path.home() / ".lmstudio/models/lmstudio-community/Meta-Llama-3.1-8B-Instruct-GGUF/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf"
BOS = O.BOS


def raw_prompt(tok, system, user):
    """Our template for TEAR's messages (TEAR never sends a system message; one is supported as the template does), without the leading BOS."""
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True).removeprefix(BOS)


class RawChatClient(OpenAICompatibleClient):
    """chat() through /completions with our own template (see module doc). `base_url` ends in /v1 like reproduce's --base-url."""

    tok = None   # set by make_raw_client_class
    cap = None   # laptop tiny test only: upper limit on max_tokens (TEAR's extraction call sets none); None = TEAR unchanged

    def chat(self, system, user, temperature=None, top_p=None, max_tokens=None):
        if self.cap:
            max_tokens = min(max_tokens or self.cap, self.cap)
        payload = {"model": self.model, "prompt": raw_prompt(self.tok, system, user), "stream": False,
                   "temperature": self.temperature if temperature is None else temperature,
                   "top_p": self.top_p if top_p is None else top_p}
        if self.seed is not None:
            payload["seed"] = self.seed
        if max_tokens:
            payload["max_tokens"] = max_tokens
        for attempt in range(1, self.endpoint_attempts + 1):     # same wait-and-retry rule as the parent's chat()
            try:
                response = self._post("/completions", payload)
                break
            except RuntimeError:
                if attempt == self.endpoint_attempts:
                    raise
                time.sleep(self.endpoint_retry_seconds)
        try:
            content = response["choices"][0]["text"]
        except (KeyError, IndexError, TypeError) as error:
            raise RuntimeError("Model response has no choices[0].text") from error
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Model returned an empty response")
        return content.strip()


def raw_client_class(tok, cap=None):
    """RawChatClient bound to a tokenizer (reproduce._client calls OpenAICompatibleClient(base_url, model, ...)); cap: tiny test only."""
    return type("RawChatClientTok", (RawChatClient,), {"tok": tok, "cap": cap})


def embedded_template(gguf=GGUF31):
    """tokenizer.chat_template of a GGUF (needs the `gguf` package)."""
    from gguf import GGUFReader
    f = GGUFReader(str(gguf)).fields["tokenizer.chat_template"]
    return bytes(f.parts[f.data[0]]).decode("utf-8")


def render_builtin(template, user, tools="undefined", date=None):
    """The GGUF's template for one user message. tools: "undefined" (plain jinja: variable not passed) or "none" (passed as null);
    date: date_string passed (None = the template's own default)."""
    import jinja2
    from jinja2.sandbox import ImmutableSandboxedEnvironment

    def raise_exception(msg):
        raise jinja2.exceptions.TemplateError(msg)

    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    env.globals["raise_exception"] = raise_exception
    ctx = {"messages": [{"role": "user", "content": user}], "add_generation_prompt": True, "bos_token": BOS, "eos_token": "<|eot_id|>"}
    if tools == "none":
        ctx["tools"] = None
    if date:
        ctx["date_string"] = date
    return env.from_string(template).render(**ctx)


def capture_prompts(n, previews, test="dev50", pool_ids_from=None):
    """The first TEAR prompt (extract call) of the first n texts of a held-out set, from the real pipeline with a recording client.
    Embeddings come from the cache (a miss fails at once). Only for dev50 / dev50b here (dev50c text is never opened)."""
    import eval.reproduce as R
    if test not in ("dev50", "dev50b"):
        raise SystemExit("capture_prompts: dev50 / dev50b only")
    from surrogate.serialize import preview_for_schema
    from tear_reproduction.schema import full_schema

    class Stop(Exception):
        pass

    seen = []

    class Recorder:
        def chat(self, system, user, **kw):
            seen.append((system, user))
            raise Stop

    key = f"conversation_{test}"
    R.HELD_OUT[key] = {**R.HELD_OUT[key], "previews": Path(previews)}
    args = argparse.Namespace(base_url="http://127.0.0.1:9/v1", model="x", embedding_model="sfr-embedding-mistral-q4_k_m",
                              embedding_url="http://127.0.0.1:9", timeout=1, max_attempts=1)
    R._client = lambda a, seed=None: Recorder()
    pipe = R._pipeline(args, key, "3", "tear", 0)
    prev = R._previews(key)
    out = []
    for row in R._tests(key, n):
        hp, vp = preview_for_schema(prev[row["id"]], pipe.schema, full_schema(pipe.dataset))
        try:
            pipe.extract(row["text"], hp, vp)
        except Stop:
            pass
        out.append({"id": row["id"], "system": seen[-1][0], "user": seen[-1][1]})
    return out


def compare(prompts, tok, template):
    """Per prompt: token counts of ours and of the embedded template (variants), and whether the texts are identical."""
    count = lambda text: len(tok(text, add_special_tokens=False).input_ids)  # noqa: E731
    variants = {"plain_jinja (tools undefined)": dict(tools="undefined"), "tools=null": dict(tools="none"),
                "tools=null, today's date": dict(tools="none", date=time.strftime("%d %b %Y"))}
    rows = []
    for p in prompts:
        ours = tok.apply_chat_template([{"role": "user", "content": p["user"]}], tokenize=False, add_generation_prompt=True)
        row = {"id": p["id"], "ours_tokens": count(ours)}
        for name, kw in variants.items():
            text = render_builtin(template, p["user"], **kw)
            row[name] = {"tokens": count(text), "identical": text == ours}
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--gguf", type=Path, default=GGUF31)
    ap.add_argument("--previews", type=Path, default=OUT / "previews_dev50_first5.jsonl")
    a = ap.parse_args(argv)
    tok = O.load_tokenizer()
    template = embedded_template(a.gguf)
    rows = compare(capture_prompts(a.n, a.previews), tok, template)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "template_check.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    names = [k for k in rows[0] if k not in ("id", "ours_tokens")]
    lines = ["| id | ours | " + " | ".join(f"{k} tokens / identical" for k in names) + " |", "|---|---|" + "---|" * len(names)]
    for r in rows:
        lines.append(f"| {r['id']} | {r['ours_tokens']} | " + " | ".join(f"{r[k]['tokens']} / {'yes' if r[k]['identical'] else 'no'}" for k in names) + " |")
    (OUT / "template_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
