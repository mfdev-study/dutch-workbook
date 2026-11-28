"""AI worker: runs one `opencode run` per request and streams its answer as JSON Lines.

It runs as its own system user with no access to the database or Django secrets.
The opencode agent it uses (see opencode.json next to this file) may not use any tool,
so text smuggled into a prompt can make the model say odd things, but cannot act.

POST /run {"prompt": "..."} streams lines like:
    {"event": "start", "model": "opencode/big-pickle"}
    {"event": "line", "text": "..."}       one line of model output
    {"event": "limit", "retry_after": 60}  rate limit hit (HTTP 429), seconds to wait
    {"event": "error", "message": "..."}
    {"event": "done"}
"""

import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = os.environ.get("AI_MODEL", "opencode/big-pickle")
OPENCODE = os.environ.get("AI_OPENCODE", "opencode")
TIMEOUT = int(os.environ.get("AI_TIMEOUT", "300"))
# opencode runs here, outside the project, so it neither sees the code nor picks up its config.
WORKDIR = Path(os.environ.get("AI_WORKDIR") or tempfile.mkdtemp(prefix="dutchai-"))


def opencode_events(prompt):
    """Run opencode and yield its JSON events."""
    cmd = [OPENCODE, "run", "--standalone", "--archived", "--agent", "words"]
    cmd += ["-m", MODEL, "--format", "json", prompt]
    with subprocess.Popen(
        cmd,
        cwd=WORKDIR,
        # opencode finds its project from $PWD, not from the real working directory.
        env=os.environ | {"PWD": str(WORKDIR)},
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as proc:
        watchdog = threading.Timer(TIMEOUT, proc.kill)
        watchdog.start()
        try:
            for raw in proc.stdout:
                try:
                    yield json.loads(raw)
                except ValueError:
                    continue
        finally:
            watchdog.cancel()
            proc.kill()


def run(prompt):
    """Turn opencode events into the worker's own small protocol."""
    yield {"event": "start", "model": MODEL}
    for event in opencode_events(prompt):
        if event.get("type") == "text":
            for line in event["part"].get("text", "").splitlines():
                if line.strip():
                    yield {"event": "line", "text": line}
        elif event.get("type") == "error":
            error = event.get("error") or {}
            # Any rate limit (opencode free tier, Gemini free tier, ...) means "try later".
            if error.get("status") == 429 or error.get("type") == "provider.free-limit":
                yield {"event": "limit", "retry_after": int(error.get("retryAfterMs", 0)) // 1000}
            else:
                yield {"event": "error", "message": str(error.get("message", "AI error"))[:200]}
            return
    yield {"event": "done"}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (http.server API)
        if self.path != "/run":
            self.send_error(404)
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompt = body["prompt"]
        except (TypeError, ValueError, KeyError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/jsonl")
        self.end_headers()
        for item in run(prompt):
            self.wfile.write(json.dumps(item, ensure_ascii=False).encode() + b"\n")
            self.wfile.flush()


if __name__ == "__main__":
    WORKDIR.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "opencode.json", WORKDIR / "opencode.json")
    port = int(os.environ.get("AI_PORT", "8100"))
    # Single-threaded on purpose: one AI call at a time.
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
