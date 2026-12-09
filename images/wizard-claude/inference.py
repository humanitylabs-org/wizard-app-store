"""Isolated subscription inference and router ingress (stdlib only)."""
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import threading
import time

MAX_BODY = 256 * 1024
CODES = {"signed_out", "expired", "limit", "unreachable", "provider_error"}
SLOTS = threading.BoundedSemaphore(2)
TIMEOUT_S = 120
from warm_spare import WarmSpare
FAST_SPARE = WarmSpare()
# Canonical CLI usage id and its explicitly supported immutable snapshot.
SNAPSHOTS = {"claude-haiku-4-5": {"claude-haiku-4-5-20251001"}}


class Fault(Exception):
    def __init__(self, code="provider_error", message="Provider inference failed.", status=502):
        self.code, self.status = code, status
        super().__init__(message)

    def payload(self):
        return {"type": "error", "code": self.code, "message": str(self)}


def admit(headers):
    """Same grants file shape as the router; no owner/browser credentials accepted."""
    refused = {"origin", "tailscale-user-login", "x-forwarded-for", "forwarded", "x-real-ip"}
    if any(k.lower() in refused or k.lower().startswith("cf-") for k in headers):
        raise Fault(message="Inference is box-only.", status=403)
    path = os.environ.get("WIZARD_GRANTS_FILE")
    grants = {"enforce": False, "incoming": []}
    if path:
        try:
            grants = json.loads(Path(path).read_text())
            if type(grants.get("enforce")) is not bool or not isinstance(grants.get("incoming"), list):
                raise ValueError()
            for row in grants["incoming"]:
                if not isinstance(row, dict) or not isinstance(row.get("from"), str) or not isinstance(row.get("sha256"), str) or len(row["sha256"]) != 64 or any(c not in "0123456789abcdef" for c in row["sha256"]):
                    raise ValueError()
        except (OSError, ValueError, TypeError, AttributeError):
            raise Fault(message="Grants configuration is unavailable or invalid.", status=503) from None
    token = headers.get("X-Wizard-Grant", "")
    digest = hashlib.sha256(token.encode()).hexdigest()
    for row in grants["incoming"]:
        if token and hmac.compare_digest(digest, row["sha256"]):
            if row["from"] != "wizard-connection-router":
                raise Fault(message="Only the connection router may infer.", status=403)
            return True
    if grants["enforce"]:
        raise Fault(message="Unknown router grant.", status=403)
    logging.getLogger("inference").warning("Unknown router grant (report-only); caller identity is unverified")
    return False


def body(handler):
    if handler.headers.get("Transfer-Encoding") or handler.headers.get("Content-Encoding"):
        raise Fault(message="Encoded request bodies are unsupported.", status=415)
    if handler.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
        raise Fault(message="JSON only.", status=415)
    try:
        n = int(handler.headers.get("Content-Length", "0"))
        if not 0 < n <= MAX_BODY:
            raise ValueError()
    except ValueError:
        raise Fault("limit", "Invalid request size.", 413) from None
    def pairs(rows):
        out = {}
        for k, v in rows:
            if k in out:
                raise ValueError()
            out[k] = v
        return out
    try:
        data = json.loads(handler.rfile.read(n), object_pairs_hook=pairs)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (ValueError, UnicodeError):
        raise Fault(message="Invalid JSON object.", status=400) from None


def validate(data, models):
    allowed = {"model", "system", "messages", "max_tokens", "stream", "abilities"}
    m = next((m for m in models if m["id"] == data.get("model")), None)
    messages = data.get("messages")
    abilities = data.get("abilities", [])
    if (set(data) - allowed or m is None or not isinstance(data.get("system", ""), str)
            or data.get("stream", True) is not True
            or not isinstance(messages, list) or not 1 <= len(messages) <= 128
            or any(not isinstance(v, dict) or set(v) != {"role", "content"}
                   or v["role"] not in ("user", "assistant") or not isinstance(v["content"], str) for v in messages)
            or not isinstance(abilities, list) or any(not isinstance(a, str) or a not in m["abilities"] for a in abilities)
            or type(data.get("max_tokens", 8192)) is not int or not 1 <= data.get("max_tokens", 8192) <= 32768):
        raise Fault(message="Invalid inference contract or unsupported model/ability.", status=400)
    return data


def start(handler):
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Accel-Buffering", "no")
    handler.end_headers()


def emit(handler, event):
    handler.wfile.write(("event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n").encode())
    handler.wfile.flush()


