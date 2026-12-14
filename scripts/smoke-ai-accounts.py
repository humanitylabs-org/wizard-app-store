#!/usr/bin/env python3
"""AI Accounts + Hermes Agent (Wizard build): logged-out end-to-end checks. Never logs in, never calls a model.

1. Existing /opt/data: the Wizard image leaves pre-existing files byte-identical and ends with the same file set
   as the official image it extends (same minimal fixture, same compose environment).
2. Hermes inside the Wizard image: the DirectSDK provider is discovered (bundled), offered by the provider list,
   and a request on the logged-out shared volume fails with the plugin's own "no usable login" message.
3. The plugin's own unit tests (pinned commit) pass against the Hermes core inside the image.
4. Runtipi-style install of both translated recipes as separate projects on one shared network: they share the
   fixed-name volume; files written by either app's uid are readable and writable by the other; Hermes reaches
   AI Accounts by service name; uninstalling one app (`down -v`, as Runtipi does) keeps the volume.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
AIA = os.environ.get("AI_ACCOUNTS_IMAGE", "wizard-ai-accounts:test")
HERMES = os.environ.get("HERMES_IMAGE", "wizard-hermes-agent:test")
TAG = "zz-aia-smoke-" + secrets.token_hex(3)
PROVIDER = "claude-subscription-directsdk-experimental"
report: dict = {"ai_accounts_image": AIA, "hermes_image": HERMES}


def run(*args, timeout=180, check=True, **kw):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, **kw)
    if check and p.returncode:
        raise RuntimeError(f"{args[:4]} exit {p.returncode}: {(p.stderr or p.stdout)[-800:]}")
    return p.stdout.strip()


def official_image() -> str:
    # HERMES_OFFICIAL_IMAGE: the BASE_IMAGE the image under test was built from (default: the Dockerfile's).
    if os.environ.get("HERMES_OFFICIAL_IMAGE"):
        return os.environ["HERMES_OFFICIAL_IMAGE"]
    text = (ROOT / "images/hermes-agent/Dockerfile").read_text()
    return next(line.split("=", 1)[1] for line in text.splitlines() if line.startswith("ARG BASE_IMAGE="))


def tree(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if p.is_file() and not p.is_symlink():
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


FIXTURE = {
    "config.yaml": "model:\n  provider: openai-codex\n  default: gpt-5.5\nplugins:\n  enabled: []\n",
    "memories/MEMORY.md": "Owner prefers short answers.\n",
    "skills/owner-skill/SKILL.md": "---\nname: owner-skill\ndescription: Use when testing.\n---\nKeep me.\n",
    "sessions/20261001_000000_abcdef.json": json.dumps({"id": "20261001_000000_abcdef", "messages": [{"role": "user", "content": "hi"}]}),
    # An existing install already has API_SERVER_KEY (the official image generates one on first boot when missing).
    ".env": "SOME_OWNER_SETTING=keep\nAPI_SERVER_KEY=fixture-not-a-secret-0123456789abcdef\n",
}


def boot_hermes(image: str, data: Path, extra=()):
    name = f"{TAG}-boot-{secrets.token_hex(2)}"
    env = ["-e", "HERMES_UID=1000", "-e", "HERMES_GID=1000", "-e", "HERMES_DASHBOARD=1", "-e", "HERMES_DASHBOARD_HOST=0.0.0.0",
           "-e", "HERMES_DASHBOARD_PORT=9119", "-e", "HERMES_DASHBOARD_BASIC_AUTH_USERNAME=smoke",
           "-e", "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=" + secrets.token_urlsafe(24),
           "-e", "HERMES_DASHBOARD_BASIC_AUTH_SECRET=" + secrets.token_hex(32)]
    run("docker", "run", "-d", "--name", name, "-p", "127.0.0.1::9119", "-v", f"{data}:/opt/data", *extra, *env, image,
        "gateway", "run")
    try:
        port = run("docker", "port", name, "9119/tcp").rsplit(":", 1)[1]
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            try:
                status = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5))
                if status.get("auth_required") is True:
                    break
            except (OSError, ValueError):
                time.sleep(2)
        else:
            raise RuntimeError(f"{image} dashboard not ready")
        time.sleep(5)
    finally:
        run("docker", "stop", "-t", "30", name, check=False, timeout=90)
        run("docker", "rm", "-f", name, check=False)


def data_parity(tmp: Path):
    trees = {}
    for label, image in (("official", official_image()), ("wizard", HERMES)):
        data = tmp / label
        for rel, text in FIXTURE.items():
            (data / rel).parent.mkdir(parents=True, exist_ok=True)
            (data / rel).write_text(text)
        os.chmod(data, 0o777)
        vol = f"{TAG}-{label}-claude"
        boot_hermes(image, data, ["-v", f"{vol}:/claude"] if label == "wizard" else [])
        run("docker", "volume", "rm", "-f", vol, check=False)
        # Read through a container: files are now owned by the remapped uid.
        listing = run("docker", "run", "--rm", "-v", f"{data}:/d:ro", "--entrypoint", "sh", official_image(), "-c",
                      "cd /d && find . -type f ! -path './logs/*' -exec sha256sum {} +")
        # The official image's own migration backups carry a boot timestamp; compare them by name pattern.
        trees[label] = {re.sub(r"\.\d{8}-\d{6}$", ".<ts>", line.split("  ", 1)[1][2:]): line.split("  ", 1)[0]
                        for line in listing.splitlines()}
    # The official image may migrate files itself (it rewrites config.yaml). The Wizard build must leave
    # every owner file exactly as the official image does, and add or drop nothing.
    unchanged = []
    for rel, text in FIXTURE.items():
        assert trees["wizard"][rel] == trees["official"][rel], f"wizard build differs from official on {rel}"
        if trees["wizard"][rel] == hashlib.sha256(text.encode()).hexdigest():
            unchanged.append(rel)
    # Runtime state the gateway writes on its own schedule (SQLite DBs such as kanban.db appear a few seconds
    # into a boot, so whether a 5 s boot has them is a race), plus caches and heartbeats (the cron
    # ticker writes its heartbeat on its own schedule, so a boot may or may not have it).
    volatile = (".db", ".db-wal", ".db-shm", ".lock", ".pid", "gateway_state", "auth.json", ".tmp", "logs/", "cache/",
                ".pyc", "spawn-ledger.json", "state/gateway.", "cron/ticker_")
    only = {k: sorted(p for p in set(trees[k]) - set(trees[o]) if not any(v in p for v in volatile))
            for k, o in (("official", "wizard"), ("wizard", "official"))}
    assert only == {"official": [], "wizard": []}, only
    differ = sorted(p for p in set(trees["wizard"]) & set(trees["official"])
                    if trees["wizard"][p] != trees["official"][p] and not any(v in p for v in volatile))
    report["opt_data"] = {"owner_files_same_as_official_boot": sorted(FIXTURE), "byte_identical_to_fixture": unchanged,
                          "file_set_equal_to_official": True, "other_differing_files": differ,
                          "files_after_boot": len(trees["wizard"])}


def hermes_provider(vol: str):
    script = f"""
