import { expect, test } from "bun:test";
import { readFileSync, readdirSync } from "node:fs";
import { parse } from "yaml";

const id = "wizard-ai-accounts";
const config = JSON.parse(readFileSync(`apps/${id}/config.json`, "utf8"));
const compose = parse(readFileSync(`apps/${id}/docker-compose.yml`, "utf8"));
const service = compose.services[id];
const hermes = parse(readFileSync("apps/hermes-agent/docker-compose.yml", "utf8"));
const workflow = parse(readFileSync(".github/workflows/ai-accounts.yml", "utf8"));

test("private, versioned, own port, optional page password", () => {
  expect(config.available).toBe(false);
  expect(config.description).toContain("Deprecated");
  expect(config.exposable).toBe(false);
  expect(config.port).toBe(8795);
  for (const other of readdirSync("apps").filter((d) => d !== id)) {
    expect(JSON.parse(readFileSync(`apps/${other}/config.json`, "utf8")).port).not.toBe(8795);
  }
  expect(service.image).toBe(`ghcr.io/humanitylabs-org/wizard-ai-accounts:${config.version}`);
  expect(service["x-runtipi"]).toEqual({ is_main: true, internal_port: 8795 });
  expect(config.form_fields).toHaveLength(3);
  expect(config.form_fields[0]).toMatchObject({ type: "password", env_variable: "AI_ACCOUNTS_PASSWORD", required: false });
  expect(service.environment.AI_ACCOUNTS_PASSWORD).toBe("${AI_ACCOUNTS_PASSWORD:-}");
  // ChatGPT: Hermes Agent's own dashboard login, same variable names so the App Manager fills them from that app.
  const hermesFields = JSON.parse(readFileSync("apps/hermes-agent/config.json", "utf8")).form_fields.map((f: { env_variable: string }) => f.env_variable);
  for (const v of ["HERMES_DASHBOARD_BASIC_AUTH_USERNAME", "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD"]) {
    expect(hermesFields).toContain(v);
    expect(config.form_fields.find((f: { env_variable: string }) => f.env_variable === v)).toMatchObject({ required: true });
  }
  expect(service.environment.AI_ACCOUNTS_HERMES_URL).toBe("http://hermes-agent:9119");
});

test("bounded, unprivileged, read-only; only the shared login volume", () => {
  expect(Object.keys(compose.services)).toEqual([id]);
  expect(service.user).toBe("1000:1000");
  expect(service.read_only).toBe(true);
  expect(service.cap_drop).toEqual(["ALL"]);
  expect(service.security_opt).toEqual(["no-new-privileges:true"]);
  for (const key of ["privileged", "network_mode", "pid", "devices", "cap_add", "build", "ports"]) expect(service[key]).toBeUndefined();
  expect(service.volumes).toEqual(["claude-login:/claude"]);
  expect(JSON.stringify(compose)).not.toContain("/media");
});

test("legacy AI Accounts keeps its volume for migration; Hermes consumes only the Claude app share", () => {
  expect(compose.volumes).toEqual({ "claude-login": { name: "wizard-ai-accounts-claude" } });
  expect(hermes.volumes).toBeUndefined();
  expect(hermes.services["hermes-agent"].volumes).toEqual(["${APP_DATA_DIR}/data:/opt/data"]);
  const text = readFileSync("apps/hermes-agent/wizard.md", "utf8");
  const manifest = parse(text.split("---", 3)[1]!);
  expect(manifest.id).toBe("hermes-agent");
  expect(manifest.runtime).toEqual({ kind: "runtipi", config: "config.json", compose: "docker-compose.yml" });
  expect(manifest.mounts).toEqual([{ app: "wizard-claude", share: "claude-login", path: "/claude" }]);
  expect(JSON.stringify(hermes)).not.toContain("wizard-ai-accounts-claude");
  expect(JSON.stringify(hermes)).not.toContain("claude-login:/claude");
  // Official Claude Code processes use the same UID/GID and whole-directory refresh lock.
  expect(hermes.services["hermes-agent"].environment.HERMES_UID).toBe("1000");
  expect(hermes.services["hermes-agent"].environment.HERMES_GID).toBe("1000");
  expect(config.uid).toBe(1000);
  expect(config.gid).toBe(1000);
});

