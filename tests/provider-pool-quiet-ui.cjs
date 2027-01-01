// The quiet accounts page (claude-connection#46, switch `quiet-accounts`) on the real pool_server.py of both images,
// with a stand-in agent dashboard. Loopback only, fake accounts, no provider access.
// Off (the default): the page and its answers are as before. On: each thing once, warnings and every action kept.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs'), http = require('node:http'), os = require('node:os'), path = require('node:path');
const {spawn} = require('node:child_process');

const hours = h => new Date(Date.now() + h * 36e5).toISOString();
const limit = (id, label, usedPercent, h) => ({id, label, usedPercent, remainingPercent: 100 - usedPercent, resetsAt: hours(h)});
const LIMITS = {
  claude: (session, week, model) => [limit('session:five_hour', 'Session', session, 2), limit('weekly_all:weekly', 'All models · weekly', week, 60), limit('weekly_scoped:fable', 'Fable · weekly', model, 60)],
  chatgpt: (session, week) => [limit('primary', '5 hour', session, 2), limit('secondary', 'Weekly', week, 60)],
};
const account = (n, email, limits, more = {}) => ({id: 'acct' + n, name: 'Subscription ' + n, email: email[0] + '***@e***', emailAddress: email, emailHash: 'hash' + n, plan: 'Plan ' + n,
  status: 'ready', usageStatus: limits ? 'ok' : 'unavailable', usage: {limits: limits || []}, priority: n, preferred: n === 0,
  credentials: [{id: 'cred' + n + 'xxxx', name: 'work sign-in', managed: true, priority: n}], actions: {reconnect: true, remove: true, prefer: true}, ...more});
let accounts = [], operations = [];
const dashboard = http.createServer(async (req, res) => {
  let raw = ''; for await (const c of req) raw += c;
  const send = (code, body) => { res.writeHead(code, {'Content-Type': 'application/json'}); res.end(JSON.stringify(body)); };
  if (req.url === '/auth/password-login') return send(200, {ok: true});
  const [, provider, rest] = req.url.match(/^\/api\/plugins\/wizard-os\/provider-accounts\/(claude|chatgpt)(\/operations)?/) || [];
  if (!provider) return send(404, {});
  if (!rest) return send(200, {owner: 'hermes', provider, name: provider === 'claude' ? 'Claude' : 'ChatGPT', accounts, actions: {add: true}, management: {contract: 'wizard.account-management/1', status: 'available'}});
  if (req.method === 'POST') operations.push(JSON.parse(raw));
  send(200, {id: 'operationabcdefghijklmnop', provider, action: operations.at(-1).action, status: 'succeeded', credentialIds: []});
});
const OWNER = {Host: 'box.example.ts.net', Origin: 'https://box.example.ts.net', 'Tailscale-User-Login': 'owner@example.com', 'X-Wizard-Switch': '1', 'Content-Type': 'application/json'};
// node:http, not fetch: fetch will not send the box's own Host name.
const call = (port, target, {method = 'GET', headers = {}, body} = {}) => new Promise((resolve, reject) => {
  const r = http.request({host: '127.0.0.1', port, path: target, method, headers}, res => { let raw = ''; res.on('data', c => { raw += c; }); res.on('end', () => resolve({status: res.statusCode, text: raw})); });
  r.on('error', reject); r.end(body);
});
const flip = (port, on) => call(port, '/api/switches', {method: 'POST', headers: OWNER, body: JSON.stringify({id: 'quiet-accounts', on})});
const freePort = () => new Promise(r => { const s = http.createServer().listen(0, '127.0.0.1', () => { const {port} = s.address(); s.close(() => r(port)); }); });

async function engine(provider) {
  const port = await freePort(), state = fs.mkdtempSync(path.join(os.tmpdir(), 'quiet-accounts-')), P = 'WIZARD_' + provider.toUpperCase();
  const child = spawn('python3', [path.join(__dirname, `../images/wizard-${provider}/pool_server.py`)], {stdio: ['ignore', 'ignore', 'inherit'], env: {
    PATH: process.env.PATH, HOME: state, PYTHONDONTWRITEBYTECODE: '1', WIZARD_POOL_PROVIDER: provider, WIZARD_POOL_BIND: '127.0.0.1', WIZARD_POOL_PORT: String(port),
    WIZARD_CLAUDE_CLAUDE_DIR: state, APP_DATA_DIR: state, [P + '_HERMES_URL']: `http://127.0.0.1:${dashboard.address().port}`, [P + '_HERMES_PASSWORD']: 'fixture'}});
  for (let i = 0; ; i++) {
    try { if ((await call(port, '/health')).status === 200) break; } catch (e) { if (i > 100) throw e; }
    await new Promise(r => setTimeout(r, 100));
  }
  return {port, state, stop: () => { child.kill('SIGKILL'); fs.rmSync(state, {recursive: true, force: true}); }};
}

