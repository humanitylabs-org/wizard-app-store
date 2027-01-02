// Generated stock-Runtipi store (humanitylabs-org/wizard-os#822): compile steps and the generator, offline.
import { describe, expect, test } from "bun:test";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { parse } from "yaml";
import {
  addStopInit, allowedPublisher, chatsModule, composeRisks, forkOnlyNeeds, imageTag, loopbackMainPort, mountAppGrants, packageImages, rewriteVolumes, stockConfig,
} from "../scripts/stock-store/compile.mjs";
import { applyRelease, args, buildApp, generate as generateJs, latestRelease, pickApps, pinImages, releaseImage, unlistedApps } from "../scripts/stock-store/generate.mjs";
import { dockerPublisher } from "../scripts/stock-store/images.mjs";

const generate: (o: Record<string, unknown>) => Promise<any> = generateJs as never;

const C1 = "1".repeat(40);
const C2 = "2".repeat(40);
const HERMES = "e".repeat(40);
const tmp = () => mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), "stock-store-test-"));

function fixtureRepo(dir: string, id: string, extra: { pkg?: string; compose?: string; type?: string } = {}) {
  mkdirSync(path.join(dir, "runtipi", "metadata"), { recursive: true });
  writeFileSync(
    path.join(dir, "wizard.md"),
    `---\nid: ${id}\nname: ${id} app\ntype: ${extra.type ?? "service"}\nsummary: Does ${id} things\ncategory: app\n` +
      `runtime:\n  config: runtipi/config.json\n  compose: runtipi/docker-compose.yml\n${extra.pkg ? `  package: ${extra.pkg}\n` : ""}---\n# ${id}\n\nBody.\n`,
  );
  writeFileSync(
    path.join(dir, "runtipi", "config.json"),
    JSON.stringify({
      $schema: "../../schema/app-info.json", name: `${id} app`, id, available: true, short_desc: "", author: "humanitylabs-org", port: 8899,
      categories: ["utilities"], description: "x", tipi_version: 3, version: "1.0.0", source: "https://github.com/humanitylabs-org/x",
      exposable: true, dynamic_config: true, no_gui: true, form_fields: [], supported_architectures: ["amd64", "arm64"], created_at: 1, updated_at: 2,
    }),
  );
  writeFileSync(
    path.join(dir, "runtipi", "docker-compose.yml"),
    extra.compose ??
      `services:\n  ${id}:\n    image: ghcr.io/humanitylabs-org/${id}:1.0.0\n    command: [python3, -m, server]\n    volumes:\n      - data:/data\n` +
        `    x-runtipi:\n      is_main: true\n      internal_port: 8000\nvolumes:\n  data: {}\nx-runtipi:\n  schema_version: 2\n  overrides: []\n`,
  );
  writeFileSync(path.join(dir, "runtipi", "metadata", "logo.jpg"), Buffer.from("ffd8ffe0", "hex"));
}

