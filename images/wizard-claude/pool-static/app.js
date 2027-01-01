"use strict";
const $ = id => document.getElementById(id);
const TERMINAL = new Set(['succeeded', 'failed', 'cancelled', 'expired', 'needs_review']);
const STATUS = {ready: 'Active', connected: 'Active', ok: 'Active', renewing: 'Renewing', expired: 'Sign in again', cooldown: 'Cooling down', exhausted: 'Limit reached', error: 'Problem'};
const OK = new Set(['ready', 'connected', 'ok']);
let snapshot = null, active = null, busy = false, timer = null, intent = null, before = 0, adopting = false;
let dialogHidden = false, lastRootBack = 0, openAccount = null;
// Every pop-up is a kit sheet (wizard-sheet.js): ×, Esc, tap outside, Back and swipe down all close it.
const openSheet = d => { if (window.WzSheet) WzSheet.open(d); else if (!d.open) d.showModal(); };
const manageable = () => snapshot?.management?.contract === 'wizard.account-management/1' && snapshot.management.status === 'available';
const allowed = (action, account, credential) => manageable() && (action === 'add' ? snapshot.actions?.add === true
  : action === 'prefer' ? account?.actions?.prefer === true && account.preferred !== true && Boolean(credential?.id)
  // The original Claude Code sign-in always follows added ones in Hermes; signing that same account in here once
  // makes it an added account the agent can put first (the Claude Code sign-in itself stays as it is).
  : action === 'adopt' ? account?.source === 'legacy-claude-code' && account.actions?.prefer === false && snapshot.actions?.add === true
  : account?.actions?.[action] === true && credential?.managed === true);

const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const provider = () => snapshot?.provider || (location.pathname.includes('claude') ? 'claude' : 'chatgpt');
const brand = () => provider() === 'claude' ? 'Claude' : 'ChatGPT';
// The app's own sign-in (not the agent's): Claude's original Claude Code login, or ChatGPT's app-held 0.3.0 sign-in
// (chatgpt-connection#22). Each signs in and out on its own page.
const isLegacy = a => a?.source === 'legacy-claude-code' || a?.source === 'legacy-chatgpt';
const legacyPage = () => provider() === 'claude' ? 'claude-code/' : 'chatgpt-login/';
const hermesAccounts = () => (snapshot?.accounts || []).filter(a => !isLegacy(a));
// One line: what the agent can do with this connection.
const WHAT = {claude: 'Your agent thinks and works with your Claude plans.', chatgpt: 'Your agent thinks and works with your ChatGPT plans.'};