(async () => {
  await new Promise(r => dashboard.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({headless: true, ...(process.env.BROWSER_EXECUTABLE ? {executablePath: process.env.BROWSER_EXECUTABLE} : {}), args: ['--no-sandbox']});
  const engines = [];
  try {
    for (const provider of ['claude', 'chatgpt']) {
      const limits = LIMITS[provider], app = await engine(provider); engines.push(app);
      const calm = [account(0, 'first.owner@example.com', limits(12, 41, 30)), account(1, 'second.owner@example.com', limits(0, 18, 9))];
      const row = (page, id) => page.locator(`[data-account-id="${id}"]`);
      const open = async width => {
        const page = await browser.newPage({viewport: {width, height: 900}}); page.errors = [];
        page.on('pageerror', e => page.errors.push(e.message));
        await page.goto(`http://127.0.0.1:${app.port}/`); await page.waitForSelector('[data-account-id="acct1"]');
        return page;
      };
      const close = async page => { assert.deepEqual(page.errors, []); assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, 'no sideways scroll'); await page.close(); };

      // Off by default: the page file and the accounts answer carry nothing new.
      accounts = calm;
      const index = fs.readFileSync(path.join(__dirname, `../images/wizard-${provider}/pool-static/index.html`), 'utf8');
      assert.equal((await call(app.port, '/')).text, index);
      assert.equal('quietAccounts' in JSON.parse((await call(app.port, '/api/accounts')).text), false);
      const off = await open(412);
      assert.equal(await off.locator('.wz-conn').isVisible(), true);
      assert.equal(await row(off, 'acct0').locator('.wz-tile').count(), 1);
      assert.equal(await row(off, 'acct0').locator('.wz-meter').count(), limits(1, 1, 1).length);
      const wordsOff = (await row(off, 'acct0').innerText()).split(/\s+/).length;
      await row(off, 'acct0').locator('.wz-row').click();
      assert.equal(await off.locator('#acct-limits').isVisible(), false);
      await off.keyboard.press('Escape');

      // Only the owner flips it; an open page follows without a reload.
      assert.equal((await call(app.port, '/api/switches', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Wizard-Switch': '1'}, body: '{"id":"quiet-accounts","on":true}'})).status, 403);
      assert.equal((await flip(app.port, true)).status, 200);
      await off.locator('#refresh').click(); await off.waitForSelector('html[data-quiet]');
      assert.equal(await off.locator('.wz-conn').isVisible(), false);
      await close(off);
      assert.match((await call(app.port, '/')).text, /<html data-quiet /);
      assert.equal('quietAccounts' in JSON.parse((await call(app.port, '/api/connection')).text), false, 'other readers see no change');

      for (const width of [412, 900, 1440]) {
        // Calm: full email, plan, one meter, one % and one reset; only the account in use is marked.
        accounts = calm;
        let page = await open(width);
        const first = row(page, 'acct0'), text = (await first.innerText()).replace(/\s+/g, ' ');
        assert.match(text, /^first\.owner@example\.com In use Plan 0 · 41% used · resets \w+ \d+ \w+, [\d:]+ [AP]M ›$/);
        assert.ok(text.split(' ').length <= wordsOff / 2, 'at most half the words');
        assert.equal(await first.locator('.wz-tile, .wz-pill').count(), 0);
        assert.equal(await first.locator('.wz-meter').count(), 1);
        assert.equal(await page.locator('.in-use').count(), 1);
        assert.doesNotMatch(await page.locator('.wz-app').innerText(), /Available|Connected|automatic/);
        for (const gone of ['.wz-conn', '#count', '#order-note']) assert.equal(await page.locator(gone).isVisible(), false, gone);
        // The sheet has every limit and the actions.
        await row(page, 'acct1').locator('.wz-row').click();
        assert.equal(await page.locator('#acct-limits .wz-meter').count(), limits(1, 1, 1).length);
        if (provider === 'claude') assert.match((await page.locator('#acct-limits').innerText()).replace(/\s/g, ' '), /Fable · weekly 9% used/);
        operations = [];
        await page.locator('#prefer').click(); await page.locator('#go').click();
        await page.locator('#close').waitFor({state: 'visible'});
        assert.deepEqual(operations.map(o => [o.action, o.target]), [['prefer', 'cred1xxxx']]);
        await page.locator('#close').click();
        assert.equal(await page.locator('#add').innerText(), 'Add account');
        await close(page);

        // Trouble: limits and an expired sign-in are said in words, with Reconnect on the row.
        accounts = [account(0, 'full.session@example.com', limits(100, 72, 20)), account(1, 'full.week@example.com', limits(3, 100, 100)), account(2, 'near.end@example.com', limits(3, 97, 95)),
          account(3, 'expired@example.com', null, {status: 'expired'}), account(4, 'no.reading@example.com', null),
          account(5, 'session.only@example.com', [limit('session:five_hour', 'Session', 100, 2)]), account(6, 'renewing@example.com', limits(1, 2, 3), {status: 'renewing'})];
        page = await open(width);
        const state = id => row(page, id).locator('.state').allInnerTexts();
        assert.match((await state('acct0'))[0], /^Session limit, back (today|tomorrow|in) /);
        assert.deepEqual(await state('acct1'), ['Weekly limit']);
        assert.deepEqual(await state('acct2'), ['Used up']);
        assert.deepEqual(await state('acct3'), ['Sign-in expired']);
        assert.deepEqual(await state('acct5'), ['Session limit'], 'its reset is already on the row');
        assert.match(await row(page, 'acct5').innerText(), /Session \(5 h\) 100% used · resets/);
        assert.deepEqual(await state('acct6'), [], 'renewing needs nobody');
        assert.match(await row(page, 'acct4').innerText(), /usage unavailable/);
        assert.equal(await row(page, 'acct1').locator('.wz-meter').count(), 1, 'a full week is shown once');
        assert.equal(await row(page, 'acct2').locator('.in-use').count(), 1);
        if (provider === 'claude') assert.match((await row(page, 'acct2').locator('.use').innerText()).replace(/\s/g, ' '), /^Fable · weekly 95% used$/);
        await page.locator('[data-reconnect="acct3"]').click();
        assert.equal(await page.locator('#manage').evaluate(d => d.open), true);
        await close(page);
      }
      if (provider === 'claude') {
        // The original Claude Code sign-in: its end date is in the sheet until it is close, then a warning on the row
        // with Reconnect; the account that should lead offers its one sign-in.
        const original = days => ({id: 'legacy-claude-code', source: 'legacy-claude-code', name: 'original@example.com', email: 'original@example.com', plan: 'Max 20x', status: 'connected', priority: 1,
          signinExpiresAt: hours(24 * days + 1), usageStatus: 'ok', usage: {limits: limits(5, 50, 10)}, credentials: [{id: 'seeded', name: 'claude_code', managed: false}], actions: {reconnect: false, remove: false, prefer: false}});
        for (const days of [20, 3]) {
          const page = await browser.newPage({viewport: {width: 412, height: 900}}); page.errors = []; page.on('pageerror', e => page.errors.push(e.message));
          await page.route('**/api/accounts', route => route.fulfill({json: {provider, name: 'Claude', quietAccounts: true, accounts: [{...calm[0], email: calm[0].emailAddress}, original(days)], actions: {add: true},
            management: {contract: 'wizard.account-management/1', status: 'available'}, autoOrder: {enabled: true, needsSignIn: true, wanted: 'legacy-claude-code'}}}));
          await page.goto(`http://127.0.0.1:${app.port}/`);
          const li = row(page, 'legacy-claude-code'); await li.waitFor();
          assert.equal(await li.locator('[data-lead]').innerText(), 'Sign in to use it first');
          assert.deepEqual(await li.locator('.signin').allInnerTexts(), days === 3 ? ['Sign-in ends in 3 days'] : []);
          assert.equal(await li.locator('[data-legacy-signin="renew"]').count(), days === 3 ? 1 : 0);
          assert.equal(await li.locator('[data-legacy-signin="year"]').count(), 0);
          await li.locator('.wz-row').click();
          assert.match(await page.locator('#acct-plan').innerText(), new RegExp(`^Sign-in ends in ${days} days\\. It resets soonest`));
          assert.equal(await page.locator('#acct-year').isVisible(), days === 20);
          assert.equal(await page.locator('#acct-year').getAttribute('href'), 'claude-code/?connect=1&year=1');
          await close(page);
        }
      }
      // Off again: back to the page as it was.
      accounts = calm; await flip(app.port, false);
      assert.equal((await call(app.port, '/')).text, index);
    }
    console.log('PASS quiet accounts page: Claude + ChatGPT engines, 412/900/1440 px: off is unchanged, on says each thing once, warnings, Reconnect, Use first and the sheet keep working');
  } finally { engines.forEach(e => e.stop()); await browser.close(); dashboard.close(); }
})().catch(e => { console.error(e); process.exit(1); });