set -e
mkdir -p /tmp/h && cd /tmp
claude --version
/opt/hermes/.venv/bin/python - <<'EOF'
import providers, json
from hermes_cli.models import list_available_providers
p = providers.get_provider_profile("{PROVIDER}")
rows = [r for r in list_available_providers() if r["id"] == "{PROVIDER}"]
print(json.dumps({{"profile": type(p).__name__, "source": providers._SOURCES.get("{PROVIDER}"), "listed": rows}}))
EOF
printf 'model:\\n  provider: {PROVIDER}\\n  default: opus\\n' > /tmp/h/config.yaml
timeout 150 hermes chat -q "Reply OK" --oneshot > /tmp/out.txt 2>&1 || true
grep -c "has no usable login" /tmp/out.txt || true
grep -c "Traceback" /tmp/out.txt || true
"""
    out = run("docker", "run", "--rm", "--user", "1000:1000", "-e", "HOME=/tmp", "-e", "HERMES_HOME=/tmp/h",
              "-v", f"{vol}:/claude", "--entrypoint", "sh", HERMES, "-c", script, timeout=300).splitlines()
    info = json.loads(out[1])
    assert out[0].startswith("2.1.296 "), out[0]
    assert info["profile"] == "ClaudeOAuthDirectSDKProfile" and info["source"] == "bundled", info
    assert info["listed"] and info["listed"][0]["label"] == "Claude Subscription DirectSDK (Experimental)", info
    assert int(out[2]) > 0, "plugin's logged-out message missing"
    assert int(out[3]) == 0, "traceback in logged-out request"
    report["hermes_provider"] = {"claude": out[0], **info, "logged_out_request": "plugin 'no usable login' message, no traceback"}


# The plugin's tests bring their own fake Claude Code and login folders, so the image's pointers at the real
# ones are unset for them. `docker run --user 1000:1000` skips the entrypoint's uid remap, so uid 1000 has no
# passwd name there (on a box the gateway runs as the named hermes user): give the tests that name.
TEST_ENV = ("env -u CLAUDE_SUBSCRIPTION_DIRECTSDK_CONFIG_DIR -u CLAUDE_SUBSCRIPTION_DIRECTSDK_COMMAND "
            "USER=hermes LOGNAME=hermes HERMES_HOME=/tmp/hh ")
# ef73726 uses a private Hermes helper to generate an edited history. Hermes 0.23
# no longer truncates arguments. Generate the edit with the real locked engine and
# replay it only in that test on newer engines, without changing upstream assertions.
def replay_fixture(tmp: Path):
    if ":v2026.9.24@" in official_image():
        return ""
    workflow = (ROOT / ".github/workflows/ai-accounts.yml").read_text()
    match = re.search(r"^  BOX_HERMES_BASE: (\S+)", workflow, re.M)
    assert match, "Missing locked Hermes base"
    locked = match[1]
    script = """