describe("compile steps (same as the fork does at install/start)", () => {
  test("named volumes become folders in the app's data dir", () => {
    const out = rewriteVolumes({ services: { a: { volumes: ["data:/data", { type: "volume", source: "cache", target: "/c" }, "./x:/x"] } }, volumes: { data: {}, cache: null } }, "a");
    expect(out.services.a.volumes).toEqual(["${APP_DATA_DIR}/volumes/data:/data", { type: "bind", source: "${APP_DATA_DIR}/volumes/cache", target: "/c" }, "./x:/x"]);
    expect(out.volumes).toBeUndefined();
    expect(() => rewriteVolumes({ services: {}, volumes: { v: { external: true } } }, "a")).toThrow("Nonportable");
    expect(() => rewriteVolumes({ services: {}, volumes: { v: { name: "someone-else" } } }, "a")).toThrow("Fixed volume name");
    // A pre-rule-15 app keeps its own fixed-name volume (wam#289).
    expect(rewriteVolumes({ services: {}, volumes: { v: { name: "wizard-a-config" } } }, "a").volumes).toEqual({ v: { name: "wizard-a-config" } });
  });
  test("a main port with a default is spelled the way Runtipi recognises it (no second public port)", () => {
    const out = loopbackMainPort({ services: { a: { ports: ["127.0.0.1:${APP_PORT:-9207}:9207"], "x-runtipi": { is_main: true, internal_port: 9207 } }, b: { ports: ["${X:-1}:2"] } } });
    expect(out.services.a.ports).toEqual(["127.0.0.1:${APP_PORT}:9207"]);
    expect(out.services.b.ports).toEqual(["${X:-1}:2"]);
  });
  test("every service gets the grants file read-only at /wizard and its requests folder (DECISIONS #76)", () => {
    const out = mountAppGrants({ services: { a: { volumes: ["${APP_DATA_DIR}/data:/data"], environment: { X: "1" } }, b: { environment: ["Y=2", "WIZARD_GRANTS_FILE=/x"] } } });
    expect(out.services.a.volumes).toEqual(["${APP_DATA_DIR}/data:/data", "${APP_DATA_DIR}/wizard:/wizard:ro", "${APP_DATA_DIR}/wizard-requests:/wizard-requests"]);
    expect(out.services.a.environment).toEqual({ X: "1", WIZARD_GRANTS_FILE: "/wizard/grants.json", WIZARD_CONNECTION_REQUESTS: "/wizard-requests/connections.json" });
    expect(out.services.b.environment).toEqual(["Y=2", "WIZARD_GRANTS_FILE=/wizard/grants.json", "WIZARD_CONNECTION_REQUESTS=/wizard-requests/connections.json"]);
    expect(() => mountAppGrants({ services: { a: { volumes: ["/etc:/wizard"] } } })).toThrow("Reserved grants mount");
    expect(() => mountAppGrants({ services: { a: { volumes: ["${APP_DATA_DIR}/x:/wizard-requests"] } } })).toThrow("Reserved connection requests");
  });
  test("Python as PID 1 gets Docker's init; an image's own init is left alone", () => {
    const out = addStopInit({ services: { p: { command: ["python3", "-c", "x"] }, q: { command: "python -m x", init: false }, r: { entrypoint: ["tini"], command: ["python"] }, s: { command: ["node"] } } });
    expect(out.services.p.init).toBe(true);
    expect(out.services.q.init).toBe(false);
    expect(out.services.r.init).toBeUndefined();
    expect(out.services.s.init).toBeUndefined();
  });
  test("main port on loopback only", () => {
    const out = loopbackMainPort({ services: { a: { "x-runtipi": { is_main: true, internal_port: 80 } }, b: { "x-runtipi": { is_main: true, internal_port: 80 }, ports: ["1:1"] } } });
    expect(out.services.a.ports).toEqual(["127.0.0.1:${APP_PORT}:80"]);
    expect(out.services.b.ports).toEqual(["1:1"]);
  });
  test("host-level access is refused", () => {
    expect(composeRisks({ services: { a: { privileged: true, volumes: ["/var/run/docker.sock:/s"], network_mode: "host" } } })).toEqual([
      "a: privileged", "a: network_mode: host", "a: mounts the container runtime socket",
    ]);
    expect(composeRisks({ services: { a: { volumes: ["${APP_DATA_DIR}/data:/data"] } } })).toEqual([]);
  });
  test("source/build packaging is fork-only", () => {
    expect(forkOnlyNeeds({ runtime: { package: "source" } }, "image: x\n  - ${APP_SOURCE_DIR}:/app")).toHaveLength(2);
    expect(forkOnlyNeeds({ runtime: { package: "image" } }, "image: x")).toEqual([]);
  });
  test("first-party publishers only, unless WAM_PUBLISHERS says otherwise", () => {
    expect(allowedPublisher({ repo: "humanitylabs-org/x" })).toBe(true);
    expect(allowedPublisher({ repo: "stranger/x" })).toBe(false);
    expect(allowedPublisher({ repo: "stranger/x" }, "*")).toBe(true);
  });
  test("Wizard type maps to a native Runtipi category; tipi_version only rises", () => {
    const base = { tipi_version: 3, categories: ["x"] };
    expect(stockConfig(base, { id: "a", type: "agent" }, C1, null).categories).toEqual(["ai"]);
    expect(stockConfig(base, { id: "a", type: "external" }, C1, null).wizard_type).toBe("external");
    expect(stockConfig(base, { id: "a", type: "view" }, C1, { commit: C1, tipi_version: 7 }).tipi_version).toBe(7);
    expect(stockConfig(base, { id: "a", type: "view" }, C2, { commit: C1, tipi_version: 7 }).tipi_version).toBe(8);
    expect(stockConfig({ tipi_version: 12 }, { id: "a" }, C2, { commit: C1, tipi_version: 7 }).tipi_version).toBe(12);
  });
  test("Chats module admission matches the fork", () => {
    const m = { id: "a", provides: ["chats"], chats_view: { contract: "wizard.chats-view/1", module: "chats/view.js" } };
    expect(chatsModule(m, C1, () => Buffer.from("export default 1"))?.module).toBe("chats/view.js");
    expect(() => chatsModule(m, C1, () => Buffer.from("fetch('/x')"))).toThrow("banned");
    expect(chatsModule({ id: "a" }, C1, () => Buffer.alloc(0))).toBeNull();
  });
});