def models():
    try:
        rows = json.loads(Path(os.environ.get("WIZARD_CLAUDE_MODELS_FILE", Path(__file__).with_name("models.json"))).read_text())["models"]
        if not isinstance(rows, list) or not rows:
            raise ValueError()
        seen = set()
        for m in rows:
            if (not isinstance(m, dict) or not isinstance(m.get("id"), str) or not m["id"] or m["id"].startswith("-")
                    or m["id"] in seen or not isinstance(m.get("label"), str) or m.get("tier") not in ("fast", "standard", "frontier")
                    or not isinstance(m.get("abilities"), list) or any(a not in ("text", "streaming", "web_search") for a in m["abilities"])):
                raise ValueError()
            seen.add(m["id"])
        return rows
    except (OSError, ValueError, TypeError, KeyError):
        raise Fault(message="Model configuration is unavailable or invalid.", status=503) from None


def credential(directory):
    # Explicit service env token is useful for isolated deployments; never persisted.
    token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    if token:
        return token
    try:
        auth = json.loads((Path(directory) / ".credentials.json").read_text()).get("claudeAiOauth", {})
        if not auth.get("accessToken"):
            raise Fault("signed_out", "Connect Claude first.", 401)
        if auth.get("expiresAt", 0) <= time.time() * 1000:
            raise Fault("expired", "Claude sign-in expired; renew in the connection app.", 401)
        return auth["accessToken"]
    except FileNotFoundError:
        raise Fault("signed_out", "Connect Claude first.", 401) from None
    except (OSError, ValueError, TypeError, AttributeError):
        raise Fault(message="Claude sign-in is unavailable.") from None


def failure(event):
    # Classify privately, never return provider output (it can contain prompt/token data).
    text = json.dumps(event).lower()
    if any(s in text for s in ("rate_limit", "rate limit", "usage limit", "hit your limit", "429")):
        return "limit"
    if any(s in text for s in ("expired", "authentication_error", "invalid oauth", "401")):
        return "expired"
    if any(s in text for s in ("not logged in", "login required", "signed out")):
        return "signed_out"
    if any(s in text for s in ("connection error", "unreachable", "timed out", "econn")):
        return "unreachable"
    return "provider_error"


def kill(child):
    if child and child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


AGENT_INFER = "/api/plugins/wizard-os/infer/claude"


def agent_run(data):
    """A Claude sign-in added through the agent's account pool lives only in Hermes (wizard-app-store#104), so this
    app has no token for it. The wizard-os plugin answers the same request with the account the agent itself uses
    (POST /infer/claude); this relays its delta/done stream. The dashboard login is this app's own install login."""
    import http.cookiejar
    import urllib.error
    import urllib.request
    from pool_client import agent_url
    origin = agent_url("claude")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    login = json.dumps({"provider": "basic", "username": os.environ.get("WIZARD_CLAUDE_HERMES_USER", "hermes"),
                        "password": os.environ.get("WIZARD_CLAUDE_HERMES_PASSWORD", "")}).encode()
    payload = {k: data[k] for k in ("model", "messages") if k in data}
    payload.update(system=data.get("system", ""), max_tokens=data.get("max_tokens", 8192), stream=True)
    deadline = time.monotonic() + TIMEOUT_S
    stage = "login"
    try:
        with opener.open(urllib.request.Request(origin + "/auth/password-login", data=login, method="POST",
                                                headers={"Content-Type": "application/json"}), timeout=15) as r:
            r.read()
        stage = "infer"
        response = opener.open(urllib.request.Request(origin + AGENT_INFER, data=json.dumps(payload).encode(), method="POST",
                                                      headers={"Content-Type": "application/json", "Accept": "text/event-stream"}),
                               timeout=TIMEOUT_S)
    except urllib.error.HTTPError as e:
        try:
            code = (json.loads(e.read(MAX_BODY)).get("error") or {}).get("code")
        except (ValueError, TypeError, AttributeError, OSError):
            code = None
        finally:
            e.close()
        if stage == "login":
            raise Fault("unreachable", "Your agent did not accept this app's login.", 503) from None
        if e.code == 404:
            raise Fault("signed_out", "Connect Claude first; this agent can't lend its Claude sign-in to one-off calls yet.", 401) from None
        code = code if code in CODES else {401: "signed_out", 429: "limit", 503: "unreachable"}.get(e.code, "provider_error")
        raise Fault(code, "Your agent's Claude sign-in did not answer.", e.code if e.code in (400, 401, 403, 413, 429, 503) else 502) from None
    except (OSError, ValueError):
        raise Fault("unreachable", "Can't reach your agent for its Claude sign-in.", 503) from None
    with response:
        if response.headers.get_content_type() != "text/event-stream":
            raise Fault(message="Agent did not stream.")
        kind, total, texts = "", 0, []
        while True:
            if time.monotonic() >= deadline:
                raise Fault("unreachable", "Claude inference timed out.")
            try:
                raw = response.readline(MAX_BODY + 1)
            except OSError:
                raise Fault("unreachable", "Agent stream failed.") from None
            total += len(raw)
            if not raw or total > 4 * 1024 * 1024:
                raise Fault("limit" if raw else "provider_error", "Agent stream ended without a completed answer.")
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:"):
                try:
                    event = json.loads(line[5:])
                except ValueError:
                    raise Fault(message="Malformed agent stream.") from None
                if not isinstance(event, dict):
                    raise Fault(message="Malformed agent stream.")
                if kind == "delta" and isinstance(event.get("text"), str):
                    texts.append(event["text"])
                    if sum(len(t.encode()) for t in texts) > data.get("max_tokens", 8192) * 8:
                        raise Fault("limit", "Visible output exceeded its limit.")
                    yield {"type": "delta", "text": event["text"]}
                elif kind == "done":
                    model, usage = event.get("model"), event.get("usage")
                    snapshot = isinstance(model, str) and (model == data["model"] or model in SNAPSHOTS.get(data["model"], set())
                                                           or (model.startswith(data["model"] + "-") and model[len(data["model"]) + 1:].isdigit()))
                    if event.get("ok") is not True or not snapshot or not isinstance(usage, dict) or type(usage.get("output_tokens")) is not int:
                        raise Fault(message="Effective model or completion differs from the approved request.")
                    if usage["output_tokens"] > data.get("max_tokens", 8192):
                        raise Fault("limit", "Output token limit exceeded.")
                    yield {"type": "done", "model": data["model"], "usage": usage}
                    return
                else:
                    code = (event.get("error") or {}).get("code") if kind == "error" else None
                    raise Fault(code if code in CODES else "provider_error", "Claude did not complete inference.")


