"""wf_v5.5 L1 (diary Dec 3): an OpenAI-style HTTP backend with the same run(out, jobs) as log_v44.VllmBackend44.

It talks to one or more /v1/completions endpoints: LM Studio on the laptop (http://localhost:1234), llama-server on the lab server
(8 x Tesla P40, one server per GPU). Only the transport changes; prompts, schemas, parsers, cache files and scorers are the v5.4 ones.
- Request: the RAW prompt text = our chat template (nov16_v41.chat_text with the pinned Llama-3.1 tokenizer, the text vLLM saw) without its
  leading <|begin_of_text|>, which the server adds itself. Not /v1/chat/completions: LM Studio's template for the GGUF adds 56 tokens to every
  prompt, and llama-server's built-in template differs again (checked 2026-12-04; a double BOS also changed the answer).
  temperature 0, a fixed seed, guided JSON (the schema both as response_format json_schema, read by LM Studio, and as json_schema, read by
  llama-server), max_tokens as in VllmBackend44 (min(job max, max_len - prompt - 64)).
- Retry rule as VllmBackend44: a schema the server rejects (HTTP 400) runs unguided for that job; a guided answer with parse errors is retried
  once unguided (the row with fewer errors is kept, both calls' tokens counted, the guided answer kept in guided_raw).
- Cache as VllmBackend44: one row per job in responses/<job>.jsonl, keyed by llm_cache.key(model_id, params, prompt, run_tag); model_id names the
  GGUF file and its sha256, so a vLLM row is never reused.
- A job queue spreads the jobs over the endpoints, one request at a time per endpoint (servers run with --parallel 1).
- Each row also logs the endpoint, the server's own prompt token count (prompt_tokens, from usage) and ours (prompt_tokens_local, the HF
  tokenizer's count of our chat template; a difference means the server's template differs), and job_seconds (wall time of the request).
"""
import hashlib
import json
import queue
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from s1a import llm_cache as LC
from s1a import nov16_v41 as NV

BOS = "<|begin_of_text|>"
SMOKE_SCHEMA = {"type": "object", "properties": {"a": {"enum": ["x", "y"]}}, "required": ["a"], "additionalProperties": False}


class SchemaRejected(RuntimeError):
    """The server answered HTTP 400 to a guided request (it cannot use the schema)."""


