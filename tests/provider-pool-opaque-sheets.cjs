/* James, 28 Oct 2026: a floating panel that carries text is never see-through, in any skin, hosted in Wizard
 * (transparent canvas) or opened on its own. wizard-app-store#101: the ChatGPT and Claude pool sheets were.
 * Proof (modelled on wizard-messenger tests/opaque_overlays_browser.cjs): open each real sheet of the real
 * pool-static page, paint loud text behind it, and require the panel's interior pixels to be identical with
 * the loud text shown and hidden. The sticky close button is checked the same way over the sheet's own loud
 * content scrolled under it.
 * "hosted" is what the shell's app client hands the page: the Appearance tokens set inline on <html> plus
 * data-wz-hosted, with a transparent canvas and no --wz-panel (wizard-ux core/appearance-host.js).
 * Env: PLAYWRIGHT_MODULE, optional BROWSER_EXECUTABLE. Fake inventories only. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const HOSTED = {
  nebula: {dark: true, tokens: {canvas: 'transparent', base: '#05030c', chrome: 'rgba(12,8,26,.82)', overlay: 'rgba(28,19,58,.72)',
    surface: 'color-mix(in srgb, #f3efff 6%, transparent)', 'surface-raised': 'color-mix(in srgb, #f3efff 10%, transparent)',
    text: '#f3efff', 'text-secondary': '#b9b0d8', 'text-muted': '#7d74a3', border: 'rgba(205,190,255,.24)', accent: '#b99bff',
    'accent-soft': 'color-mix(in srgb, #b99bff 16%, transparent)', 'on-accent': '#05030c', 'reader-surface': 'transparent'}},
  // A light shell skin as appearance-host.js derives it (light fallbacks, translucent glass).
  paper: {dark: false, tokens: {canvas: 'transparent', base: '#f6f3ec', chrome: 'rgba(246,243,236,.82)', overlay: 'rgba(255,253,248,.72)',
    surface: 'color-mix(in srgb, #1d1b17 6%, transparent)', 'surface-raised': 'color-mix(in srgb, #1d1b17 10%, transparent)',
    text: '#1d1b17', 'text-secondary': '#4a463e', 'text-muted': '#7a7468', border: 'rgba(29,27,23,.2)', accent: '#6b4fd8',
    'accent-soft': 'color-mix(in srgb, #6b4fd8 16%, transparent)', 'on-accent': '#fffdf8', 'reader-surface': 'transparent'}},
};
const FILES = ['index.html', 'app.js', 'app.css', 'boot.js', 'theme-client.js', 'wizard-ui.css', 'wizard-tokens.css', 'wizard-layout.css', 'wizard-sheet.js', 'logo-claude.svg', 'logo-chatgpt.svg'];
const accounts = provider => JSON.stringify({provider, accounts: [
  {id: 'fixture-work', name: 'Fixture work', status: 'connected', plan: 'Pro', usage: {limits: [{label: 'Session', usedPercent: 23}]}, credentials: []},
  {id: 'fixture-personal', name: 'Fixture personal', status: 'connected', plan: 'Pro', usage: {limits: [{label: 'Session', usedPercent: 67}]}, credentials: []}],
  actions: {add: true}, management: {contract: 'wizard.account-management/1', status: 'available'}});

const server = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://fixture');
  const [, provider, ...parts] = u.pathname.split('/');
  const resource = parts.join('/') || 'index.html';
  if (!['chatgpt', 'claude'].includes(provider)) { res.writeHead(404); return res.end(); }
  const send = (type, body) => { res.writeHead(200, {'Content-Type': type}); res.end(body); };
  if (resource === 'api/accounts') return send('application/json', accounts(provider));
  if (!FILES.includes(resource)) { res.writeHead(404); return res.end(); }
  let body = fs.readFileSync(path.join(__dirname, '../images/wizard-' + provider + '/pool-static', resource));
  const mode = u.searchParams.get('mode');
  if (resource === 'index.html' && HOSTED[mode]) {
    // What the app client does when hosted: tokens inline on <html>, hosted flag, the skin's colour scheme.
    const h = HOSTED[mode], inline = Object.entries(h.tokens).map(([k, v]) => `--wz-${k}:${v}`).join(';');
    body = String(body).replace(/<html [^>]*>/, `<html lang="en" data-app="ai-subscriptions" data-skin="${mode}" data-color-scheme="${h.dark ? 'dark' : 'light'}" data-presentation="window" data-wz-hosted="" class="wz-hosted" style="${inline};color-scheme:${h.dark ? 'dark' : 'light'}">`);
  }
  return send(resource.endsWith('.js') ? 'text/javascript' : resource.endsWith('.css') ? 'text/css' : resource.endsWith('.svg') ? 'image/svg+xml' : 'text/html', body);
});

const loud = Array.from({length: 80}, (_, i) => `<p style="margin:0;font:700 26px sans-serif;color:${i % 2 ? '#fff' : '#f0f'}">BEHIND ${i} WWWWWWWWWWWWWWWWWWWWWWWW</p>`).join('');

async function same(page, clip, toggle) {
  await page.evaluate(([t]) => { for (const e of document.querySelectorAll(t)) e.style.visibility = 'visible'; }, [toggle]);
  const over = await page.screenshot({clip});
  await page.evaluate(([t]) => { for (const e of document.querySelectorAll(t)) e.style.visibility = 'hidden'; }, [toggle]);
  const bare = await page.screenshot({clip});
  await page.evaluate(([t]) => { for (const e of document.querySelectorAll(t)) e.style.visibility = 'visible'; }, [toggle]);
  return over.equals(bare);
}

(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({headless: true, executablePath: process.env.BROWSER_EXECUTABLE, args: ['--no-sandbox']});
  const results = [];
  try {
    for (const provider of ['chatgpt', 'claude']) for (const mode of ['nebula', 'paper', 'standalone']) for (const width of [412, 1280]) {
      const page = await browser.newPage({viewport: {width, height: 860}, deviceScaleFactor: 1, colorScheme: mode === 'paper' ? 'light' : 'dark'});
      const errors = []; page.on('pageerror', e => errors.push(e.message));
      await page.goto(`http://127.0.0.1:${server.address().port}/${provider}/?mode=${mode}`);
      await page.waitForSelector('.acct:nth-child(2)');
      await page.addStyleTag({content: '*,*::before,*::after,::backdrop{animation:none!important;transition:none!important}'});
      // Loud text behind everything the page shows (a hosted body is transparent, so it sits on the page itself).
      await page.evaluate(html => { const d = document.createElement('div'); d.className = 'qa-behind'; d.style.cssText = 'position:fixed;inset:0;z-index:0;overflow:hidden;pointer-events:none'; d.innerHTML = html; document.body.append(d); }, loud);
      for (const sheet of ['manage', 'account']) {
        if (sheet === 'manage') await page.locator('#add').click(); else await page.locator('.acct').first().click();
        const d = page.locator('#' + sheet);
        await d.waitFor({state: 'visible'});
        const b = await d.boundingBox(); assert(b && b.width > 100 && b.height > 60, sheet + ' rendered');
        // Inside the rounded corners and border, the panel fill only.
        const clip = {x: Math.round(b.x + 24), y: Math.round(b.y + 24), width: Math.round(b.width - 48), height: Math.round(b.height - 48)};
        const style = await d.evaluate(e => { const s = getComputedStyle(e); return `${s.backgroundColor} ${s.backgroundImage.slice(0, 60)} blur=${s.backdropFilter}`; });
        results.push({provider, mode, width, panel: '#' + sheet, opaque: await same(page, clip, '.qa-behind'), style});
        // The sticky close button over loud stripes inside the sheet, scrolled under it.
        await d.evaluate(e => { const t = document.createElement('div'); t.className = 'qa-inside'; t.style.cssText = 'clear:both;height:1600px;background:repeating-linear-gradient(45deg,#f0f 0 6px,#ff0 6px 12px)'; e.append(t); e.scrollTop = 0; });
        const x = d.locator('.wz-sheet-x');
        await d.evaluate(e => { const t = e.querySelector('.qa-inside'); e.scrollTop = t.offsetTop + 40; });
        const xb = await x.boundingBox(); assert(xb && xb.width >= 30, sheet + ' close button rendered');
        const xclip = {x: Math.round(xb.x + xb.width / 2 - 8), y: Math.round(xb.y + xb.height / 2 - 8), width: 16, height: 16};
        // Hide the × glyph itself so only the button's fill is compared.
        await x.evaluate(e => { e.style.color = 'transparent'; });
        results.push({provider, mode, width, panel: '#' + sheet + ' .wz-sheet-x', opaque: await same(page, xclip, '.qa-inside'), style: await x.evaluate(e => getComputedStyle(e).backgroundColor + ' ' + getComputedStyle(e).backgroundImage.slice(0, 60))});
        await x.evaluate(e => { e.style.color = ''; });
        await d.evaluate(e => { e.querySelector('.qa-inside').remove(); e.close(); });
      }
      // app-client.js and app-identity.js are the shell's own files: a 404 here is expected.
      assert.deepEqual(errors, [], provider + ' ' + mode + ' page errors');
      await page.close();
    }
  } finally { await browser.close(); server.close(); }
  const bad = results.filter(r => !r.opaque);
  console.log(JSON.stringify({checked: results.length, see_through: bad}, null, 1));
  assert.equal(bad.length, 0, 'pool sheets and their close buttons must be fully opaque');
  console.log(`PASS ${results.length} panel checks: ChatGPT + Claude, hosted Nebula + hosted light + standalone, 412px + 1280px, both sheets and their close buttons are opaque.`);
})().catch(e => { console.error(e); process.exitCode = 1; server.close(); });