import json
from agent.context_compressor import ContextCompressor
args = json.dumps({'path': 'x', 'content': 'a' * 3000})
history = [{'role': 'assistant', 'tool_calls': [{'function': {'arguments': args}}]}]
assert ContextCompressor._truncate_tool_call_args_at(history, 0)
result = history[0]['tool_calls'][0]['function']['arguments']
assert len(result) < len(args) and json.loads(result)['path'] == 'x'
print(json.dumps([args, result]))
"""
    data = run("docker", "run", "--rm", "--network=none", "-w", "/opt/hermes", "-e", "HOME=/tmp",
               "--entrypoint", "/opt/hermes/.venv/bin/python", locked, "-c", script, timeout=600)
    before, after = json.loads(data.splitlines()[-1])
    (tmp / "replay_fixture.py").write_text(f"""import pytest

@pytest.fixture(autouse=True)
def replay_edit(request, monkeypatch):
    if request.node.nodeid != 'tests/test_directsdk_replay.py::test_host_history_edits_replay_canonical_visible_blocks':
        return
    from agent.context_compressor import ContextCompressor
    if hasattr(ContextCompressor, '_truncate_tool_call_args_at'):
        return

    def edit(history, index):
        call = history[index]['tool_calls'][0]
        assert call['function']['arguments'] == {before!r}
        fn = dict(call['function'], arguments={after!r})
        history[index] = dict(history[index], tool_calls=[dict(call, function=fn)])
        return fn['arguments'] != call['function']['arguments']

    monkeypatch.setattr(ContextCompressor, '_truncate_tool_call_args_at', staticmethod(edit), raising=False)
""")
    return "-p replay_fixture "


def plugin_tests(tmp: Path):
    text = (ROOT / "images/hermes-agent/fetch-directsdk-plugin.py").read_text()
    pin = {k: text.split(f'{k} = "', 1)[1].split('"', 1)[0] for k in ("REPO", "COMMIT")}
    commit = pin["COMMIT"]
    tgz = tmp / "plugin.tgz"
    url = f"https://codeload.github.com/{pin['REPO']}/tar.gz/{commit}"
    tgz.write_bytes(urllib.request.urlopen(url, timeout=120).read())
    if ":v2026.9.24@" not in official_image():
        # 0.23 imports user providers from a per-home, fingerprinted snapshot rather
        # than in place. Require that exact path AND byte parity with the installation.
        import tarfile
        with tarfile.open(tgz) as archive:
            discovery = archive.extractfile(f"{pin['REPO'].split('/')[-1]}-{commit}/tests/test_directsdk_discovery.py")
            assert discovery
            source = discovery.read().decode()
        expected = '(Path(os.environ["HERMES_HOME"]) / "plugins" / PLUGIN_NAME).resolve()'
        assert source.count(expected) == 1
        source = source.replace(expected, "installed_snapshot()") + """

def installed_snapshot():
    import providers
    from providers import plugin_reload
    home = Path(os.environ["HERMES_HOME"])
    installed = home / 'plugins' / PLUGIN_NAME
    base = providers._user_module_name(installed, providers._bound_home_layer()[2])
    name = base + '_' + plugin_reload.tree_fingerprint(installed)
    snapshot = plugin_reload._snapshot_root / name / PLUGIN_NAME
    for file in installed.glob('*.py'):
        assert (snapshot / file.name).read_bytes() == file.read_bytes()
    assert (snapshot / 'plugin.yaml').read_bytes() == (installed / 'plugin.yaml').read_bytes()
    return snapshot.resolve()
