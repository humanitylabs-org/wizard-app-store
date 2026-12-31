#!/usr/bin/env python3
"""Claude's safety refusals reach the owner as refusals in the Hermes Agent Wizard image (wizard-app-store#115).

Usage: python3 scripts/check-claude-refusal.py <image>
Runs the image's real Hermes, DirectSDK plugin and Claude Code against a stand-in api.anthropic.com inside a
throwaway container with `--network none`: no login, no model, no internet. One `hermes chat` turn per answer:
  refusal   stop_reason "refusal", output tokens but no text: one request, the safety-refusal message, no retries;
  reply     an ordinary answer: one request, the answer shown;
  empty     first an answer with no content that is not a refusal: Hermes still asks again and shows the next answer;
  thinking  first a thinking-only answer: handled as that Hermes version always did.
Claude Code must also stay quiet (telemetry off): it only asks for answers and reads its own login's profile.
"""
import json
import subprocess
import sys

REASON = "Stand-in refusal for the check."
REPLY = "Teal notebooks it is."
THOUGHT = "Hmm."
PROBE = r'''
import json, os, ssl, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
REASON, REPLY, THOUGHT = sys.argv[1:4]
T = Path("/tmp/check"); T.mkdir()
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", str(T / "key.pem"),
                "-out", str(T / "cert.pem"), "-subj", "/CN=api.anthropic.com",
                "-addext", "subjectAltName=DNS:api.anthropic.com"], check=True, capture_output=True)
mode, turns, other = "reply", [], []
PROMPT = "Which notebooks should I buy?"


def events(kind):
    usage = {"input_tokens": 10, "output_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    yield {"type": "message_start", "message": {"id": "msg_check", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                                                "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}}
    block = {"reply": ({"type": "text", "text": ""}, [{"type": "text_delta", "text": REPLY}]),
             "thinking": ({"type": "thinking", "thinking": "", "signature": ""},
                          [{"type": "thinking_delta", "thinking": THOUGHT}, {"type": "signature_delta", "signature": "c2ln"}])}.get(kind)
    if block:
        yield {"type": "content_block_start", "index": 0, "content_block": block[0]}
        for delta in block[1]:
            yield {"type": "content_block_delta", "index": 0, "delta": delta}
        yield {"type": "content_block_stop", "index": 0}
    stop = {"stop_reason": "end_turn", "stop_sequence": None}
    if kind == "refusal":
        stop = {"stop_reason": "refusal", "stop_sequence": None, "stop_details": {"type": "refusal", "category": "bio", "explanation": REASON}}
    yield {"type": "message_delta", "delta": stop, "usage": {**usage, "output_tokens": 787}}
    yield {"type": "message_stop"}


class Anthropic(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args): pass

    def answer(self, kind, body):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        other.append("GET " + self.path)
        self.answer("application/json", b"{}")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path.split("?")[0] != "/v1/messages":
            other.append("POST " + self.path)
            return self.answer("application/json", b"{}")
        asked = json.loads(body)
        # Hermes also asks for a chat title, without tools: always answer that one normally.
        turn = bool(asked.get("tools"))
        if turn:
            turns.append(asked.get("model"))
        kind = mode if turn and (mode == "refusal" or len(turns) == 1) else "reply"
        self.answer("text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events(kind)).encode())


server = ThreadingHTTPServer(("127.0.0.1", 443), Anthropic)
tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
tls.load_cert_chain(T / "cert.pem", T / "key.pem")
server.socket = tls.wrap_socket(server.socket, server_side=True)
threading.Thread(target=server.serve_forever, daemon=True).start()

login = T / "claude"; login.mkdir(mode=0o700)
(login / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
    "accessToken": "stand-in", "refreshToken": "stand-in", "expiresAt": int(time.time() + 86400) * 1000,
    "scopes": ["user:inference", "user:profile"], "subscriptionType": "max"}}))
result = {}
for mode in ("refusal", "reply", "empty", "thinking"):
    home = T / mode; home.mkdir()
    (home / "config.yaml").write_text("model:\n  provider: claude-subscription-directsdk-experimental\n  default: claude-opus-5-5\n")
    turns.clear()
    done = subprocess.run(["hermes", "chat", "-q", PROMPT, "--oneshot"], capture_output=True, text=True, timeout=280,
                          env={**os.environ, "HOME": str(home), "HERMES_HOME": str(home), "SSL_CERT_FILE": str(T / "cert.pem"),
                               "NODE_EXTRA_CA_CERTS": str(T / "cert.pem"), "CLAUDE_SUBSCRIPTION_DIRECTSDK_CONFIG_DIR": str(login)})
    log = home / "logs" / "agent.log"
    result[mode] = {"requests": len(turns), "shown": done.stdout + done.stderr,
                    "log": [l[-400:] for l in log.read_text().splitlines() if "WARNING" in l or "Turn ended" in l] if log.exists() else []}
print("RESULT " + json.dumps({"turns": result, "other_requests": sorted(set(other))}))
'''


def main(image: str) -> None:
    out = subprocess.run(["docker", "run", "--rm", "--network", "none", "--add-host", "api.anthropic.com:127.0.0.1",
                          "--sysctl", "net.ipv4.ip_unprivileged_port_start=0", "--user", "1000:1000", "--read-only",
                          "--tmpfs", "/tmp:rw,mode=1777", "-e", "HOME=/tmp", "--entrypoint", "/opt/hermes/.venv/bin/python",
                          image, "-c", PROBE, REASON, REPLY, THOUGHT], capture_output=True, text=True, timeout=1200)
    line = next((l for l in out.stdout.splitlines() if l.startswith("RESULT ")), None)
    if out.returncode or line is None:
        sys.exit(f"refusal check could not run on {image}:\n{out.stdout[-2000:]}\n{out.stderr[-4000:]}")
    seen = json.loads(line[len("RESULT "):])
    turns = seen["turns"]
    refusal, reply = turns["refusal"], turns["reply"]
    wrong = [what for what, ok in (
        ("a refusal is not retried", refusal["requests"] == 1),
        ("a refusal says the safety filter refused", "safety" in refusal["shown"].lower() and REASON in refusal["shown"]),
        ("a refusal is not called an empty reply", not any("Empty response" in l for l in refusal["log"])),
        ("an ordinary reply is shown after one request", reply["requests"] == 1 and REPLY in reply["shown"]),
        ("an empty reply is still retried", turns["empty"]["requests"] == 2 and REPLY in turns["empty"]["shown"]),
        # Hermes v2026.9.24 shows a thinking-only answer as the reply; newer cores ask for the missing text.
        ("a thinking-only reply is handled as before", (turns["thinking"]["requests"], True) in
         ((1, THOUGHT in turns["thinking"]["shown"]), (2, REPLY in turns["thinking"]["shown"]))),
        # Reading the login's own profile is part of starting up; anything else is telemetry or a flag fetch.
        ("Claude Code sends no telemetry", set(seen["other_requests"]) <= {"GET /api/oauth/profile"}),
    ) if not ok]
    if wrong:
        sys.exit(f"refusal check failed on {image}: {'; '.join(wrong)}\n{json.dumps(seen, indent=1)}")
    print(json.dumps({"refusal_check": "passed", "requests": {k: v["requests"] for k, v in turns.items()}}))


if __name__ == "__main__":
    main(sys.argv[1])