def run(data, cli, directory, work):
    """Yield provisional text; done requires the CLI's successful effective-model result."""
    try:
        token = credential(directory)
    except Fault as e:
        # No sign-in of this app's own: the agent's pool sign-in answers (text only; web search needs the CLI).
        if (e.code != "signed_out" or not os.environ.get("WIZARD_CLAUDE_HERMES_PASSWORD")
                or "web_search" in data.get("abilities", [])):
            raise
        yield from agent_run(data)
        return
    fast = data["model"] == "claude-haiku-4-5" and "web_search" not in data.get("abilities", [])
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="infer-", dir=work) as root:
        root = Path(root)
        for folder in (root / "home", root / "config", root / "cwd"):
            folder.mkdir(mode=0o700)
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(root / "home"),
               "CLAUDE_CONFIG_DIR": str(root / "config"), "TMPDIR": str(root), "LANG": "C.UTF-8",
               "CLAUDE_CODE_OAUTH_TOKEN": token, "DISABLE_AUTOUPDATER": "1",
               "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
        if fast:
            env.update(CLAUDE_CODE_DISABLE_THINKING="1", MAX_THINKING_TOKENS="0")
        web = "web_search" in data.get("abilities", [])
        tools = "WebSearch" if web else ""
        argv = [cli, "-p", "--safe-mode", "--system-prompt", data.get("system", ""), "--no-session-persistence",
                "--tools", tools, "--allowedTools", tools, "--disable-slash-commands", "--setting-sources", "",
                "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--model", data["model"],
                "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--max-turns", "8" if web else "1"]
        if fast:
            argv += ["--input-format", "stream-json"]
        prompt = (data["messages"][0]["content"] if len(data["messages"]) == 1 and data["messages"][0]["role"] == "user"
                  else "Reply to the final user message in this supplied conversation:\n" + json.dumps(data["messages"]))
        key = hashlib.sha256(json.dumps([cli, data["model"], data.get("system", ""), token]).encode()).digest()
        def spawn_spare():
            temp = tempfile.TemporaryDirectory(prefix="fast-spare-", dir=work)
            spare_root = Path(temp.name)
            for folder in ("home", "config", "cwd"):
                (spare_root / folder).mkdir(mode=0o700)
            spare_env = {**env, "HOME":str(spare_root/"home"), "CLAUDE_CONFIG_DIR":str(spare_root/"config"), "TMPDIR":str(spare_root)}
            try:
                proc = subprocess.Popen(argv, env=spare_env, cwd=spare_root / "cwd", stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            except Exception:
                temp.cleanup()
                raise
            def dispose():
                kill(proc)
                proc.wait(timeout=5)
                proc.stdin.close()
                proc.stdout.close()
                temp.cleanup()
            return proc, dispose
        if fast:
            prompt = json.dumps({"type":"user", "message":{"role":"user", "content":prompt}}) + "\n"
        child, dispose = None, None
        deadline = time.monotonic() + (30 if fast else TIMEOUT_S)
        try:
            spare = FAST_SPARE.take(key) if fast else None
            if spare:
                child, dispose = spare
            else:
                child = subprocess.Popen(argv, env=env, cwd=root / "cwd", stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            if fast:
                FAST_SPARE.arm(key, spawn_spare)
            def write():
                try:
                    child.stdin.write(prompt.encode())
                    child.stdin.close()
                except OSError:
                    pass
            writer = threading.Thread(target=write, daemon=True)
            writer.start()
            pending = b""
            total = visible = 0
            texts = []
            result = None
            assistant_models = set()
            while True:
                if time.monotonic() >= deadline:
                    raise Fault("unreachable", "Claude inference timed out.")
                if not select.select([child.stdout], [], [], 2)[0]:
                    yield None  # heartbeat also detects disconnected clients
                    continue
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    break
                pending += chunk
                total += len(chunk)
                if total > 4 * 1024 * 1024 or len(pending) > 1024 * 1024:
                    raise Fault("limit", "Claude output exceeded its limit.")
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("type") == "assistant":
                        message = event.get("message", {})
                        if message.get("model"):
                            assistant_models.add(message["model"])
                        for block in message.get("content", []):
                            if block.get("type") == "tool_use" and (not web or block.get("name") != "WebSearch"):
                                raise Fault(message="Unexpected tool use.")
                    if event.get("type") == "stream_event":
                        if event.get("event", {}).get("type") == "message_start":
                            texts = []
                        delta = event.get("event", {}).get("delta", {})
                        if delta.get("type") == "text_delta":
                            text = delta["text"]
                            texts.append(text)
                            visible += len(text.encode())
                            if visible > data.get("max_tokens", 8192):
                                raise Fault("limit", "Visible output exceeded its conservative byte limit.")
                            yield {"type": "delta", "text": text}
                    if event.get("type") == "result":
                        if result is not None:
                            raise Fault(message="Duplicate completion.")
                        result = event
            code = child.wait(timeout=5)
            if pending.strip() or code or not result or result.get("is_error") or result.get("subtype") != "success":
                raise Fault(failure(result), "Claude did not complete inference.")
            used = result.get("modelUsage", {})
            if (set(used) != {data["model"]} or assistant_models - (set(used) | SNAPSHOTS.get(data["model"], set())) or result.get("permission_denials")):
                raise Fault(message="Effective model or tool permission differs from the approved request.")
            if "".join(texts) != result.get("result"):
                raise Fault(message="Final text differs from streamed text.")
            effective = next(iter(used))
            usage = result.get("usage")
            if not isinstance(usage, dict) or type(usage.get("output_tokens")) is not int:
                raise Fault(message="Missing provider usage.")
            if usage["output_tokens"] > data.get("max_tokens", 8192):
                raise Fault("limit", "Output token limit exceeded.")
            yield {"type": "done", "model": effective, "usage": usage}
        except (OSError, subprocess.TimeoutExpired):
            raise Fault("unreachable", "Claude process is unavailable.") from None
        except (ValueError, TypeError, KeyError, AttributeError):
            raise Fault(message="Malformed Claude stream.") from None
        finally:
            kill(child)
            if child:
                child.wait(timeout=5)
                writer.join(timeout=5)
                child.stdin.close()
                child.stdout.close()
            if dispose:
                dispose()


def handle(handler, cli, directory, work):
    started = acquired = False
    try:
        admit(handler.headers)
        handler.connection.settimeout(10)
        data = validate(body(handler), models())
        if not SLOTS.acquire(blocking=False):
            raise Fault("limit", "Inference capacity busy.", 429)
        acquired = True
        events = run(data, cli, directory, work)
        try:
            first = next(events)  # credentials/process errors remain HTTP errors
            start(handler)
            started = True
            def send(event):
                if event is None:
                    handler.wfile.write(b": heartbeat\n\n")
                    handler.wfile.flush()
                else:
                    emit(handler, event)
            send(first)
            for event in events:
                send(event)
        finally:
            events.close()
    except Fault as e:
        if started:
            emit(handler, e.payload())
        else:
            handler.json(e.status, e.payload())
    except (BrokenPipeError, ConnectionResetError, TimeoutError):
        pass
    finally:
        if acquired:
            SLOTS.release()