test("both images pin the same official Claude Code with the same integrity hashes", () => {
  const a = readFileSync(`images/${id}/fetch-claude-code.py`, "utf8");
  expect(readFileSync("images/hermes-agent/fetch-claude-code.py", "utf8")).toBe(a);
  expect(a).toMatch(/^VERSION = "\d+\.\d+\.\d+"$/m);
  const version = a.match(/^VERSION = "([^"]+)"$/m)![1];
  for (const dockerfile of [`images/${id}/Dockerfile`, "images/hermes-agent/Dockerfile"]) {
    const text = readFileSync(dockerfile, "utf8");
    expect(text).toContain(`CLAUDE_CODE_VERSION=${version}`);
    expect(text).toContain("DISABLE_AUTOUPDATER=1");
  }
  const plugin = readFileSync("images/hermes-agent/fetch-directsdk-plugin.py", "utf8");
  expect(plugin).toMatch(/^COMMIT = "[0-9a-f]{40}"$/m);
  expect(plugin).toContain('"LICENSE":');
});

test("DirectSDK is 0.3.3: refusals reach Hermes (#115), and not 0.3.4+, which bills as extra usage", () => {
  const plugin = readFileSync("images/hermes-agent/fetch-directsdk-plugin.py", "utf8");
  expect(plugin).toContain('REPO = "humanitylabs-org/hermes-official-plugins"');
  expect(plugin).toContain('COMMIT = "e8fd18256fba5f8337633e167da1f136d16d9b12"');
  expect(plugin).toContain('VERSION = "0.3.3"');
  for (const f of ["directsdk.py", "directsdk_setup.py", "model_catalog.py", "inert_mcp.py", "admission.py"]) expect(plugin).toContain(`"${f}":`);
  // 0.3.3 turns Claude Code's telemetry on by default; James chose it off.
  const image = readFileSync("images/hermes-agent/Dockerfile", "utf8");
  for (const off of ["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "DISABLE_TELEMETRY", "DISABLE_ERROR_REPORTING"]) expect(image).toContain(`${off}=1 `);
});

test("the boxes' engine (locked Hermes v2026.9.24) is rebuilt and published with the same plugin", () => {
  const text = readFileSync(".github/workflows/ai-accounts.yml", "utf8");
  expect(text).toContain("BOX_HERMES_BASE: nousresearch/hermes-agent:v2026.9.24@sha256:fca358f12efd65bfaaca05884166f15c0e2788375ca30d77061ac1ebc96452b7");
  expect(text).toMatch(/BOX_HERMES_TAG: v2026\.9\.24-wizard\d+/);
  expect(text).toContain("build-args: BASE_IMAGE=${{ env.BOX_HERMES_BASE }}");
});

test("the server never reads or serves credential files", () => {
  const server = readFileSync(`images/${id}/server.py`, "utf8");
  expect(server).not.toContain(".credentials.json");
  expect(server).not.toMatch(/accessToken|refreshToken|setup-token/);
  expect(server).not.toContain("send_file");
  // Static routes are an explicit allow-list.
  expect(server).toMatch(/STATIC = \{"\/": \("index.html"/);
});

test("workflow tests before it publishes both images", () => {
  const steps = workflow.jobs["ai-accounts"].steps.map((s: { name?: string; run?: string; uses?: string }) => s.name ?? s.run ?? s.uses);
  const publish = steps.findIndex((s: string) => s.startsWith("Publish"));
  expect(publish).toBeGreaterThan(steps.findIndex((s: string) => s.includes("test-container.sh") || s.startsWith("Build and test AI Accounts")));
  const text = readFileSync(".github/workflows/ai-accounts.yml", "utf8");
  expect(text).toContain(`ghcr.io/humanitylabs-org/wizard-ai-accounts:${config.version}`);
  const hermesConfig = JSON.parse(readFileSync("apps/hermes-agent/config.json", "utf8"));
  expect(text).toContain(`ghcr.io/humanitylabs-org/hermes-agent:${hermesConfig.version}`);
});
