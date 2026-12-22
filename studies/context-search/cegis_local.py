"""Greedy Qwen repair using the pinned, loopback-only llama.cpp runtime."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
import re
from urllib.parse import urlsplit


ALIAS = "qwen-coder-7b"
SETTING = "local:qwen2.5-coder-7b"


def _payload(request):
    from inference import GENERATION
    if (request["model"] != SETTING or request["temperature"] != 0
            or request["max_output_tokens"] != 1024 or request["store"] is not False):
        raise ValueError("Expected the fixed Qwen repair setting.")
    return dict(GENERATION, model=ALIAS, max_tokens=request["max_output_tokens"], stream=False,
                messages=[{"role": "system", "content": request["instructions"]},
                          {"role": "user", "content": request["input"]}])


def _metadata():
    from inference import MANIFEST, SERVER_ARGS
    return {"runtime": MANIFEST["runtime"], "model_snapshot": MANIFEST["models"][ALIAS],
            "server_args": SERVER_ARGS}


def _extract(text):
    # Keep experiment.expression's fence and assignment rules without importing
    # experiment or its benchmark data during the public repair phase.
    text = text.strip()
    blocks = re.findall(r"`{3}[^\n`]*\n([\s\S]*?)`{3}", text)
    if len(blocks) > 1 or ("`" * 3 in text and not blocks):
        return ""
    text = (blocks[0] if blocks else text).strip()
    named = re.match(r"^(?:\[[^\]\n]+\]|[\w\u3400-\u9fff][\w\u3400-\u9fff \-]{0,70})\s*:?=(?!=)\s*", text)
    if named and not re.match(r"^(VAR|RETURN|IF|SWITCH)\b", text, re.I):
        text = text[named.end():]
    return text.strip()


def validate(request, record):
    """Rebuild the wire payload and parse the raw response without opening a server."""
    from inference import fingerprint
    if (record["payload"] != _payload(request) or record["settings"] != _metadata()
            or record["sha256"] != fingerprint([record["payload"], record["response"]])):
        raise ValueError("Local model, payload or receipt changed.")
    response = record["response"]
    if response["model"] != ALIAS or len(response["choices"]) != 1:
        raise ValueError("Unexpected local completion identity or count.")
    choice = response["choices"][0]
    content, reason = choice["message"]["content"], choice["finish_reason"]
    if (choice["message"]["role"] != "assistant" or not isinstance(content, str)
            or reason not in ("length", "stop")):
        raise ValueError("Invalid local model completion.")
    usage = response["usage"]
    n, m = usage["prompt_tokens"], usage["completion_tokens"]
    if (type(n) is not int or type(m) is not int or not 0 < n <= 8192
            or not 0 <= m <= request["max_output_tokens"] or n + m != usage["total_tokens"]):
        raise ValueError("Inconsistent token counts.")
    return _extract(content) if reason == "stop" else ""


@contextmanager
def runner():
    """One verified server for all trials. No proxies, redirects or retries."""
    from inference import checked_server, fingerprint, model_server, runtime_root, utc_now
    from lab_paths import ROOT
    root = runtime_root(os.environ.get("DAXLAB_LLM_HOME") or ROOT.parent / "本地推理环境")
    with model_server(root, checked_server(root), ALIAS) as endpoint:
        url = urlsplit(endpoint)
        if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port:
            raise ValueError("The model server must be on loopback.")

        def call(request):
            payload = _payload(request)
            start = utc_now()
            conn = HTTPConnection("127.0.0.1", url.port, timeout=300)
            try:
                conn.request("POST", "/v1/chat/completions",
                             body=json.dumps(payload, ensure_ascii=False).encode(),
                             headers={"Content-Type": "application/json"})
                with conn.getresponse() as reply:
                    if reply.status != 200:
                        raise RuntimeError(f"Local model call failed with HTTP {reply.status}.")
                    response = json.load(reply)
            finally:
                conn.close()
            return dict(payload=payload, settings=_metadata(), response=response, started_utc=start,
                        finished_utc=utc_now(), sha256=fingerprint([payload, response]))

        yield call