def http_post(url, body, timeout):
    """POST JSON, return the decoded JSON answer. HTTP 400 -> SchemaRejected; other errors are raised as they come."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:500]
        if e.code == 400:
            raise SchemaRejected(msg) from e
        raise RuntimeError(f"HTTP {e.code} from {url}: {msg}") from e


def http_get(url, timeout):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def wait_ready(endpoints, timeout=600, every=5, get=http_get):
    """Wait until every endpoint answers GET /v1/models; returns {endpoint: model ids}. RuntimeError after `timeout` seconds."""
    t0, ready = time.time(), {}
    while True:
        for ep in endpoints:
            if ep not in ready:
                try:
                    ready[ep] = [m.get("id") for m in get(f"{ep}/v1/models", 10).get("data", [])]
                except Exception:  # noqa: BLE001 - not up yet
                    pass
        if len(ready) == len(endpoints):
            return ready
        if time.time() - t0 > timeout:
            raise RuntimeError(f"endpoints not ready after {timeout} s: {sorted(set(endpoints) - set(ready))}")
        time.sleep(every)


def sha256_file(path, chunk=1 << 24):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


class OpenAIBackend:
    """run(out, jobs) over /v1/chat/completions. `model` is the name the server knows the model by (LM Studio model key; llama-server ignores
    it), `model_file` and `model_sha` name the GGUF (the cache key's model id), `tok` is the HF tokenizer of the same model (prompt-limit check,
    max_tokens, prompt_tokens_local). `cache_prompt` None = not sent (LM Studio); True/False = llama-server's prompt cache switch."""

    def __init__(self, endpoints, model, model_file, model_sha, tok, seed=0, max_len=32768, limit=30000, timeout=3600, retries=3,
                 cache_prompt=None, log=print, post=http_post):
        self.endpoints = [e.rstrip("/") for e in endpoints]
        self.model, self.model_file, self.model_sha, self.tok = model, model_file, model_sha, tok
        self.model_id = f"{model_file}@{model_sha[:16]}"
        self.seed, self.max_len, self.limit, self.timeout, self.retries = seed, max_len, limit, timeout, retries
        self.cache_prompt, self.log, self.post = cache_prompt, log, post
        self._lock = threading.Lock()

    def chat(self, text):
        return NV.chat_text(self.tok, text)

    def _body(self, prompt, max_tokens, schema):
        body = {"model": self.model, "prompt": self.chat(prompt).removeprefix(BOS), "temperature": 0, "seed": self.seed,
                "max_tokens": max_tokens, "stream": False}
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
            body["json_schema"] = schema
        if self.cache_prompt is not None:
            body["cache_prompt"] = self.cache_prompt
        return body

    def call(self, endpoint, prompt, max_tokens, schema):
        """One request -> (text, finish_reason, usage, seconds). Transport errors are retried `retries` times; SchemaRejected is not."""
        for attempt in range(self.retries + 1):
            t0 = time.time()
            try:
                r = self.post(f"{endpoint}/v1/completions", self._body(prompt, max_tokens, schema), self.timeout)
            except SchemaRejected:
                raise
            except Exception as e:  # noqa: BLE001 - connection reset, timeout, 5xx
                if attempt == self.retries:
                    raise
                self.log(f"  {endpoint}: {type(e).__name__} {str(e)[:200]}; retry {attempt + 1}/{self.retries}")
                time.sleep(5 * (attempt + 1))
                continue
            ch = r["choices"][0]
            return ch.get("text") or "", ch.get("finish_reason"), r.get("usage") or {}, time.time() - t0

    def _row(self, it, endpoint, guided, text, finish, usage, secs):
        parsed, errors = NV.parse_answer(text, it["job"], it["schema"])
        return {"prompt_sha": hashlib.sha256(it["prompt"].encode("utf-8")).hexdigest(), "model": self.model_file, "revision": self.model_sha,
                "backend": "openai", "endpoint": endpoint, "params": it["params"], "run_tag": it["job"]["run_tag"], "job": it["job"]["job"],
                "format": it["job"]["format"], "guided": guided, "finish_reason": finish, "raw": text, "parsed": parsed, "errors": errors,
                "prompt_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
                "prompt_tokens_local": it["n"], "batch_seconds": round(secs, 2), "batch_size": 1, "job_seconds": round(secs, 3)}

    def _job(self, it, endpoint):
        """Run one job on `endpoint` with the retry rule; writes its cache row and returns it."""
        try:
            row = self._row(it, endpoint, True, *self.call(endpoint, it["prompt"], it["max_tokens"], it["schema"]))
        except SchemaRejected as e:
            self.log(f"  {it['job']['job']}: schema rejected ({str(e)[:200]}), unguided")
            row = self._row(it, endpoint, False, *self.call(endpoint, it["prompt"], it["max_tokens"], None))
        if row["errors"] and row["guided"]:
            row2 = self._row(it, endpoint, False, *self.call(endpoint, it["prompt"], it["max_tokens"], None))
            best = dict(row2 if len(row2["errors"]) < len(row["errors"]) else row)
            best.update(retried=True, prompt_tokens=(row["prompt_tokens"] or 0) + (row2["prompt_tokens"] or 0),
                        output_tokens=(row["output_tokens"] or 0) + (row2["output_tokens"] or 0),
                        job_seconds=round(row["job_seconds"] + row2["job_seconds"], 3),
                        guided_raw=row["raw"], guided_errors=row["errors"], guided_finish_reason=row["finish_reason"])
            row = best
        LC.put(it["path"], it["key"], row)
        with self._lock:
            self.log(f"{it['job']['job']}: tokens in {row['prompt_tokens']} out {row['output_tokens']}, errors {len(row['errors'])}, "
                     f"guided {row['guided']}, finish {row['finish_reason']}, {row['job_seconds']:.0f} s, {endpoint}")
        return row

    def todo(self, out, jobs):
        """The jobs without a cached row, with their prompt, schema, token count, max_tokens, params, cache key and response path."""
        out, todo = Path(out), []
        for j in jobs:
            prompt = (out / j["prompt"]).read_text(encoding="utf-8")
            schema = json.loads((out / j["schema"]).read_text(encoding="utf-8"))
            n = NV.prompt_tokens(self.tok, j["job"], prompt, self.limit)
            max_tokens = min(j["max_tokens"], self.max_len - n - 64)
            schema_sha = hashlib.sha256(json.dumps(schema, sort_keys=True).encode("utf-8")).hexdigest()[:16]
            params = {"temperature": 0, "max_tokens": max_tokens, "guided_json": j["schema"], "schema_sha": schema_sha, "seed": self.seed,
                      "api": "completions_raw"}
            k, path = LC.key(self.model_id, params, prompt, j["run_tag"]), out / "responses" / f"{j['job']}.jsonl"
            if LC.get(path, k) is None:
                todo.append({"job": j, "prompt": prompt, "schema": schema, "n": n, "max_tokens": max_tokens, "params": params, "key": k,
                             "path": path})
        return todo

    def run(self, out, jobs):
        todo = self.todo(out, jobs)
        self.log(f"{len(jobs) - len(todo)} cached, {len(todo)} to run on {len(self.endpoints)} endpoint(s)")
        free = queue.Queue()
        for ep in self.endpoints:
            free.put(ep)

        def work(it):
            ep = free.get()
            try:
                return self._job(it, ep)
            finally:
                free.put(ep)

        t0 = time.time()
        with ThreadPoolExecutor(max_workers=len(self.endpoints)) as ex:
            rows = list(ex.map(work, todo))
        if todo:
            self.log(f"{len(todo)} jobs took {time.time() - t0:.0f} s")
        return {"jobs": len(jobs), "run": len(todo), "parse_errors": sum(bool(r["errors"]) for r in rows)}

    def smoke(self, endpoint=None):
        """One tiny guided call per endpoint (default: all); returns {endpoint: (finish_reason, text, ok)}. ok = "stop" and {"a": "x"|"y"}."""
        res = {}
        for ep in [endpoint] if endpoint else self.endpoints:
            text, fin, _usage, _s = self.call(ep, 'Return {"a": "x"} as JSON.', 20, SMOKE_SCHEMA)
            try:
                ok = fin == "stop" and json.loads(text).get("a") in ("x", "y")
            except (ValueError, AttributeError):
                ok = False
            res[ep] = (fin, text, ok)
        return res


