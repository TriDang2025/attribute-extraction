"""wf_v5.5 L1: the OpenAI-style backend (s1a/openai_v55.py), against a fake post function and a real local HTTP server."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from s1a import llm_cache as LC  # noqa: E402
from s1a import openai_v55 as O  # noqa: E402

SCHEMA = {"type": "object", "properties": {"joins": {"type": "array"}}, "required": ["joins"]}


class Tok:
    """Minimal HF-tokenizer stand-in: chat template + whitespace tokens."""

    def apply_chat_template(self, msgs, tokenize=False, add_generation_prompt=True):
        return f"<|begin_of_text|><user>{msgs[0]['content']}<assistant>"

    def __call__(self, text, add_special_tokens=False):
        return type("Enc", (), {"input_ids": text.split()})()


def jobs(tmp, n=3):
    (tmp / "prompts").mkdir()
    out = []
    for i in range(n):
        (tmp / "prompts" / f"j{i}.txt").write_text(f"prompt number {i}", encoding="utf-8")
        (tmp / "prompts" / f"j{i}.schema.json").write_text(json.dumps(SCHEMA), encoding="utf-8")
        out.append({"job": f"j{i}", "prompt": f"prompts/j{i}.txt", "schema": f"prompts/j{i}.schema.json", "max_tokens": 100,
                    "run_tag": "t", "format": "dupcheck", "family": "dupcheck_l2"})
    return out


def answer(text, finish="stop"):
    return {"choices": [{"text": text, "finish_reason": finish}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}


def backend(post, endpoints=("http://a",), **kw):
    return O.OpenAIBackend(list(endpoints), "m", "model.gguf", "ab" * 32, Tok(), log=lambda *_: None, post=post, **kw)


def test_request_body_and_row(tmp_path):
    seen = []

    def post(url, body, timeout):
        seen.append((url, body))
        return answer('{"joins": []}')

    b = backend(post)
    info = b.run(tmp_path, jobs(tmp_path, 1))
    assert info == {"jobs": 1, "run": 1, "parse_errors": 0}
    url, body = seen[0]
    assert url == "http://a/v1/completions"
    assert body["temperature"] == 0 and body["seed"] == 0 and body["prompt"] == "<user>prompt number 0<assistant>"
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA and body["json_schema"] == SCHEMA and "cache_prompt" not in body
    row = json.loads((tmp_path / "responses" / "j0.jsonl").read_text(encoding="utf-8"))
    assert LC.get(tmp_path / "responses" / "j0.jsonl", row["key"]) == row
    assert row["guided"] is True and row["parsed"] == {"joins": []} and row["errors"] == []
    assert row["prompt_tokens"] == 7 and row["output_tokens"] == 3 and row["prompt_tokens_local"] == 3 and row["endpoint"] == "http://a"
    assert b.model_id == "model.gguf@" + "ab" * 8


def test_cached_jobs_are_skipped(tmp_path):
    calls = []
    b = backend(lambda u, body, t: calls.append(1) or answer('{"joins": []}'))
    js = jobs(tmp_path, 2)
    b.run(tmp_path, js)
    assert b.run(tmp_path, js)["run"] == 0 and len(calls) == 2


def test_parse_error_retries_unguided_once(tmp_path):
    bodies = []

    def post(url, body, timeout):
        bodies.append(body)
        return answer('{"joins": [' if "response_format" in body else '{"joins": []}')

    b = backend(post)
    b.run(tmp_path, jobs(tmp_path, 1))
    row = json.loads((tmp_path / "responses" / "j0.jsonl").read_text(encoding="utf-8"))
    assert len(bodies) == 2 and "response_format" not in bodies[1]
    assert row["retried"] and row["guided"] is False and row["errors"] == [] and row["prompt_tokens"] == 14 and row["guided_raw"] == '{"joins": ['


def test_schema_rejected_runs_unguided(tmp_path):
    def post(url, body, timeout):
        if "response_format" in body:
            raise O.SchemaRejected("bad schema")
        return answer('{"joins": []}')

    backend(post).run(tmp_path, jobs(tmp_path, 1))
    row = json.loads((tmp_path / "responses" / "j0.jsonl").read_text(encoding="utf-8"))
    assert row["guided"] is False and row["errors"] == [] and "retried" not in row


def test_transport_errors_are_retried_then_raised(tmp_path, monkeypatch):
    monkeypatch.setattr(O.time, "sleep", lambda s: None)
    n = []

    def flaky(url, body, timeout):
        n.append(1)
        if len(n) < 3:
            raise ConnectionResetError("reset")
        return answer('{"joins": []}')

    assert backend(flaky, retries=3).run(tmp_path, jobs(tmp_path, 1))["parse_errors"] == 0 and len(n) == 3

    def dead(url, body, timeout):
        raise ConnectionRefusedError("down")

    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ConnectionRefusedError):
        backend(dead, retries=1).run(other, jobs(other, 1))


def test_cache_prompt_switch_is_sent(tmp_path):
    seen = []
    backend(lambda u, body, t: seen.append(body) or answer('{"joins": []}'), cache_prompt=False).run(tmp_path, jobs(tmp_path, 1))
    assert seen[0]["cache_prompt"] is False


def test_prompt_over_limit_raises(tmp_path):
    with pytest.raises(ValueError):
        backend(lambda *a: answer("{}"), limit=2).run(tmp_path, jobs(tmp_path, 1))


# ---------------------------------------------------------------- real HTTP: two local servers, the queue uses both
def serve(name, hits):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self._send({"data": [{"id": name}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            hits.append(name)
            if body["max_tokens"] == 20:          # smoke test
                return self._send(answer('{"a": "x"}'))
            self._send(answer('{"joins": []}'))

        def _send(self, obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_two_real_endpoints(tmp_path):
    hits = []
    s1, e1 = serve("one", hits)
    s2, e2 = serve("two", hits)
    try:
        eps = [e1, e2]
        assert O.wait_ready(eps, timeout=10) == {e1: ["one"], e2: ["two"]}
        b = O.OpenAIBackend(eps, "m", "model.gguf", "0" * 64, Tok(), log=lambda *_: None)
        assert all(ok for _f, _t, ok in b.smoke().values())
        info = b.run(tmp_path, jobs(tmp_path, 8))
        assert info == {"jobs": 8, "run": 8, "parse_errors": 0}
        assert hits.count("one") >= 2 and hits.count("two") >= 2       # 1 smoke each + jobs spread over both
    finally:
        s1.shutdown()
        s2.shutdown()


def test_wait_ready_times_out():
    with pytest.raises(RuntimeError):
        O.wait_ready(["http://127.0.0.1:9"], timeout=0, every=0)