describe("generator", () => {
  test("one record per id, first-party, index order wins", () => {
    const r = (repo: string, id: string) => ({ repo, id, install: { git: `https://github.com/${repo}`, commit: C1 } });
    const { apps, dropped } = pickApps([r("oscarhenrycollins/files", "files"), r("humanitylabs-org/files", "files"), r("evil/x", "x"), { id: "BAD" }], "");
    expect(apps.map((a) => a.repo)).toEqual(["oscarhenrycollins/files"]);
    expect(dropped.map((d) => d.reason)).toEqual(["id already published by oscarhenrycollins/files", "publisher is not first-party (wizard-os#138)"]);
  });

  test("writes stock Runtipi folders, leaves fork-only apps out with a reason, pins Hermes to the lock", async () => {
    const root = tmp();
    const repos = path.join(root, "repos");
    for (const id of ["notes", "hermes-agent"]) fixtureRepo(path.join(repos, id), id, { type: id === "hermes-agent" ? "agent" : "service" });
    fixtureRepo(path.join(repos, "router"), "router", { pkg: "source", compose: "services:\n  router:\n    image: node:22\n    volumes:\n      - ${APP_SOURCE_DIR}:/app:ro\n" });
    fixtureRepo(path.join(repos, "root"), "root", { compose: "services:\n  root:\n    image: x\n    privileged: true\n" });
    const index: any[] = [
      { repo: "humanitylabs-org/notes", id: "notes", install: { git: "https://github.com/humanitylabs-org/notes", commit: C1 } },
      { repo: "humanitylabs-org/hermes-agent", id: "hermes-agent", install: { git: "https://github.com/humanitylabs-org/hermes-agent", commit: C2 } },
      { repo: "humanitylabs-org/router", id: "router", install: { git: "https://github.com/humanitylabs-org/router", commit: C1 } },
      { repo: "humanitylabs-org/root", id: "root", install: { git: "https://github.com/humanitylabs-org/root", commit: C1 } },
    ];
    const fetched: string[] = [];
    const out = path.join(root, "out");
    mkdirSync(path.join(out, "apps", "gone"), { recursive: true });
    const report = await generate({
      out,
      index: "https://index.test",
      get: async () => ({ apps: index, next_offset: null }),
      hermesLock: { agent_recipe: { repo: "oscarhenrycollins/hermes-agent", commit: HERMES } },
      release: null,
      fetch: (git: string, commit: string, dest: string) => {
        fetched.push(`${git}@${commit}`);
        cpSync(path.join(repos, git.split("/").pop()!), dest, { recursive: true });
      },
    });
    if (!report.included.length) console.log(report.left_out);
    expect(report.included.map((a: any) => a.id)).toEqual(["notes", "hermes-agent"]);
    expect(fetched).toContain(`https://github.com/oscarhenrycollins/hermes-agent@${HERMES}`);
    expect(report.hermes_pin.commit).toBe(HERMES);
    expect(readFileSync(path.join(out, "apps", "hermes-agent", ".wizard-commit"), "utf8").trim()).toBe(HERMES);
    expect(report.left_out.find((a: any) => a.id === "router")?.fork_only).toBe(true);
    expect(report.left_out.find((a: any) => a.id === "root")?.reason).toContain("host-level access");
    expect(existsSync(path.join(out, "apps", "gone"))).toBe(false);
    const compose = parse(readFileSync(path.join(out, "apps", "notes", "docker-compose.yml"), "utf8"));
    expect(compose.services.notes.volumes).toEqual(["${APP_DATA_DIR}/volumes/data:/data", "${APP_DATA_DIR}/wizard:/wizard:ro", "${APP_DATA_DIR}/wizard-requests:/wizard-requests"]);
    expect(compose.services.notes.init).toBe(true);
    expect(compose.services.notes.ports).toEqual(["127.0.0.1:${APP_PORT}:8000"]);
    const cfg = JSON.parse(readFileSync(path.join(out, "apps", "notes", "config.json"), "utf8"));
    expect(cfg.categories).toEqual(["utilities"]);
    expect(cfg.short_desc).toBe("Does notes things");
    expect(existsSync(path.join(out, "apps", "notes", "metadata", "logo.jpg"))).toBe(true);
    expect(readFileSync(path.join(out, "apps", "notes", "metadata", "description.md"), "utf8")).toStartWith("# notes");

    // A new commit for the same app raises tipi_version over the last generated store, so boxes see the update.
    const next = path.join(root, "out2");
    const rep2 = await generate({
      out: next, previous: out, index: "https://index.test",
      get: async () => ({ apps: [{ ...index[0], install: { ...index[0].install, commit: C2 } }], next_offset: null }),
      hermesLock: { agent_recipe: { repo: "oscarhenrycollins/hermes-agent", commit: HERMES } },
      release: null,
      fetch: (git: string, _c: string, dest: string) => cpSync(path.join(repos, git.split("/").pop()!), dest, { recursive: true }),
    });
    expect(rep2.included[0].tipi_version).toBe(4);

    // Same commit, same recipe: no update. Same commit, changed recipe (a new release image pin): an update.
    const gen = (o: string) => generate({
      out: path.join(root, o), previous: out, index: "https://index.test", only: "notes", release: null,
      get: async () => ({ apps: [index[0]], next_offset: null }),
      hermesLock: { agent_recipe: { repo: "oscarhenrycollins/hermes-agent", commit: HERMES } },
      fetch: (git: string, _c: string, dest: string) => cpSync(path.join(repos, git.split("/").pop()!), dest, { recursive: true }),
    });
    expect((await gen("same")).included[0].tipi_version).toBe(3);
    const f = path.join(repos, "notes", "runtipi", "docker-compose.yml");
    writeFileSync(f, readFileSync(f, "utf8").replace("ghcr.io/humanitylabs-org/notes:1.0.0", "ghcr.io/humanitylabs-org/notes:1.0.1"));
    expect((await gen("changed")).included[0].tipi_version).toBe(4);
  });

  // humanitylabs-org/wizard-app-store#118: Wisdom left the store when its new version's image wasn't public yet.
  test("an app whose new image is not public yet keeps its last published version", async () => {
    const root = tmp();
    const repos = path.join(root, "repos");
    const source = (id: string) => `services:\n  ${id}:\n    image: node:22\n    volumes:\n      - \${APP_SOURCE_DIR}:/app:ro\n`;
    for (const id of ["wisdom", "fresh", "hermes-agent"]) fixtureRepo(path.join(repos, id), id, { pkg: "source", compose: source(id), type: id === "hermes-agent" ? "agent" : "service" });
    const rec = (id: string, commit: string) => ({ repo: `humanitylabs-org/${id}`, id, install: { git: `https://github.com/humanitylabs-org/${id}`, commit } });
    const run = (o: string, apps: any[], publicImage: boolean, previous?: string, hermes = HERMES) => generate({
      out: path.join(root, o), previous: previous && path.join(root, previous), index: "https://index.test", release: null,
      get: async () => ({ apps, next_offset: null }),
      hermesLock: { agent_recipe: { repo: "humanitylabs-org/hermes-agent", commit: hermes } },
      fetch: (git: string, _c: string, dest: string) => cpSync(path.join(repos, git.split("/").pop()!), dest, { recursive: true }),
      publish: (i: any) => {
        if (!publicImage) throw new Error(`image x:${i.tag} is not public yet, so boxes could not pull it`);
        return `ghcr.io/humanitylabs-org/wizard-stock-apps:${i.tag}@sha256:${"b".repeat(64)}`;
      },
    });
    const first = await run("one", [rec("wisdom", C1), rec("hermes-agent", C1)], true);
    const files = ["config.json", "docker-compose.yml", ".wizard-commit", ".wizard-source", "wizard.md"];
    const read = (o: string) => files.map((f) => readFileSync(path.join(root, o, "apps", "wisdom", f), "utf8"));

    // The engine's pin moved meanwhile: the store never serves another Hermes than the lock's.
    const second = await run("two", [rec("wisdom", C2), rec("fresh", C1), rec("hermes-agent", C1)], false, "one", C2);
    expect(read("two")).toEqual(read("one"));
    expect(second.included).toEqual([{ ...first.included[0], kept: { instead_of: C2, reason: expect.stringContaining("not public yet") } }]);
    expect(second.left_out.map((a: any) => a.id)).toEqual(["fresh", "hermes-agent"]);

    // Still not public on the run after: still there. Once it is public, boxes get it as an update.
    expect((await run("three", [rec("wisdom", C2)], false, "two")).included[0]).toEqual(second.included[0]);
    const last = (await run("four", [rec("wisdom", C2)], true, "three")).included[0];
    expect(last).toMatchObject({ commit: C2, tipi_version: first.included[0].tipi_version + 1 });
    expect(last.kept).toBeUndefined();

    // Another repo taking over the id is not the same app.
    expect((await run("five", [{ ...rec("wisdom", C2), repo: "jdefleur/wisdom" }], false, "one")).included).toEqual([]);
  });

  test("apps the index doesn't list are named in the report", async () => {
    const root = tmp();
    const repos = path.join(root, "repos");
    for (const id of ["notes", "gone"]) fixtureRepo(path.join(repos, id), id);
    const rec = (id: string) => ({ repo: `humanitylabs-org/${id}`, id, install: { git: `https://github.com/humanitylabs-org/${id}`, commit: C1 } });
    const run = (o: string, ids: string[], previous?: string, findUnlisted?: any) => generate({
      out: path.join(root, o), previous: previous && path.join(root, previous), index: "https://index.test", release: null, findUnlisted,
      get: async () => ({ apps: ids.map(rec), next_offset: null }),
      hermesLock: { agent_recipe: { repo: "oscarhenrycollins/hermes-agent", commit: HERMES } },
      fetch: (git: string, _c: string, dest: string) => cpSync(path.join(repos, git.split("/").pop()!), dest, { recursive: true }),
    });
    await run("one", ["notes", "gone"]);
    const gone = { id: "gone", repo: "humanitylabs-org/gone", commit: C1, reason: "the Wizard App Index no longer lists it", was_published: true };
    expect((await run("two", ["notes"], "one")).left_out).toEqual([gone]);
    expect(existsSync(path.join(root, "two", "apps", "gone"))).toBe(false);
    // Named on every run until it is listed again, also when GitHub can't be asked.
    const third = await run("three", ["notes"], "two", async () => { throw new Error("GitHub -> 403"); });
    expect(third.left_out).toEqual([gone]);
    expect(third.unlisted_error).toBe("GitHub -> 403");
    expect((await run("four", ["notes", "gone"], "three")).left_out).toEqual([]);
    // An app that was never listed is named too, with what the scan found.
    const maps = { id: "maps", repo: "humanitylabs-org/wizard-maps", reason: "why" };
    const five = await run("five", ["notes", "gone"], undefined, async () => [maps]);
    expect(five.left_out).toEqual([{ ...maps, unlisted: true }]);
    // GitHub not answering keeps the last answer; a copy of a published app in another repo never takes its line.
    const copy = { id: "gone", repo: "oscarhenrycollins/gone", reason: "a copy" };
    expect((await run("six", ["notes"], "five", async () => { throw new Error("GitHub -> 502"); })).left_out).toEqual([gone, { ...maps, unlisted: true }]);
    expect((await run("seven", ["notes"], "five", async () => [copy])).left_out).toEqual([gone]);
    const same = { ...copy, repo: gone.repo, reason: "refused" };
    expect((await run("eight", ["notes"], "five", async () => [same])).left_out).toEqual([{ ...gone, reason: "refused", unlisted: true }]);
  });

  test("first-party app repos the index never read are found, with the reason", async () => {
    const missing = (u: string) => Object.assign(new Error(`${u} -> 404`), { status: 404 });
    const repo = (name: string, o = {}) => ({ full_name: `humanitylabs-org/${name}`, archived: false, private: false, topics: ["wizard-app"], ...o });
    const list = [repo("wizard-maps", { topics: [] }), repo("bad"), repo("waiting"), repo("notes"), repo("tool"), repo("old", { archived: true })];
    const manifests: Record<string, string> = { "wizard-maps": "maps", bad: "bad", waiting: "waiting", notes: "notes", old: "old" };
    const filler = Array.from({ length: 100 }, (_, i) => repo(`archived-${i}`, { archived: true }));
    const found = await unlistedApps({
      known: new Set(["notes"]), index: "https://index.test", publishers: ["humanitylabs-org", "oscarhenrycollins", "nobody"],
      get: async (u: string) => {
        if (u.includes("/users/oscarhenrycollins/")) return [{ ...repo("x"), full_name: "oscarhenrycollins/wizard-maps" }];
        if (u.includes("/users/humanitylabs-org/")) return u.endsWith("&page=1") ? filler : list;
        if (u === "https://index.test/v1/apps/humanitylabs-org/bad") return { last_check: { failures: ["rule 3: no skill"] } };
        throw missing(u);
      },
      text: async (u: string) => {
        const id = manifests[u.split("/")[4] ?? ""];
        if (!id) throw missing(u);
        return `---\nid: ${id}\n---\n`;
      },
    } as never);
    expect(found).toEqual([
      { id: "maps", repo: "humanitylabs-org/wizard-maps", reason: "the Wizard App Index does not list it: the repo lacks the GitHub topic wizard-app, by which the index finds apps" },
      { id: "bad", repo: "humanitylabs-org/bad", reason: "the Wizard App Index refuses it: rule 3: no skill" },
      { id: "waiting", repo: "humanitylabs-org/waiting", reason: "the Wizard App Index does not list it" },
    ]);
  });

  test("the release's default apps go in at the release's commits; Hermes stays on the lock", async () => {
    const apps: any[] = [
      { id: "wizard-ux", repo: "humanitylabs-org/wizard-ux", install: { git: "https://github.com/humanitylabs-org/wizard-ux", commit: C1 } },
      { id: "hermes-agent", repo: "oscarhenrycollins/hermes-agent", install: { git: "x", commit: HERMES } },
    ];
    const rel = { version: "0.3.437", default_apps: {
      shell: { app: "wizard-ux", repo: "humanitylabs-org/wizard-ux", commit: C2 },
      agent: { app: "hermes-agent", repo: "oscarhenrycollins/hermes-agent", commit: C2 },
      voice: { app: "wizard-voice-service", repo: "humanitylabs-org/wizard-voice-service", commit: C2 },
      "agent-history": null, old: { app: "x", index_version: "1" },
    } };
    const D = `sha256:${"d".repeat(64)}`;
    (rel as any).images = { "wizard-ux": { ref: "ghcr.io/humanitylabs-org/wizard-ux:sha-x", digest: D } };
    const pinned = applyRelease(apps, rel);
    expect(apps.find((a) => a.id === "wizard-ux").imagePins).toEqual({ WIZARD_UX_IMAGE: `ghcr.io/humanitylabs-org/wizard-ux@${D}` });
    const compose = pinImages({ services: { ux: { image: "${WIZARD_UX_IMAGE:-ghcr.io/humanitylabs-org/wizard-ux:old}" }, side: { image: "redis:7" } } },
      { WIZARD_UX_IMAGE: `ghcr.io/humanitylabs-org/wizard-ux@${D}` });
    expect(compose.services.ux.image).toBe(`ghcr.io/humanitylabs-org/wizard-ux@${D}`);
    expect(compose.services.side.image).toBe("redis:7");
    expect(releaseImage({ ref: "x", digest: "nope" })).toBeNull();
    expect(pinned.map((p: any) => p.id)).toEqual(["wizard-ux", "wizard-voice-service"]);
    expect(apps.find((a) => a.id === "wizard-ux").install.commit).toBe(C2);
    expect(apps.find((a) => a.id === "hermes-agent").install.commit).toBe(HERMES);
    expect(apps.find((a) => a.id === "wizard-voice-service").install.git).toBe("https://github.com/humanitylabs-org/wizard-voice-service");
    const asked: string[] = [];
    const got = await latestRelease(async (u: string) => { asked.push(u); return rel; }, async () => "0.3.437\n", "https://r.test");
    expect(got).toBe(rel);
    expect(asked).toEqual(["https://r.test/0.3.437.json"]);
    await expect(latestRelease(async () => rel, async () => "<html>", "https://r.test")).rejects.toThrow("not a version");
  });

  // 2 Jan 2027: the store trailed the cuts by hours, so every Mac disk built for a new cut read back as drift.
  test("a just announced cut wins over the cached latest pointer, only as a newer public x.y.z", async () => {
    const pick = async (cut: string | undefined, missing = "") => {
      const get = async (u: string) => { if (missing && u.includes(missing)) throw new Error("404"); return u; };
      return latestRelease(get, async () => "0.3.999\n", "https://r.test", cut);
    };
    expect(await pick("0.3.1062")).toBe("https://r.test/0.3.1062.json");
    for (const cut of [undefined, "", "0.3.998", "../0.3.1062", "0.3.1062;id"]) expect(await pick(cut)).toBe("https://r.test/0.3.999.json");
    expect(await pick("0.3.1062", "1062")).toBe("https://r.test/0.3.999.json");
    const wf = parse(readFileSync(path.join(import.meta.dir, "../.github/workflows/stock-store.yml"), "utf8"));
    expect(wf.on.repository_dispatch.types).toEqual(["wizardos-testers-cut"]);
    expect(JSON.stringify(wf.jobs.generate.steps)).toContain("github.event.client_payload.release");
  });

  test("an app whose wizard.md id differs from the index is left out", () => {
    const root = tmp();
    fixtureRepo(path.join(root, "src"), "other");
    expect(() => buildApp({ rec: { id: "notes", repo: "humanitylabs-org/notes", install: { git: "g", commit: C1 } }, src: path.join(root, "src"), dst: path.join(root, "dst"), previous: null })).toThrow("wizard.md id");
  });

  test("a source app ships as an image built from its approved commit, with no ${APP_SOURCE_DIR} left", () => {
    const root = tmp();
    const src = path.join(root, "src");
    fixtureRepo(src, "router", { pkg: "source", compose: "services:\n  router:\n    image: python:3.12-alpine@sha256:" + "a".repeat(64) + "\n    command: [python3, server.py]\n    working_dir: /app\n    volumes:\n      - ${APP_SOURCE_DIR}:/app:ro\n      - ${APP_DATA_DIR}/data:/data\n    x-runtipi:\n      is_main: true\n      internal_port: 8802\nx-runtipi:\n  schema_version: 2\n  overrides: []\n" });
    mkdirSync(path.join(src, ".git"));
    const calls: any[] = [];
    const publish = (o: any) => (calls.push(o), `ghcr.io/humanitylabs-org/wizard-stock-apps:${o.tag}@sha256:${"b".repeat(64)}`);
    const res = buildApp({ rec: { id: "router", repo: "humanitylabs-org/router", install: { git: "g", commit: C1 } }, src, dst: path.join(root, "dst"), previous: null, publish } as never) as any;
    expect(calls).toHaveLength(1);
    expect(calls[0].img.dockerfileText).toBe(`FROM python:3.12-alpine@sha256:${"a".repeat(64)}\nCOPY "." "/app"\nLABEL org.opencontainers.image.source="https://github.com/humanitylabs-org/wizard-app-store" org.opencontainers.image.revision="${C1}" org.opencontainers.image.title="router router"\n`);
    expect(calls[0].tag).toStartWith(`router-router-${C1.slice(0, 12)}-`);
    expect(existsSync(path.join(src, ".git"))).toBe(false);
    const text = readFileSync(path.join(root, "dst", "docker-compose.yml"), "utf8");
    expect(text).not.toContain("APP_SOURCE_DIR");
    const compose = parse(text);
    expect(compose.services.router.image).toBe(`ghcr.io/humanitylabs-org/wizard-stock-apps:${calls[0].tag}@sha256:${"b".repeat(64)}`);
    expect(compose.services.router.volumes).toEqual(["${APP_DATA_DIR}/data:/data", "${APP_DATA_DIR}/wizard:/wizard:ro", "${APP_DATA_DIR}/wizard-requests:/wizard-requests"]);
    expect(compose.services.router.init).toBe(true);
    expect(res.images).toEqual([{ service: "router", kind: "source", image: compose.services.router.image }]);
    // Without a publisher it stays fork-only, as before.
    expect(() => buildApp({ rec: { id: "router", repo: "humanitylabs-org/router", install: { git: "g", commit: C1 } }, src, dst: path.join(root, "dst2"), previous: null })).toThrow("needs the fork");
  });

  test("build apps build their own Dockerfile; odd recipes are refused", () => {
    const m = (pkg: string) => ({ runtime: { package: pkg } });
    const b = packageImages({ services: { f: { build: { context: ".", dockerfile: "Dockerfile" }, user: "0:0" } } }, m("build"), "files", C1);
    expect(b.images).toEqual([{ service: "f", kind: "build", context: "", dockerfile: "Dockerfile" }]);
    expect(b.compose.services.f.build).toBeUndefined();
    expect(packageImages({ services: { f: { build: "sub" } } }, m("build"), "files", C1).images[0]).toMatchObject({ context: "sub", dockerfile: "sub/Dockerfile" });
    expect(() => packageImages({ services: { f: { build: "../x" } } }, m("build"), "files", C1)).toThrow("inside the repo");
    expect(() => packageImages({ services: { f: { build: { context: ".", args: { A: "1" } } } } }, m("build"), "files", C1)).toThrow("not supported");
    expect(() => packageImages({ services: { f: { image: "x", volumes: ["${APP_SOURCE_DIR}:/app:rw"] } } }, m("source"), "a", C1)).toThrow("source mount");
    expect(() => packageImages({ services: { f: { image: "x", volumes: ["${APP_SOURCE_DIR}/../etc:/app"] } } }, m("source"), "a", C1)).toThrow("climbs out");
    expect(() => packageImages({ services: { f: { image: "x", environment: { S: "${APP_SOURCE_DIR}" } } } }, m("source"), "a", C1)).toThrow();
    const sub = packageImages({ services: { f: { image: "x", volumes: ["${APP_SOURCE_DIR}/web:/srv:ro"] } } }, m("source"), "a", C1);
    expect(sub.images[0].dockerfileText).toContain('COPY "web" "/srv"');
    expect(sub.compose.services.f.volumes).toBeUndefined();
    // An image app is untouched, and APP_SOURCE_DIR outside source packaging stays fork-only.
    expect(packageImages({ services: { f: { image: "x" } } }, m("image"), "a", C1).images).toEqual([]);
    expect(forkOnlyNeeds({ runtime: { package: "image" } }, "- ${APP_SOURCE_DIR}:/app", true)).toHaveLength(1);
    expect(forkOnlyNeeds({ runtime: { package: "source" } }, "- ${APP_SOURCE_DIR}:/app", true)).toEqual([]);
    // A changed recipe gets a new tag, the same one keeps its tag.
    const img = sub.images[0];
    expect(imageTag("a", img, C1)).toBe(imageTag("a", img, C1));
    expect(imageTag("a", img, C1)).not.toBe(imageTag("a", { ...img, dockerfileText: "FROM y\n" }, C1));
    expect(imageTag("a", img, C1, "FROM z")).not.toBe(imageTag("a", img, C1));
  });

  test("the publisher reuses an image already pushed and pins its digest", () => {
    const D = `sha256:${"c".repeat(64)}`;
    let priv = false;
    let flaky = 0;
    const ran: string[][] = [];
    const waits: number[] = [];
    const run = (_c: string, a: string[]) => {
      ran.push(a);
      if (a[1] === "imagetools") return JSON.stringify({ digest: D });
      if (_c === "curl") return a.includes("-I") ? (priv || flaky-- > 0 ? "401" : "200") : JSON.stringify({ token: "t" });
      return "";
    };
    const pub = dockerPublisher({ repo: "ghcr.io/humanitylabs-org/wizard-stock-apps", push: true, run, log: () => {}, wait: (ms: number) => void waits.push(ms) } as never);
    const ref = pub({ appId: "a", img: { service: "a", kind: "source", context: "", dockerfileText: "FROM x\n" }, tag: "a-a-111-x", src: tmp(), commit: C1 });
    expect(ref).toBe(`ghcr.io/humanitylabs-org/wizard-stock-apps:a-a-111-x@${D}`);
    expect(ran.some((a) => a[1] === "build")).toBe(false);
    expect(waits).toEqual([]);
    // One wrong answer right after the push is asked again.
    flaky = 1;
    expect(pub({ appId: "a", img: { service: "a", kind: "source", context: "", dockerfileText: "FROM x\n" }, tag: "a-a-111-x", src: tmp(), commit: C1 })).toBe(ref);
    expect(waits).toHaveLength(1);
    // A package boxes can't pull anonymously keeps the app out of the store.
    priv = true;
    expect(() => pub({ appId: "a", img: { service: "a", kind: "source", context: "", dockerfileText: "FROM x\n" }, tag: "a-a-111-x", src: tmp(), commit: C1 })).toThrow("not public");
    expect(waits).toHaveLength(3);
    expect(() => dockerPublisher({ repo: "bad repo" })).toThrow();
  });

  test("a trailing flag on the command line is a flag", () => {
    expect(args(["--out", "o", "--images", "r", "--push"])).toEqual({ out: "o", images: "r", push: true });
  });
});