TOKENIZER = Path(__file__).resolve().parents[2] / "server" / "tokenizer_llama31"   # meta-llama/Llama-3.1-8B-Instruct @ 0e9e39f2 (llama8b setting)


def load_tokenizer(path=TOKENIZER):
    """The Llama-3.1 tokenizer files kept in the repo (the gated HF repo needs no login on the server)."""
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(path))


def add_args(ap):
    """The backend switches of the wf_v5.5 runners."""
    ap.add_argument("--backend", choices=("vllm", "openai"), default="openai",
                    help="vllm = the Colab notebooks (unchanged); openai = LM Studio / llama-server over HTTP")
    ap.add_argument("--endpoints", default="http://localhost:1234", help="comma-separated base URLs (one per server)")
    ap.add_argument("--model", default="meta-llama-3.1-8b-instruct", help="model name sent to the server (LM Studio key)")
    ap.add_argument("--gguf", required=False, help="path of the GGUF file the servers load (its name and sha256 go into the cache key)")
    ap.add_argument("--gguf-sha", help="sha256 of the GGUF (skips hashing the file)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cache-prompt", choices=("unset", "on", "off"), default="unset", help="llama-server prompt cache (LM Studio: unset)")
    ap.add_argument("--tokenizer", type=Path, default=TOKENIZER, help="folder of the HF tokenizer files")
    ap.add_argument("--ctx", type=int, default=32768, help="server context (-c); wf_v5.7: F16 uses 16384. Prompt cap = ctx - 2768 "
                    "(30000 at 32768, unchanged), answer max_tokens <= ctx - prompt - 64")


def from_args(a, log=print):
    """OpenAIBackend from add_args' switches. --backend vllm is refused here: the vLLM path is the Colab notebook."""
    if a.backend != "openai":
        raise SystemExit("--backend vllm runs in the Colab notebooks; this runner needs --backend openai")
    if not (a.gguf or a.gguf_sha):
        raise SystemExit("give --gguf (or --gguf-sha with the file name in --gguf)")
    sha = a.gguf_sha or sha256_file(a.gguf)
    cache = {"unset": None, "on": True, "off": False}[a.cache_prompt]
    return OpenAIBackend([e for e in a.endpoints.split(",") if e], a.model, Path(a.gguf or "model.gguf").name, sha,
                         load_tokenizer(a.tokenizer), seed=a.seed, cache_prompt=cache, log=log, max_len=a.ctx, limit=a.ctx - 2768)