async function api(path, body) {
  const r = await fetch(path, {cache: 'no-store', ...(body ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Wizard-Account-Action': '1'}, body: JSON.stringify(body)} : {})});
  if (!r.ok) {
    const e = new Error('Request failed'); e.status = r.status;
    try { const d = await r.json(); e.detail = typeof d.error === 'string' ? d.error : ''; } catch { e.detail = ''; }
    throw e;
  }
  return r.json();
}
// ChatGPT refuses Codex device codes until the owner turns this on once; say so before the code, not after.
const DEVICE_HINT = 'First, in ChatGPT open Settings → Security and turn on “Device code sign-in for Codex”.';

function usedOf(l) {
  if (typeof l.usedPercent === 'number') return Math.round(l.usedPercent);
  if (typeof l.remainingPercent === 'number') return Math.round(100 - l.remainingPercent);
  return null;
}
// A clock time reads better than "in 31 h": today/tomorrow by time, later by weekday.
function whenText(ts) {
  const d = new Date(ts), ms = d - Date.now();
  if (!Number.isFinite(ms)) return '';
  if (ms <= 60000) return 'now';
  const time = d.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
  const day = n => new Date(n.getFullYear(), n.getMonth(), n.getDate()).getTime();
  const days = Math.round((day(d) - day(new Date())) / 86400000);
  if (days === 0) return ms < 3600000 ? `in ${Math.max(1, Math.round(ms / 60000))} min` : `today ${time}`;
  if (days === 1) return `tomorrow ${time}`;
  return `${d.toLocaleDateString([], {weekday: 'short'})} ${time}`;
}
function resetText(ts) { const w = whenText(ts); return w ? (w === 'now' ? 'Resets now' : `Resets ${w}`) : ''; }
// A full shared meter (session or all-models weekly) stops the account until it resets. A model-scoped
// weekly meter (e.g. one model's own allowance) does not, so it never marks the whole account as stopped.
function blockingLimits(a) {
  return (a.usage?.limits || []).filter(l => !/^weekly_scoped:/.test(String(l.id || '')) && (usedOf(l) ?? 0) >= 100
    && (!l.resetsAt || new Date(l.resetsAt) > Date.now()));
}
// The account-wide weekly meter (Claude's all-models week; ChatGPT's weekly window), or null.
function weeklyLimit(a) {
  const limits = a.usage?.limits || [];
  return limits.find(l => /^weekly_all:/.test(String(l.id || '')) || l.id === 'seven_day')
    || limits.find(l => !/^weekly_scoped:/.test(String(l.id || '')) && /week/i.test(String(l.label || '')) && usedOf(l) != null) || null;
}
// 95% of the week is gone: for planning it is used up, though the agent may still spend the rest (claude-connection#38).
const USED_UP = 95;
function availability(a) {
  if (!OK.has(a.status)) return {ok: false, word: STATUS[a.status] || a.status || 'Unknown'};
  const full = blockingLimits(a);
  const week = weeklyLimit(a);
  if (!full.length && week && (usedOf(week) ?? 0) >= USED_UP) return {ok: true, low: true, word: 'Used up'};
  if (!full.length) return {ok: true, word: 'Available'};
  const until = full.map(l => l.resetsAt).filter(Boolean).sort().pop() || null;
  const weekly = full.some(l => /week/i.test(String(l.id) + ' ' + String(l.label)));
  return {ok: false, word: weekly ? 'Weekly limit' : 'Session limit', until};
}
const PLAN_NOTE = {claude: {pro: 'Pro has the smallest Claude limits.', 'max 5x': 'Max 5x has about 5× Pro usage.', 'max 20x': 'Max 20x has about 20× Pro usage.'}};
const planNote = plan => PLAN_NOTE[provider()]?.[String(plan || '').trim().toLowerCase()] || '';
const ordered = list => [...list].sort((x, y) => (x.priority ?? 1e9) - (y.priority ?? 1e9));
// The agent orders accounts by itself: the one whose weekly limit resets soonest (and still has room) goes first,
// so no quota expires unused. A seeded Claude Code login can't lead until it is signed in to the agent once.
const autoOn = () => snapshot?.autoOrder?.enabled === true;
const needsLead = a => autoOn() && snapshot.autoOrder.needsSignIn === true && snapshot.autoOrder.wanted === a?.id && allowed('adopt', a);
const AUTO_NOTE = 'Order is automatic: the account that resets soonest is used first.';
function limitLabel(l) {
  const id = String(l.id || '');
  if (id.startsWith('session:')) return 'Session (5 h)';
  if (id.startsWith('weekly_all:')) return 'Weekly · all models';
  return l.label || 'Limit';
}
function grantName(c) {
  const generic = !c.name || /^(openai-codex-oauth|anthropic-oauth|claude-oauth)(-\d+)?$|^device_code$|^claude_code$/.test(c.name);
  return generic ? 'Sign-in ' + String(c.id).slice(0, 4) : c.name;
}

// When the original Claude Code sign-in ends (server: signinExpiresAt; warn from `signin.warnDays` days left).
function signinLeft(at) { const t = Date.parse(at); return Number.isFinite(t) ? t - Date.now() : NaN; }
// A one-year sign-in (claude-connection#27, `signinKind: one_year`) says until when, and warns from 14 days.
function signinText(at, kind) {
  const left = signinLeft(at), day = 864e5;
  if (!(left > 0)) return 'Sign-in has ended';
  const when = left >= 2 * day ? `in ${Math.floor(left / day)} days` : left >= day ? 'in 1 day' : left < 1.5 * 36e5 ? 'in 1 hour' : `in ${Math.round(left / 36e5)} hours`;
  if (kind === 'one_year') return signinSoon(at) ? `One-year sign-in ends ${when}` : `Signed in until ${new Date(at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})}`;
  return `Sign-in ${quiet() ? 'ends' : 'renews'} ${when}`;
}
function signinSoon(at) { const left = signinLeft(at); return Number.isFinite(left) && Math.floor(left / 864e5) <= (snapshot?.signin?.warnDays ?? 5); }

// Names that say nothing about which account it is: Hermes' default label and generic sign-in names.
const PLACEHOLDER = /^(Subscription|Claude|ChatGPT|Claude subscription|ChatGPT subscription)( \d+)?$/;
// The owner's own nickname for a sign-in, when it adds something to the email (claude-connection#38).
function nickname(a, title) {
  const n = String(a.name || '').trim();
  return n && !isLegacy(a) && n !== a.email && n !== title && !n.includes('*') && !PLACEHOLDER.test(n) ? n : '';
}
function accountTitle(a) {
  const legacy = isLegacy(a);
  // The whole email is the headline: three Gmail rows cut to their first letters (m***@g***) can't be told apart.
  if (a.email && !a.email.includes('*')) return {title: a.email, domain: ''};
  // An older agent only sends a masked email; the owner's nickname for that sign-in reads better.
  const nick = nickname(a, '');
  if (a.email && nick) return {title: nick, domain: a.email};
  return {title: a.email || nick || (legacy ? (provider() === 'claude' ? 'Claude Code sign-in' : 'ChatGPT sign-in') : brand() + ' account'), domain: ''};
}
// Local day and time of a reset, like "Mon 7 Dec, 9 PM".
function resetDay(ts) {
  const d = new Date(ts);
  if (!Number.isFinite(d.getTime())) return '';
  const day = d.toLocaleDateString('en-GB', {weekday: 'short', day: 'numeric', month: 'short'}).replace(',', '');
  const time = d.toLocaleTimeString('en-US', d.getMinutes() ? {hour: 'numeric', minute: '2-digit'} : {hour: 'numeric'});
  return `${day}, ${time}`;
}
// One plain line under the email: plan, how much of the week is used, and when it resets.
function weekLine(a) {
  const week = weeklyLimit(a), used = week ? usedOf(week) : null;
  return [a.plan || '', used == null ? '' : `${used}% used`, week?.resetsAt && resetDay(week.resetsAt) ? `resets ${resetDay(week.resetsAt)}` : ''];
}
// The account the agent is on right now: the first in its order that is not stopped by a limit.
const inUse = list => ordered(list).find(a => availability(a).ok) || null;

/* ---------- the quiet page (switch `quiet-accounts`, claude-connection#46): each thing said once ---------- */
// The server marks the page (data-quiet) before first paint; every answer keeps it in step with the switch.
const quiet = () => document.documentElement.hasAttribute('data-quiet');
const CLOSE = 90;
const usable = a => ['ready', 'connected', 'renewing'].includes(a.status);
// The one meter a row shows: the account's week, else its first account-wide limit.
const mainLimit = a => weeklyLimit(a) || (a.usage?.limits || []).find(l => !/^weekly_scoped:/.test(String(l.id || '')) && usedOf(l) != null) || null;
function quietMeter(a, l, label) {
  const u = usedOf(l), bar = el('i'), fill = el('b'), meter = el('span', 'wz-meter' + (u >= CLOSE ? ' hot' : ''));
  fill.style.setProperty('--v', Math.max(0, Math.min(100, u || 0)) + '%');
  bar.setAttribute('role', 'meter'); bar.setAttribute('aria-label', `${accountTitle(a).title} ${limitLabel(l)}`);
  bar.setAttribute('aria-valuemin', '0'); bar.setAttribute('aria-valuemax', '100'); bar.setAttribute('aria-valuenow', String(u ?? 0));
  bar.append(fill);
  if (label) meter.append(el('span', null, label));
  meter.append(bar);
  return meter;
}
const usedText = l => usedOf(l) == null ? '' : `${usedOf(l)}% used`;
// Kept on one line: a phone never leaves "PM" alone on the next.
const resetsText = l => l.resetsAt && resetDay(l.resetsAt) ? `resets ${resetDay(l.resetsAt)}`.replaceAll(' ', '\u00a0') : '';
// Only what needs attention gets a word; a working account gets none.
function attention(a) {
  if (a.status === 'expired') return 'Sign-in expired';
  if (a.status === 'not_connected') return 'Not signed in';
  if (a.status === 'renewing') return '';   // the agent renews it by itself
  const state = availability(a);
  // The row already ends with its main limit's reset, so only another limit's return is said here.
  if (!state.ok && state.until && state.until !== mainLimit(a)?.resetsAt) return `${state.word}, back ${whenText(state.until)}`;
  return state.ok && !state.low ? '' : state.word;
}
function noUsageText(a) {
  return a.signinKind === 'one_year' ? 'Usage not shown for a one-year sign-in' : a.usageStatus === 'unavailable' ? 'Usage unavailable right now' : 'No usage yet';
}
function renderQuiet(a, all) {
  const li = el('li', 'acct'); li.dataset.accountId = a.id;
  const head = el('button', 'wz-row');
  head.type = 'button'; head.setAttribute('aria-haspopup', 'dialog'); head.addEventListener('click', () => openAccountSheet(a.id));
  const {title, domain} = accountTitle(a), main = el('span', 'wz-main'), line = el('b');
  line.append(nameText(title, a.email));
  if (all.length > 1 && inUse(all) === a) line.append(el('span', 'plan in-use', 'In use'));
  const limit = mainLimit(a), word = attention(a), small = el('small');
  const facts = [a.plan || '', domain, limit ? (weeklyLimit(a) ? '' : limitLabel(limit) + ' ') + usedText(limit) : usable(a) && a.usageStatus === 'unavailable' ? 'usage unavailable' : '', limit ? resetsText(limit) : ''];
  if (word) small.append(el('span', 'state', word));
  small.append([word, ...facts].filter(Boolean).join(' · ').slice(word.length));
  main.append(line); if (small.textContent) main.append(small);
  head.append(main);
  const use = el('span', 'use');
  if (limit) use.append(quietMeter(a, limit, ''));
  // Any other limit (one model's own week, the session) joins the row only when it is nearly gone. A full limit that
  // stops the account is already the state in words, and then no model's own week matters.
  const full = blockingLimits(a);
  for (const l of a.usage?.limits || []) {
    if (l === limit || (usedOf(l) ?? 0) < CLOSE || full.includes(l) || full.includes(limit)) continue;
    use.append(quietMeter(a, l, [`${limitLabel(l)} ${usedText(l)}`, l.resetsAt !== limit?.resetsAt ? resetsText(l) : ''].filter(Boolean).join(' · ')));
  }
  if (use.childNodes.length) head.append(use);
  const chev = el('span', 'chev', '›'); chev.setAttribute('aria-hidden', 'true'); head.append(chev);
  li.append(head);
  rowActions(a, li);
  return li;
}
// What the rows leave out: every limit, a nickname, when the sign-in ends, and why the order may change.
function fillQuietSheet(a) {
  const {title, domain} = accountTitle(a), list = snapshot.accounts;
  $('acct-text').textContent = [a.plan || '', list.length > 1 && inUse(list) === a ? 'In use' : '', attention(a), nickname(a, title), domain].filter(Boolean).join(' · ');
  $('acct-plan').textContent = [isLegacy(a) && a.signinExpiresAt && usable(a) ? signinText(a.signinExpiresAt, a.signinKind) + '.' : '',
    needsLead(a) ? 'It resets soonest: sign in to it once so your agent can use it first.' : ''].filter(Boolean).join(' ');
  $('acct-auto').textContent = 'The account that resets soonest goes first, so this may change.';
  const limits = a.usage?.limits || [];
  $('acct-limits').replaceChildren(...limits.map(l => quietMeter(a, l, [`${limitLabel(l)} ${usedText(l)}`, resetsText(l)].filter(Boolean).join(' · '))),
    ...(!limits.length && usable(a) ? [el('span', 'muted', noUsageText(a))] : []));
  const year = isLegacy(a) && a.signinExpiresAt && usable(a) && a.signinKind !== 'one_year' && !signinSoon(a.signinExpiresAt);
  $('acct-year').hidden = !year;
  $('acct-year').setAttribute('href', legacyPage() + '?connect=1&year=1');
}

// A long email wraps before its @ on a phone, never inside a word.
function nameText(title, email) {
  const tb = el('span', 'name'), at = title.lastIndexOf('@'); tb.title = email || title;
  if (at > 0) tb.append(title.slice(0, at), document.createElement('wbr'), title.slice(at)); else tb.textContent = title;
  return tb;
}

function renderAccount(a, i, all) {
  if (quiet()) return renderQuiet(a, all);
  const li = el('li', 'acct'); li.dataset.accountId = a.id;
  // Every row opens its sheet: plan, limits, use first, and sign-in actions.
  const head = el('button', 'wz-row');
  head.type = 'button'; head.setAttribute('aria-haspopup', 'dialog'); head.addEventListener('click', () => openAccountSheet(a.id));
  // Label each subscription by its full signed-in email; a nickname (if the owner gave one) joins the line under it.
  const {title, domain} = accountTitle(a);
  const nick = nickname(a, title);
  const main = el('span', 'wz-main');
  const line = el('b');
  line.append(nameText(title, a.email));
  // The account the agent uses right now (rows keep the agent's order: first tried at the top).
  if (all.length > 1 && inUse(all) === a) line.append(el('span', 'plan in-use', 'In use'));
  main.append(line, el('small', null, [nick, ...weekLine(a), needsLead(a) ? 'Resets soonest' : '', domain].filter(Boolean).join(' · ')));
  // Usage lives inside the row: under the name when narrow, beside it when the window is wide.
  const use = el('span', 'use');
  const state = availability(a);
  const pill = el('span', 'wz-pill ' + (state.ok && !state.low ? 'ok' : 'warn'), state.word);
  head.append(el('span', 'wz-tile', title.trim().charAt(0).toUpperCase() || '?'), main, use, pill);
  const chev = el('span', 'chev', '›'); chev.setAttribute('aria-hidden', 'true'); head.append(chev);
  li.append(head);
  if (state.until) use.append(el('span', 'back', `Back ${whenText(state.until)}`));

  const limits = a.usage?.limits || [];
  for (const l of limits) {
    const u = usedOf(l), pct = Math.max(0, Math.min(100, u || 0));
    const meter = el('span', 'wz-meter' + (u >= 90 ? ' hot' : '')), label = el('span');
    label.append(el('span', null, limitLabel(l)), el('span', 'meter-val', u == null ? '—' : `${u}% used`));
    if (l.resetsAt) label.append(el('span', 'meter-reset', resetText(l.resetsAt)));
    const bar = el('i'), fill = el('b');
    fill.style.setProperty('--v', pct + '%');
    bar.setAttribute('role', 'meter'); bar.setAttribute('aria-label', `${title} ${l.label}`);
    bar.setAttribute('aria-valuemin', '0'); bar.setAttribute('aria-valuemax', '100'); bar.setAttribute('aria-valuenow', String(u ?? 0));
    bar.append(fill); meter.append(label, bar); use.append(meter);
  }
  if (!limits.length) use.append(el('span', 'muted', noUsageText(a)));

  rowActions(a, li);
  return li;
}

// What one tap on the row itself can fix: reconnect, sign in again, sign in to use it first.
function rowActions(a, li) {
  const legacy = isLegacy(a);
  const fix = needsReconnect(a);
  if (fix) {
    // A sign-in that stopped working is fixed in one tap, right on its row.
    const again = el('button', 'link', 'Reconnect'); again.type = 'button'; again.disabled = busy;
    again.dataset.reconnect = a.id;
    again.addEventListener('click', () => ask('reconnect', a, fix));
    li.append(again);
  }
  if (needsLead(a)) {
    // It resets soonest, but the agent can only put it first once it is signed in there too: one tap starts that.
    const lead = el('button', 'link', 'Sign in to use it first'); lead.type = 'button'; lead.disabled = busy;
    lead.dataset.lead = a.id;
    lead.addEventListener('click', () => ask('adopt', a));
    li.append(lead);
  }
  if (legacy && a.signinExpiresAt && ['ready', 'connected', 'renewing'].includes(a.status)) {
    // The original sign-in ends on a fixed date (about four weeks after Connect); say so, and warn in time.
    const soon = signinSoon(a.signinExpiresAt);
    if (soon || !quiet()) {
      const note = el('p', 'signin' + (soon ? ' warn' : ''), signinText(a.signinExpiresAt, a.signinKind) + (soon && !quiet() ? ': reconnect before then or your agent stops answering with it.' : ''));
      note.dataset.signin = soon ? 'warn' : 'ok';
      li.append(note);
    }
    if (soon) {
      const again = el('a', 'link', 'Reconnect'); again.href = legacyPage() + '?connect=1'; again.dataset.legacySignin = 'renew';
      li.append(again);
    } else if (a.signinKind !== 'one_year') {
      // A four-week sign-in (from before claude-connection#27) can be swapped for a one-year one in one tap.
      const year = el('a', 'link', 'Sign in for a year'); year.href = legacyPage() + '?connect=1&year=1'; year.dataset.legacySignin = 'year';
      if (!quiet()) li.append(year);   // the quiet page offers it in the account's sheet
    }
  }
  if (legacy && !['ready', 'connected', 'renewing'].includes(a.status)) {
    // The original Claude Code sign-in (the one the agent's Claude Code provider uses) renews on its own page.
    const again = el('a', 'link', 'Sign in again'); again.href = legacyPage(); again.dataset.legacySignin = '1';
    li.append(again);
  }
}

/* ---------- account sheet: the rare per-account actions ---------- */
function fillAccountSheet() {
  const a = (snapshot?.accounts || []).find(x => x.id === openAccount);
  if (!a) { if ($('account').open) $('account').close(); return; }
  const legacy = isLegacy(a);
  const {title, domain} = accountTitle(a);
  const state = availability(a);
  $('acct-title').textContent = a.email && !a.email.includes('*') ? a.email : title;
  $('acct-text').textContent = [a.plan ? `${a.plan} plan` : '', state.word + (state.until ? ` until ${whenText(state.until)}` : '')].filter(Boolean).join(' · ') || domain;
  $('acct-plan').textContent = [planNote(a.plan),
    a.preferred ? 'Your agent uses this account first and moves to the next when it hits a limit.'
      : legacy && a.actions?.prefer === false ? 'Your agent switches to this account on its own when the others hit a limit.'
      : (a.priority != null ? 'Your agent uses this account when the ones above it hit a limit.' : ''),
    needsLead(a) ? 'It resets soonest, so it should go first: sign in to it once with Use first.' : ''].filter(Boolean).join(' ');
  const prefer = (a.credentials || [])[0];
  const how = allowed('prefer', a, prefer) ? 'prefer' : allowed('adopt', a) ? 'adopt' : '';
  $('acct-auto').hidden = !autoOn() || !how;
  $('acct-auto').textContent = 'The order is automatic (soonest reset first), so a choice made here may change at the next reorder.';
  $('prefer').hidden = !how; $('prefer').disabled = busy;
  $('prefer').onclick = () => { $('account').close(); ask(how, a, prefer); };
  $('acct-limits').hidden = !quiet(); $('acct-year').hidden = true;
  if (quiet()) fillQuietSheet(a);
  // The original Claude Code sign-in signs in and out on its own page.
  $('legacy-manage').hidden = !legacy;
  $('legacy-manage').setAttribute('href', legacyPage());
  const rows = (legacy ? [] : (a.credentials || [])).map(c => {
    const r = el('div', 'grant');
    r.append(el('span', 'grant-name', grantName(c)));
    if (manageable() && c.managed === true) {
      for (const action of ['reconnect', 'remove']) {
        if (!allowed(action, a, c)) continue;
        const b = el('button', 'link' + (action === 'remove' ? ' danger' : ''), action === 'reconnect' ? 'Reconnect' : 'Remove');
        b.type = 'button'; b.disabled = busy;
        b.addEventListener('click', () => { $('account').close(); ask(action, a, c); });
        r.append(b);
      }
    }
    return r;
  });
  $('grants').replaceChildren(...rows);
}
function openAccountSheet(id) { openAccount = id; fillAccountSheet(); openSheet($('account')); }
$('account').addEventListener('close', () => { openAccount = null; });

// One sentence on what the agent can do right now, so a limit is never hidden behind "Active".
function summary(accounts) {
  if (!accounts.length) return '';
  const list = ordered(accounts), open = inUse(accounts);
  const name = a => accountTitle(a).title + (a.plan ? ` (${a.plan})` : '');
  if (open) return list.length > 1 ? `Using ${name(open)} now.` : '';
  // Nothing is at a limit: the accounts stopped because a sign-in expired or ended, not because of usage.
  if (!list.some(a => OK.has(a.status)) && list.some(a => a.status === 'expired')) return 'Sign in again to keep using it.';
  const back = list.map(a => availability(a).until).filter(Boolean).sort()[0];
  return `Every account is at its limit${back ? `; the first is back ${whenText(back)}` : ''}.`;
}

function renderDetails(data) {
  const facts = [
    ['Service', data.name || brand()],
    ['Accounts', String(data.accounts.length)],
    ['Agent sign-ins', data.management?.status || 'unknown'],
    ['Note', data.management?.message || ''],
    ['Agent', data.agent || ''],
    ['Contract', data.management?.contract || ''],
    ...data.accounts.map(a => ['Account ' + String(a.id).slice(0, 12), [a.source || 'agent', a.status, (a.credentials || []).length + ' sign-in(s)'].filter(Boolean).join(' · ')])
  ].filter(([, v]) => v);
  $('details').replaceChildren(...facts.flatMap(([k, v]) => [el('dt', null, k), el('dd', null, v)]));
}

function render(data) {
  snapshot = data;
  document.documentElement.toggleAttribute('data-quiet', data.quietAccounts === true);
  $('title').textContent = data.name || brand();
  document.title = data.name || brand();
  $('conn-name').textContent = data.name || brand();
  if (!$('sigil').getAttribute('src')) $('sigil').src = `logo-${provider() === 'claude' ? 'claude' : 'chatgpt'}.svg`;
  const n = data.accounts.length;
  $('count').textContent = String(n); $('count').hidden = !n;
  $('accounts').replaceChildren(...ordered(data.accounts).map(renderAccount));
  $('conn-line').textContent = summary(data.accounts) || WHAT[provider()] || '';
  const lead = data.accounts.find(needsLead);
  $('order-note').hidden = !autoOn() || n < 2 || quiet();
  $('order-note').textContent = AUTO_NOTE + (lead ? ` ${accountTitle(lead).title} resets soonest: sign in to it once so your agent can use it first.` : '');
  // One status for the whole connection: Connected when any account works.
  // A fresh Wizard has no account broker, so the inventory is "unavailable" by design: its Claude Code sign-in is the
  // agent's own, so a working one is simply Connected (it said Needs attention while chats worked).
  const legacyOk = (data.legacySignin === true || Boolean(data.appLogin)) && data.accounts.some(a => isLegacy(a) && OK.has(a.status));
  const [kind, word] = legacyOk ? ['ok', 'Connected'] : data.inventoryStatus === 'unavailable' ? ['warn', 'Needs attention']
    : data.accounts.some(a => OK.has(a.status)) ? ['ok', 'Connected'] : n ? ['warn', 'Needs attention'] : ['off', 'Not connected'];
  $('conn-pill').className = 'wz-pill ' + kind; $('conn-pill').textContent = word;
  renderDetails(data);
  if (openAccount) fillAccountSheet();
  // The agent could not be asked (or cannot take sign-ins from here): say why with a Retry, never a dead Sign in.
  const problem = data.inventoryStatus === 'unavailable' ? (data.error?.message || 'Can’t reach your agent right now.')
    : (data.management?.status === 'off' && !n ? (data.management.message || 'Signing in from this app is switched off on your agent.') : '');
  $('problem').hidden = !problem || data.legacySignin === true || legacyOk;
  $('problem-text').textContent = problem;
  $('empty').hidden = n > 0 || !$('problem').hidden;
  const resume = dialogHidden && busy;
  const fallback = legacyFallback();
  $('add').hidden = !resume && !allowed('add') && !fallback;
  $('add').disabled = !resume && !fallback && (busy || !allowed('add'));
  $('add').classList.toggle('secondary', quiet() && n > 0 && !resume && !fallback);
  $('add').textContent = resume ? 'Resume sign-in' : (n && !fallback ? 'Add account' : 'Connect');
}

// Without the agent's account broker (the fresh-mode Hermes Agent app or an older plugin) Claude still signs in the
// original way: the official Claude Code login on its own page, which that agent shares. The server decides
// (`legacySignin`): on an alongside box that login would not reach the agent, so the page says why instead.
function legacyFallback() {
  if (provider() !== 'claude' || allowed('add') || snapshot?.legacySignin !== true) return false;
  return !(snapshot?.accounts || []).some(a => ['ready', 'connected', 'renewing'].includes(a.status));
}

// The managed sign-in to reconnect when an account stopped working (expired, a problem, or no usage reading).
function needsReconnect(a) {
  if (isLegacy(a)) return null;
  if (OK.has(a.status) && a.usageStatus !== 'unavailable') return null;
  return (a.credentials || []).find(c => allowed('reconnect', a, c)) || null;
}

const PARAMS = new URLSearchParams(location.search);
const CONNECT = PARAMS.get('connect') === '1';
// `?reconnect=<account id>` (or `?reconnect=1`: the first account that needs it) opens Reconnect directly, so
// Home, the model picker or a notification can send the owner straight to the fix.
const RECONNECT = PARAMS.get('reconnect');
let reconnectTried = false;
function autoReconnect() {
  if (!RECONNECT || reconnectTried || busy || !snapshot) return;
  reconnectTried = true;
  const list = snapshot.accounts || [];
  const a = RECONNECT === '1' ? list.find(needsReconnect) : list.find(x => x.id === RECONNECT);
  if (!a) return;
  const c = needsReconnect(a) || (a.credentials || []).find(x => allowed('reconnect', a, x));
  if (c) { ask('reconnect', a, c); return; }
  if (isLegacy(a)) location.replace(legacyPage() + '?connect=1');
}
let connectTried = false;
function autoConnect() {
  if (!CONNECT || connectTried || busy || !snapshot) return;
  connectTried = true;
  // Fresh Wizard (no account broker): the sign-in is the plain Claude Code page; open it straight at its link and code.
  if (legacyFallback()) { location.replace('claude-code/?connect=1'); return; }
  if (hermesAccounts().length || !allowed('add')) return; // already signed in, or sign-in unavailable: show the app as is
  ask('add'); start();
}

async function refresh() {
  $('refresh').classList.add('spin');
  try {
    const data = await api('api/accounts');
    render(data);
    autoConnect();
    autoReconnect();
    resumeUseFirst();
    $('message').textContent = data.error && data.inventoryStatus !== 'unavailable' ? 'Problem reading accounts.' : '';
  } catch {
    if (snapshot) render({...snapshot, management: {status: 'unavailable'}});
    $('add').hidden = true;
    $('message').textContent = 'Offline. Showing last reading.';
  } finally { $('refresh').classList.remove('spin'); }
}

/* ---------- dialog ---------- */
function setStatus(text, kind) { const s = $('dlg-status'); s.textContent = text || ''; s.className = 'dlg-status' + (kind ? ' ' + kind : ''); }
function showButtons({go = false, goLabel = 'Continue', danger = false, cancel = true, cancelLabel = 'Cancel', close = false}) {
  $('go').hidden = !go; $('go').textContent = goLabel; $('go').classList.toggle('danger', danger); $('go').disabled = false;
  $('cancel').hidden = !cancel; $('cancel').textContent = cancelLabel; $('cancel').disabled = false;
  $('close').hidden = !close;
}

function ask(action, account, credential) {
  if (busy || !allowed(action, account, credential)) return;
  intent = {action, account, credential}; active = null;
  dialogHidden = false;
  const b = brand();
  $('steps').hidden = true; setStatus('');
  if (action === 'add') {
    $('dlg-title').textContent = `Sign in to ${b}`;
    $('dlg-text').textContent = provider() === 'chatgpt'
      ? DEVICE_HINT + (hermesAccounts().length ? ' Use an account not listed yet.' : '')
      : '';
    showButtons({go: true, goLabel: 'Continue'});
  } else if (action === 'adopt') {
    $('dlg-title').textContent = `Use ${accountTitle(account).title} first?`;
    $('dlg-text').textContent = `Sign in to ${account.email || 'this account'} once more so your agent can put it first. Nothing signs out. If your browser is signed in to another Claude account, use a private window.`;
    showButtons({go: true, goLabel: 'Continue'});
  } else if (action === 'prefer') {
    $('dlg-title').textContent = `Use ${accountTitle(account).title} first?`;
    $('dlg-text').textContent = 'Your agent will try this account first and move to the others when it hits a limit. Nothing signs out.';
    showButtons({go: true, goLabel: 'Use first'});
  } else if (action === 'reconnect') {
    $('dlg-title').textContent = `Reconnect ${account.name}`;
    $('dlg-text').textContent = '';
    showButtons({go: true, goLabel: 'Continue'});
  } else {
    $('dlg-title').textContent = 'Remove this sign-in?';
    $('dlg-text').textContent = `${grantName(credential)} · ${account.name}`;
    showButtons({go: true, goLabel: 'Remove', danger: true});
  }
  openSheet($('manage'));
}

async function start() {
  const {action, account, credential} = intent;
  if (!allowed(action, account, credential)) return;
  busy = true; $('add').disabled = true; $('go').disabled = true; $('cancel').disabled = true;
  before = hermesAccounts().length;
  setStatus(action === 'remove' ? 'Removing…' : action === 'prefer' ? 'Updating…' : 'Starting…');
  adopting = action === 'adopt';
  if (adopting) setStatus(USE_FIRST_WAIT, 'wait');
  try {
    const job = await api('api/operations', adopting ? {action: 'add', label: '', confirmed: true, useFirst: account.id}
      : {action, target: credential?.id, label: '', confirmed: true});
    // Use first = sign in, then put it first. Remember that across reloads, a closed sheet and the app reopening
    // after the sign-in; the server keeps the same intent and finishes it even when this page is gone.
    if (adopting && job?.id) savePending({op: job.id, account: account.id, me: meOf(account), at: Date.now()});
    display(job);
  } catch (e) {
    busy = false; $('add').disabled = false; adopting = false; clearPending();
    setStatus(e.status === 409 ? 'Another sign-in is running.' : (e.detail || 'Could not start. Try again.'), 'err');
    showButtons({cancel: true, cancelLabel: 'Close'});
  }
}

function display(job) {
  if (active?.id === job.id && TERMINAL.has(active.status) && !TERMINAL.has(job.status)) return;
  clearTimeout(timer); active = job;
  if (!$('manage').open && !dialogHidden) openSheet($('manage'));
  const pending = loadPending(), uf = job.useFirst || null;
  const useFirst = uf || (pending?.op === job.id ? {state: TERMINAL.has(job.status) ? null : 'signing-in', account: pending.account} : null);
  if (useFirst) $('dlg-title').textContent = `Use ${useFirstName(useFirst)} first`;
  if (TERMINAL.has(job.status) && uf && USE_FIRST_ACTIVE.has(uf.state)) {
    // Signed in; the server is checking it is the same account and putting it first. No second tap.
    busy = true; $('steps').hidden = true; $('dlg-text').textContent = '';
    setStatus(job.status === 'succeeded' ? 'Signed in. Putting it first…' : 'Finishing…', 'wait');
    showButtons({cancel: false});
    sessionStorage.setItem('account-operation', job.id);
    timer = setTimeout(poll, 1200);
    return;
  }
  if (TERMINAL.has(job.status) && uf) { adopting = false; return finishUseFirst(uf, job); }
  if (TERMINAL.has(job.status) && pending?.op === job.id && !(adopting && job.status === 'succeeded')) {
    // The server no longer knows this intent (it restarted): finish here exactly as before.
    if (job.status !== 'succeeded') { adopting = false; return finishUseFirst({state: {cancelled: 'cancelled', expired: 'expired'}[job.status] || 'failed', account: pending.account}, job); }
    adopting = true; intent = {action: 'adopt', account: (snapshot?.accounts || []).find(a => a.id === pending.account) || {id: pending.account, email: pending.me}};
  }
  if (!TERMINAL.has(job.status)) {
    // ChatGPT: copy the code first, then open the sign-in page and paste it there.
    $('dlg-text').textContent = job.userCode ? DEVICE_HINT : '';
    $('steps').hidden = !(job.url || job.userCode || job.inputRequired);
    $('signin').href = job.url || '#'; $('signin-step').hidden = !job.url;
    $('signin').textContent = job.userCode ? 'Open sign-in and paste the code' : 'Open sign-in';
    $('code-step').hidden = !job.userCode; $('user-code').textContent = job.userCode || '';
    $('paste-step').hidden = !job.inputRequired;
    setStatus(useFirst ? USE_FIRST_WAIT : (job.url ? 'Waiting…' : 'Starting…'), 'wait');
    showButtons({cancel: true, cancelLabel: 'Cancel'});
    sessionStorage.setItem('account-operation', job.id);
    timer = setTimeout(poll, 1500);
    return;
  }
  sessionStorage.removeItem('account-operation');
  busy = false; $('steps').hidden = true;
  showButtons({cancel: false, close: true});
  const done = {
    succeeded: job.action === 'remove' ? 'Removed.' : job.action === 'prefer' ? 'Done. Your agent uses this account first.' : 'Connected.',
    cancelled: 'Cancelled.',
    expired: 'Timed out. Try again.',
    failed: 'Did not finish. Try again.',
    needs_review: 'Unclear. Check the list first.'
  }[job.status];
  setStatus(done, job.status === 'succeeded' ? 'ok' : (job.status === 'cancelled' ? '' : 'err'));
  $('dlg-text').textContent = provider() === 'chatgpt' && ['failed', 'expired'].includes(job.status)
    ? 'If ChatGPT refused the code: ' + DEVICE_HINT.replace(/^First, in/, 'in') + ' Then try again.' : '';
  const adopted = adopting && job.action === 'add' && job.status === 'succeeded';
  const adoptFor = adopting ? intent?.account : null;
  adopting = false;
  refresh().then(async () => {
    if (adopted) { clearPending(); return finishAdopt(job, adoptFor); }
    // Success means the agent itself now lists the sign-in; if it does not, say so rather than “Connected”.
    if (job.status === 'succeeded' && job.action !== 'remove' && snapshot?.inventoryStatus === 'unavailable') {
      setStatus('Signed in, but your agent can’t be reached to confirm it. Retry in a moment.', 'err');
    }
    if (job.status === 'succeeded' && job.action === 'add' && (job.duplicateOf || (before > 0 && hermesAccounts().length <= before))) {
      const same = findByCredential([job.duplicateOf, ...(job.credentialIds || [])]);
      $('dlg-title').textContent = 'Already added';
      setStatus(`${same ? `You signed in as ${accountTitle(same).title}, which` : 'That account'} is already listed. Sign out of ${provider() === 'claude' ? 'claude.ai' : brand()} in that browser or use a private window, then try again.`, 'err');
    }
  });
}

// The one-tap Use first for the original Claude Code login: what the server reports, in the owner's words.
function finishUseFirst(uf, job) {
  clearTimeout(timer); clearPending(); sessionStorage.removeItem('account-operation');
  try { localStorage.setItem(SHOWN_KEY, uf.operation || job?.id || ''); } catch { /* storage off: shown again at most once */ }
  busy = false; adopting = false; $('steps').hidden = true; $('dlg-text').textContent = '';
  showButtons({cancel: false, close: true});
  // It may have finished while the sheet was closed: bring the outcome back up once.
  dialogHidden = false; if (!$('manage').open) openSheet($('manage'));
  const me = useFirstName(uf, true);
  const say = () => {
    if (uf.state === 'done') {
      $('dlg-title').textContent = `Use ${useFirstName(uf)} first`;
      setStatus(`Done. Your agent uses ${me} first.`, 'ok');
    } else if (uf.state === 'wrong-account') {
      const other = (snapshot?.accounts || []).find(a => a.id === uf.signedInAs);
      $('dlg-title').textContent = 'Signed in to a different account';
      setStatus(`You signed in as ${other ? accountTitle(other).title : 'another account'}, not ${me}. Sign out of claude.ai in that browser or use a private window, then try again.`
        + (uf.kept && other ? ' That account was kept as an extra account.' : ''), 'err');
    } else if (uf.state === 'cancelled') setStatus('Cancelled.', '');
    else if (uf.state === 'expired') setStatus('Timed out. Try again.', 'err');
    else setStatus(uf.credential ? 'Signed in, but it could not be put first. Open it and choose Use first.' : 'Did not finish. Try again.', 'err');
  };
  say();
  return refresh().then(say);
}
const USE_FIRST_WAIT = 'Signing in… then using this account first.';
const USE_FIRST_ACTIVE = new Set(['signing-in', 'checking', 'preferring']);
const PENDING_KEY = 'use-first', SHOWN_KEY = 'use-first-shown', PENDING_MAX = 30 * 60000;
const meOf = a => a ? (a.email && !a.email.includes('*') ? a.email : accountTitle(a).title) : '';
function savePending(v) { try { sessionStorage.setItem(PENDING_KEY, JSON.stringify(v)); } catch { /* the server keeps it too */ } }
function clearPending() { try { sessionStorage.removeItem(PENDING_KEY); } catch { /* nothing to clear */ } }
function loadPending() {
  try {
    const v = JSON.parse(sessionStorage.getItem(PENDING_KEY) || 'null');
    if (v && /^[A-Za-z0-9_-]{20,64}$/.test(String(v.op)) && Date.now() - v.at < PENDING_MAX) return v;
  } catch { /* unreadable: treat as none */ }
  clearPending(); return null;
}
function useFirstName(uf, full) {
  const pending = loadPending();
  const row = (snapshot?.accounts || []).find(a => a.id === uf?.account)
    || (uf?.credential && (snapshot?.accounts || []).find(a => (a.credentials || []).some(c => c.id === uf.credential)));
  const email = uf?.email && !String(uf.email).includes('*') ? String(uf.email) : '';
  if (full) return email || (pending?.op === uf?.operation && pending?.me) || meOf(row) || 'this account';
  return email ? email.split('@')[0] : row ? accountTitle(row).title : (pending?.me || 'this account').split('@')[0];
}
// A page opened after the sign-in (reloaded, or the app reopened) picks up the Use first that is still running,
// or shows how it ended once, without asking for another tap.
function resumeUseFirst() {
  const uf = snapshot?.useFirst;
  if (!uf || busy || !/^[A-Za-z0-9_-]{20,64}$/.test(String(uf.operation))) return;
  const pending = loadPending();
  let shown = '';
  try { shown = localStorage.getItem(SHOWN_KEY) || ''; } catch { /* storage off */ }
  if (USE_FIRST_ACTIVE.has(uf.state)) {
    busy = true; dialogHidden = false; $('add').disabled = true; active = {id: uf.operation};
    $('dlg-title').textContent = `Use ${useFirstName(uf)} first`; $('dlg-text').textContent = ''; $('steps').hidden = true;
    setStatus(uf.state === 'signing-in' ? USE_FIRST_WAIT : 'Signed in. Putting it first…', 'wait');
    showButtons({cancel: uf.state === 'signing-in', cancelLabel: 'Cancel'});
    openSheet($('manage')); poll();
  } else if (pending?.op === uf.operation || shown !== uf.operation) {
    $('dlg-title').textContent = `Use ${useFirstName(uf)} first`;
    openSheet($('manage')); finishUseFirst(uf, null);
  }
}

// After signing the original Claude Code account in once more: when the agent now lists it as an added
// account (the original row folds into it), put it first in the same step; otherwise say what happened.
const findByCredential = ids => (snapshot?.accounts || []).find(a => (a.credentials || []).some(c => ids.includes(c.id)));
async function finishAdopt(job, account) {
  const stillSeparate = (snapshot?.accounts || []).some(a => a.source === 'legacy-claude-code');
  const id = (job.credentialIds || [])[0];
  if (job.duplicateOf || stillSeparate || !id) {
    // The browser was signed in to another Claude account. A second sign-in to an account the agent already has is
    // removed again by the agent (when the older one still works), so nothing is left over; a new account is kept.
    const other = findByCredential([job.duplicateOf, id].filter(Boolean).filter(x => !(account?.credentials || []).some(c => c.id === x)));
    const me = account ? (account.email && !account.email.includes('*') ? account.email : accountTitle(account).title) : 'this one';
    $('dlg-title').textContent = 'Signed in to a different account';
    setStatus(`You signed in as ${other ? accountTitle(other).title : 'another account'}, not ${me}. Sign out of claude.ai in that browser or use a private window, then try again.`
      + (!job.duplicateOf && other ? ' That account was kept as an extra account.' : ''), 'err');
    return;
  }
  busy = true; setStatus('Putting it first…', 'wait');
  try { display(await api('api/operations', {action: 'prefer', target: id, label: '', confirmed: true})); }
  catch { busy = false; setStatus('Signed in. Open it and choose Use first.', 'err'); }
}

async function poll() {
  const id = active.id;
  try { const job = await api('api/operations/' + id); if (active?.id === id) display(job); }
  catch (e) {
    if (active?.id !== id || TERMINAL.has(active.status)) return;
    if (e.status === 404 && snapshot?.useFirst?.operation === id && !USE_FIRST_ACTIVE.has(snapshot.useFirst.state)) finishUseFirst(snapshot.useFirst, null);
    else if (e.status === 404) display({...active, status: 'needs_review'});
    else { setStatus('Checking…'); timer = setTimeout(poll, 3000); }
  }
}

$('go').addEventListener('click', start);
$('cancel').addEventListener('click', async () => {
  if (!busy || !active?.id) { $('manage').close(); return; }
  $('cancel').disabled = true; setStatus('Cancelling…');
  try { display(await api('api/operations', {action: 'cancel', operation: active.id})); }
  catch { setStatus('Checking…'); $('cancel').disabled = false; }
});
$('close').addEventListener('click', () => $('manage').close());
// Closing the sheet any way (×, Esc, outside, Back, swipe) while a sign-in runs only hides it: the sign-in keeps
// going and the main button offers "Resume sign-in". Cancel is the one control that stops it.
$('manage').addEventListener('close', () => { if (busy) { dialogHidden = true; if (snapshot) render(snapshot); } });
$('copy').addEventListener('click', async () => {
  const code = $('user-code').textContent;
  try { await navigator.clipboard.writeText(code); $('copy').textContent = 'Copied'; }
  catch { const r = document.createRange(); r.selectNodeContents($('user-code')); getSelection().removeAllRanges(); getSelection().addRange(r); $('copy').textContent = 'Selected'; }
  setTimeout(() => { $('copy').textContent = 'Copy'; }, 1800);
});
$('submit-code').addEventListener('click', async () => {
  const code = $('code').value.trim(); if (!code) return;
  $('code').value = ''; $('submit-code').disabled = true; setStatus('Checking…');
  try { display(await api('api/operations', {action: 'submit', operation: active.id, code})); }
  catch { setStatus('Checking… do not paste again.'); }
  finally { $('submit-code').disabled = false; }
});
$('refresh').addEventListener('click', refresh);
$('retry').addEventListener('click', refresh);
$('add').addEventListener('click', () => {
  if (dialogHidden && busy && active) { dialogHidden = false; display(active); render(snapshot); }
  else if (legacyFallback()) location.href = 'claude-code/';
  else if (snapshot) ask('add');
});

// Back closes local UI without cancelling provider work or leaving the app.
// A plain tab allows exit only on a second root Back within two seconds.
history.replaceState({...history.state, wizardSubscriptions: 'root'}, '');
history.pushState({...history.state, wizardSubscriptions: 'guard'}, '');
addEventListener('popstate', () => {
  if ($('manage').open) {
    dialogHidden = busy;
    $('manage').close();
    if (snapshot) render(snapshot);
    lastRootBack = 0;
  } else if ($('account').open) {
    $('account').close();
    lastRootBack = 0;
  } else {
    const now = Date.now();
    if (parent === window && lastRootBack && now - lastRootBack < 2000) { history.back(); return; }
    lastRootBack = now;
    $('message').textContent = parent === window ? 'Press back again to exit' : 'Subscriptions home.';
  }
  history.pushState({...history.state, wizardSubscriptions: 'guard'}, '');
});
setInterval(() => { if (!document.hidden && !$('manage').open) refresh(); }, 60000);
// The owner may have flipped the page's switch (Try new features, the Tracker) while it was in the background.
addEventListener('visibilitychange', () => { if (!document.hidden && !$('manage').open) refresh(); });

refresh();
const saved = sessionStorage.getItem('account-operation');
if (saved && /^[A-Za-z0-9_-]{20,64}$/.test(saved)) {
  busy = true; $('add').disabled = true; active = {id: saved};
  $('dlg-title').textContent = 'Signing in'; $('dlg-text').textContent = '';
  showButtons({cancel: true, cancelLabel: 'Cancel'}); openSheet($('manage')); poll();
}