"""
        (tmp / "test_directsdk_discovery.py").write_text(source)
    os.chmod(tmp, 0o755)
    # Hermes v0.23+ ships no uv or pip to the runtime user (its venv is sealed): put pytest in a throwaway
    # folder with a scratch venv of the image's own Python, then run the tests on the sealed Hermes venv.
    script = ("set -e; mkdir -p /tmp/p /tmp/home /tmp/hh && tar xzf /w/plugin.tgz -C /tmp/p --strip-components=1 && cd /tmp/p && "
              "if [ -f /w/test_directsdk_discovery.py ]; then cp /w/test_directsdk_discovery.py tests/; fi && "
              "export HOME=/tmp/home && if [ -x /usr/local/bin/python3 ]; then /usr/local/bin/python3 -m venv /tmp/pipvenv && "
              "/tmp/pipvenv/bin/python -m pip install -q --disable-pip-version-check --target /tmp/pt pytest==8.4.2; "
              # Hermes v2026.9.24 (the boxes' locked engine) has no /usr/local Python but ships uv.
              "else UV_CACHE_DIR=/tmp/uv uv pip install -q --python /opt/hermes/.venv/bin/python --target /tmp/pt pytest==8.4.2; fi && "
              + TEST_ENV + "PYTHONPATH=/tmp/pt:/w HERMES_AGENT_REPO=/opt/hermes "
              "/opt/hermes/.venv/bin/python -m pytest -q -p no:cacheprovider "
              + replay_fixture(tmp) + "--tb=short 2>&1")
    # Upstream installs a user plugin. Isolate it from the bundled provider,
    # which hermes_provider tests separately on the unmodified image.
    out = run("docker", "run", "--rm", "--user", "1000:1000", "-v", f"{tmp}:/w:ro",
              "--tmpfs", f"/opt/hermes/plugins/model-providers/{PROVIDER}:ro",
              "--entrypoint", "sh", HERMES, "-c", script, timeout=600)
    out = out.splitlines()[-1]
    assert out.startswith("41 passed in "), out
    report["plugin_unit_tests"] = {"commit": commit, "result": out}


def translated(app: str) -> dict:
    compose = json.loads(run("node", "scripts/translate-video-recipe.mjs", app, cwd=ROOT))["compose"]
    return compose


def two_apps(tmp: Path):
    net, vol = f"{TAG}-net", f"{TAG}-claude"
    run("docker", "network", "create", net)
    projects = []
    try:
        for app, image in (("wizard-ai-accounts", AIA), ("hermes-agent", HERMES)):
            c = translated(app)
            s = c["services"][app]
            if app == "hermes-agent":
                # Hermes no longer declares the login; App Manager adds /claude only after the owner grants
                # the claude-login share. Simulate that grant with the same test volume.
                assert "claude-login" not in (c.get("volumes") or {}), c.get("volumes")
                assert not any(str(v).split(":")[1:2] == ["/claude"] for v in s.get("volumes", [])), s.get("volumes")
                c.setdefault("volumes", {})["claude-login"] = {"name": vol}
                s.setdefault("volumes", []).append("claude-login:/claude")
            else:
                assert c["volumes"] == {"claude-login": {"name": "wizard-ai-accounts-claude"}}, c["volumes"]
                c["volumes"]["claude-login"]["name"] = vol  # test-only name, never the real one
            c["networks"]["tipi_main_network"] = {"name": net, "external": True}
            s["image"] = image
            s["ports"] = ["127.0.0.1::" + s["ports"][0].split(":")[-1]]
            s.pop("labels", None)
            env = {**os.environ, "APP_DATA_DIR": str(tmp / app), "AI_ACCOUNTS_PASSWORD": "",
                   "HERMES_DASHBOARD_BASIC_AUTH_USERNAME": "smoke",
                   "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD": secrets.token_urlsafe(24),
                   "HERMES_DASHBOARD_BASIC_AUTH_SECRET": secrets.token_hex(32)}
            (tmp / app / "data").mkdir(parents=True)
            os.chmod(tmp / app / "data", 0o777)
            f = tmp / f"{app}.json"
            f.write_text(json.dumps(c))
            cmd = ["docker", "compose", "-p", f"{TAG}-{app}", "-f", str(f)]
            projects.append((cmd, env))
            run(*cmd, "up", "-d", env=env, timeout=300)
        aia_cmd, aia_env = projects[0]
        h_cmd, h_env = projects[1]
        aia = run(*aia_cmd, "ps", "-q", env=aia_env)
        hermes = run(*h_cmd, "ps", "-q", env=h_env)
        deadline = time.monotonic() + 240
        while True:  # Hermes finishes its uid remap, then the gateway runs as uid 1000
            ps = run("docker", "exec", hermes, "sh", "-c", "ps -o user=,args= -u 1000 | grep -c 'gateway run' || true", check=False)
            if ps.strip() not in ("", "0") or time.monotonic() > deadline:
                break
            time.sleep(3)
        mode = run("docker", "exec", aia, "stat", "-c", "%u:%g %a", "/claude")
        assert mode == "1000:1000 700", mode
        hid = run("docker", "exec", hermes, "id", "-u", "hermes")
        assert hid == "1000", hid
        run("docker", "exec", "-u", "1000:1000", aia, "sh", "-c", "printf from-accounts > /claude/zz-a")
        run("docker", "exec", "-u", "hermes", hermes, "sh", "-c",
            "cat /claude/zz-a && printf ' +hermes' >> /claude/zz-a && printf from-hermes > /claude/zz-h")
        both = run("docker", "exec", "-u", "1000:1000", aia, "sh", "-c",
                   "printf ' +accounts' >> /claude/zz-h && cat /claude/zz-a && echo && cat /claude/zz-h")
        assert both.splitlines() == ["from-accounts +hermes", "from-hermes +accounts"], both
        run("docker", "exec", "-u", "1000:1000", aia, "rm", "/claude/zz-a", "/claude/zz-h")
        # Hermes reaches AI Accounts by service name; the plugin and AI Accounts see the same login state.
        health = run("docker", "exec", hermes, "curl", "-sf", "http://wizard-ai-accounts:8795/health")
        accounts = json.loads(run("docker", "exec", hermes, "curl", "-sf", "http://wizard-ai-accounts:8795/api/accounts"))
        assert accounts["accounts"][0]["status"] == "not_connected"
        status = run("docker", "exec", "-u", "hermes", "-e", "HOME=/tmp", hermes, "/opt/hermes/.venv/bin/python", "-c",
                     "import sys, json; sys.path.insert(0, '/opt/hermes/plugins/model-providers/claude-subscription-directsdk-experimental');"
                     "from directsdk_setup import setup_status; s = setup_status();"
                     "print(json.dumps({k: s[k] for k in ('available', 'logged_in')}))")
        assert json.loads(status) == {"available": True, "logged_in": False}, status
        # Runtipi uninstall of AI Accounts runs `down --remove-orphans -v --rmi all`: the shared volume survives.
        run(*aia_cmd, "down", "--remove-orphans", "-v", env=aia_env, timeout=120)
        assert vol in run("docker", "volume", "ls", "-q"), "shared volume removed while Hermes still uses it"
        report["two_apps"] = {"volume_mode": mode, "hermes_uid": hid, "cross_uid_read_write": True,
                              "service_name_health": json.loads(health)["status"], "plugin_setup_status": json.loads(status),
                              "volume_survives_other_app_uninstall": True}
    finally:
        for cmd, env in reversed(projects):
            run(*cmd, "down", "--remove-orphans", "-v", env=env, check=False, timeout=120)
        run("docker", "volume", "rm", "-f", vol, check=False)
        run("docker", "network", "rm", net, check=False)


def main():
    with tempfile.TemporaryDirectory(prefix=TAG + "-", dir=os.environ.get("TMPDIR"), ignore_cleanup_errors=True) as t:
        tmp = Path(t)
        vol = f"{TAG}-provider"
        try:
            hermes_provider(vol)
            (tmp / "plugin").mkdir()
            plugin_tests(tmp / "plugin")
            two_apps(tmp / "apps")
            data_parity(tmp / "data")
        finally:
            run("docker", "volume", "rm", "-f", vol, check=False)
            # Bind dirs were written by the containers' uids: clean them through a container.
            run("docker", "run", "--rm", "-v", f"{tmp}:/t", "--entrypoint", "sh", official_image(), "-c",
                "rm -rf /t/data /t/apps", check=False)
    print(json.dumps(report, indent=1))
    print("PASS: AI Accounts + Hermes Agent Wizard build (logged-out paths; no login, no model call).")


if __name__ == "__main__":
    sys.exit(main())
