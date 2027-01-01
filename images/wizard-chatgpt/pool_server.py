"""Provider UI and narrow authenticated proxy to the Hermes lifecycle broker."""
import re
import base64
import hashlib
import hmac
import json
import math
import os
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from pool_client import Hermes, BridgeError, REASONS, alongside, agent_address, adopt_as_agent_default, CHATGPT_PROVIDER
import server as owner
import switches

PROVIDER = os.environ.get('WIZARD_POOL_PROVIDER', 'chatgpt')
assert PROVIDER in ('chatgpt', 'claude')
PREFIX = 'WIZARD_' + PROVIDER.upper()
ROOT = Path(__file__).parent / 'pool-static'
PASSWORD = os.environ.get(PREFIX + '_PASSWORD', '')
QUIET = 'quiet-accounts'   # the quieter accounts page (claude-connection#46)
LEGACY_PREFIX = '/claude-code'
LEGACY = None
LEGACY_RENEW = None
usage = None  # Claude only: the sign-in end date reader (images/wizard-claude/usage.py)
# ChatGPT only: the app-held sign-in of ChatGPT 0.3.0 and its private gateway (chatgpt-connection#22). A box that ran
# 0.3.0 keeps that sign-in (APP_DATA_DIR/connection.json, renewed only by this app) as its first account row, its
# page under /chatgpt-login/ and the box-only /v1/ gateway Hermes reaches through HERMES_CODEX_BASE_URL.
# Off unless the recipe gives the engine APP_DATA_DIR.
app_login = None
APP_LOGIN_PREFIX = '/chatgpt-login'
APP_LOGIN_SOURCE = 'legacy-chatgpt'
APP_LOGIN_LABEL = 'wizard-chatgpt'   # Hermes' pool row holding only the gateway's box-local bearer
APP_LOGIN_TTL = 60
APP_LOGIN_CACHE = {'at': 0.0, 'value': None}
APP_LOGIN_LOCK = threading.Lock()
if PROVIDER == 'chatgpt':
    from app_login import server as app_login
if PROVIDER == 'claude':
    import usage
    import server as claude_owner
    LEGACY = claude_owner.CONNECTION
    LEGACY_RENEW = claude_owner.renew_if_expired
    # Fresh mode: the Claude Code sign-in on this page is the agent's model; give the agent it when it has none.
    claude_owner.State.after_sign_in = lambda: adopt_as_agent_default(PROVIDER)


def is_mirror(row):
    """Hermes' pool copy of the host Claude Code login. Current plugins flag it; older plugins (before the
    flag) list it as an unmanaged grant labelled claude_code, which must not count as a second subscription."""
    if row.get('mirror') == 'claude-code':
        return True
    creds = row.get('credentials') or []
    return bool(creds) and all(c.get('managed') is not True and c.get('name') == 'claude_code' for c in creds)


def same_origin(headers):
    """Browser-only request guard used when no page password is set (a Tailscale-only box): the owner's own
    page may change accounts; a cross-site page may not. Non-browser callers on the app network have no
    Origin and still need the custom action header, which a cross-site form cannot send."""
    origin = headers.get('Origin')
    if origin and urlsplit(origin).netloc != headers.get('Host'):
        return False
    return headers.get('Sec-Fetch-Site') in (None, 'same-origin', 'none')


def masked(email):
    """The plugin's display mask for an email (first letter of each part), so the original Claude Code sign-in can be
    matched against an agent row that only carries the masked form."""
    email = str(email or '')
    if '@' not in email:
        return None
    local, domain = email.rsplit('@', 1)
    return (local[:1] + '***@' + domain[:1] + '***') if local and domain else None


def email_hash(email):
    email = str(email or '').strip().lower()
    return hashlib.sha256(email.encode()).hexdigest()[:16] if '@' in email else None


def reports_hashes(result):
    """Whether the agent's plugin reports `emailHash` (Agent Service #196 and later). It says so in `identity`
    (#203); a plugin between those two shows it by hashing at least one row."""
    return bool((result.get('identity') or {}).get('emailHash')) or any(a.get('emailHash') for a in result.get('accounts') or [])


def same_account(row, email, exact=False):
    """Whether an agent pool row is the same Claude account as the original sign-in. Exact when the plugin reports an
    email hash. Only an older plugin, which never reports one (`exact` False), falls back to the masked email, and only
    on an alongside box (where that original sign-in is not what the agent uses). With a current plugin a row without a
    hash is an unattested account: it stays its own row, since `h***@e***` is both heidi@ and hank@."""
    if not email:
        return False
    if row.get('emailHash'):
        return hmac.compare_digest(str(row['emailHash']), email_hash(email) or '')
    if exact:
        return False
    return alongside(PROVIDER) and bool(masked(email)) and row.get('email') == masked(email)


GENERIC_NAME = re.compile(r'^(?:openai-codex|anthropic|claude|chatgpt)-oauth(?:-\d+)?$|^(?:device_code|claude_code)$')


def friendly_names(accounts, brand):
    """Hermes names a sign-in without an email claim `openai-codex-oauth-1`; Home shows the account name whenever the
    email is masked, so it read that label. Such rows become 'ChatGPT', 'ChatGPT 2', ... by position; an owner's own
    nickname is kept."""
    for n, account in enumerate(accounts, 1):
        name = str(account.get('name') or '')
        if not name or GENERIC_NAME.match(name):
            account['name'] = brand if n == 1 else '%s %d' % (brand, n)
    return accounts


def legacy_signin(result):
    """Whether Sign in may fall back to the original Claude Code page. Only where that login is the agent's own (the
    fresh-mode Hermes Agent app shares its volume) and the agent has no account broker. On an alongside box the agent
    is the host Hermes: a login on that page would not reach it, so the page shows why instead."""
    if PROVIDER != 'claude' or alongside(PROVIDER):
        return False
    management = result.get('management') or {}
    if management.get('contract') == 'wizard.account-management/1' and management.get('status') == 'available':
        return False
    return True


def unavailable(error):
    code = getattr(error, 'code', 'unreachable')
    message = REASONS.get(code, REASONS['unreachable'])
    return {'provider': PROVIDER, 'name': 'Claude' if PROVIDER == 'claude' else 'ChatGPT', 'owner': 'hermes',
            'accounts': [], 'inventoryStatus': 'unavailable', 'actions': {'add': False},
            'management': {'status': 'unavailable'}, 'agent': agent_address(PROVIDER),
            'error': {'code': code, 'message': message}}


def app_login_on():
    return app_login is not None and app_login.enabled()


def app_login_state(fresh=False):
    """The 0.3.0 app-held sign-in: {status, plan, usage, models, error}, or None when there is none. Plan, usage and
    models are read at most once a minute (each reading is a ChatGPT call with that sign-in)."""
    if not app_login_on():
        return None
    try:
        stored = app_login.owner().stored()
    except Exception:
        return {'status': 'error', 'plan': None, 'usage': None, 'models': [],
                'error': {'code': 'provider_error', 'message': 'The saved ChatGPT sign-in is unreadable.'}}
    if not stored or stored.get('status') in (None, 'not_connected'):
        return None
    with APP_LOGIN_LOCK:
        cached = APP_LOGIN_CACHE['value']
        if not fresh and cached is not None and time.monotonic() - APP_LOGIN_CACHE['at'] < APP_LOGIN_TTL \
                and cached.get('stored') == stored.get('status'):
            return cached
    value = app_login.connection()
    value = {'stored': stored.get('status'), 'status': value.get('status'), 'plan': value.get('plan'),
             'usage': value.get('usage'), 'models': value.get('models') or [], 'error': value.get('error'),
             'chatIntegration': value.get('chatIntegration')}
    with APP_LOGIN_LOCK:
        APP_LOGIN_CACHE.update(at=time.monotonic(), value=value)
    return value


def is_gateway_row(row):
    """Hermes' pool row that holds only the app gateway's box-local bearer (never a ChatGPT login of its own)."""
    creds = row.get('credentials') or []
    return bool(creds) and all(c.get('managed') is not True and c.get('name') == APP_LOGIN_LABEL for c in creds)


def with_app_login(result):
    """ChatGPT: the 0.3.0 app-held sign-in is the first account row; Hermes' gateway-bearer row folds into it."""
    if PROVIDER != 'chatgpt' or not isinstance(result.get('accounts'), list):
        return result
    try:
        state = app_login_state()
    except Exception:
        state = {'status': 'error', 'plan': None, 'usage': None, 'models': [],
                 'error': {'code': 'provider_error', 'message': 'The ChatGPT sign-in could not be read.'}}
    if state is None:
        return result
    gateway = [a for a in result['accounts'] if is_gateway_row(a)]
    result['accounts'] = [a for a in result['accounts'] if not is_gateway_row(a)]
    result['accounts'].insert(0, {
        'id': APP_LOGIN_SOURCE, 'name': 'ChatGPT', 'source': APP_LOGIN_SOURCE, 'email': None,
        'plan': state.get('plan'), 'status': state.get('status'), 'usage': state.get('usage'),
        'error': state.get('error'), 'credentials': [c for g in gateway for c in g.get('credentials') or []],
        'priority': min((g['priority'] for g in gateway if isinstance(g.get('priority'), int)), default=None),
        'preferred': any(g.get('preferred') is True for g in gateway),
        'actions': {'reconnect': False, 'remove': False, 'prefer': False}})
    result['accountCount'] = len(result['accounts'])
    result['appLogin'] = {'status': state.get('status'), 'page': APP_LOGIN_PREFIX.lstrip('/') + '/',
                          'chatIntegration': state.get('chatIntegration')}
    return result


def fold_same_email(accounts):
    """Claude only: agent rows with the same exact email hash are one account. An older agent plugin lists every
    grant as its own row, so a second sign-in to an already-added account (a browser still signed in to it) showed
    up as a duplicate row. ChatGPT never folds by email: one email can own several workspaces with separate quota."""
    if PROVIDER != 'claude':
        return accounts
    groups, order = {}, []
    for a in accounts:
        h = a.get('emailHash')
        if not h or is_mirror(a):
            order.append([a])
        elif h in groups:
            groups[h].append(a)
        else:
            groups[h] = [a]
            order.append(groups[h])
    big = 1 << 30
    rank = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else big
    out = []
    for rows in order:
        if len(rows) == 1:
            out.append(rows[0])
            continue
        lead = sorted(rows, key=lambda a: (a.get('status') not in ('ready', 'connected'), not a.get('usage'), rank(a.get('priority'))))[0]
        merged = dict(lead)
        merged['credentials'] = sorted((c for a in rows for c in a.get('credentials') or []),
                                       key=lambda c: (c.get('managed') is not True, rank(c.get('priority'))))
        merged['credentialCount'] = len(merged['credentials'])
        ranks = [a['priority'] for a in rows if rank(a.get('priority')) < big]
        merged['priority'] = min(ranks) if ranks else None
        merged['preferred'] = any(a.get('preferred') is True for a in rows)
        merged['actions'] = {k: any((a.get('actions') or {}).get(k) is True for a in rows)
                             for a2 in rows for k in (a2.get('actions') or {})}
        out.append(merged)
    return out


def with_legacy(result):
    result['alongside'] = alongside(PROVIDER)
    if isinstance(result.get('accounts'), list):
        result['accounts'] = fold_same_email(result['accounts'])
    if LEGACY is not None:
        try:
            old = LEGACY.read()
            if LEGACY_RENEW is not None:
                old = LEGACY_RENEW(old, reader=LEGACY)
            if os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'):
                old = {k: v for k, v in old.items() if not k.startswith('signin_')}
                old = {**old, 'status': 'connected', 'error': None}
            if old.get('signin_expires_at'):
                # When the original sign-in itself ends (its fixed date, about four weeks after Connect; a year for a
                # one-year sign-in, claude-connection#27, which warns from 14 days).
                result['signin'] = {'expiresAt': old['signin_expires_at'], 'daysLeft': old.get('signin_days_left'),
                                    'warnDays': old.get('signin_warn_days') or usage.SIGNIN_WARN_DAYS}
                if old.get('signin_kind'):
                    result['signin']['kind'] = old['signin_kind']
            duplicate = False
            if old.get('status') != 'not_connected':
                # Hermes mirrors this same Claude Code login into its pool; show one row, not two.
                mirrors = [a for a in result['accounts'] if is_mirror(a)]
                result['accounts'] = [a for a in result['accounts'] if not is_mirror(a)]
                # The same account signed in to the agent too (for example with `hermes auth add anthropic`): the
                # agent's row is the one it uses, so it stands for both instead of a second row with the same email.
                exact = reports_hashes(result)
                duplicate = any(same_account(a, old.get('account'), exact) for a in result['accounts'])
                for a in result['accounts']:
                    # Same account proven by the exact email hash: show the email this page already knows from the
                    # original login instead of the agent's mask (a title like m*** said nothing).
                    if exact and a.get('emailHash') and same_account(a, old.get('account'), True) and '*' in str(a.get('email') or '*'):
                        a['email'] = old.get('account')
            if old.get('status') != 'not_connected' and not duplicate:
                # The original sign-in is the first account; added subscriptions follow it.
                result['accounts'].insert(0, {'id': 'legacy-claude-code', 'name': old.get('account') or 'Claude',
                    'source': 'legacy-claude-code', 'email': old.get('account'), 'plan': old.get('plan'),
                    'status': old['status'], 'usage': old.get('usage'), 'error': old.get('error'),
                    'signinExpiresAt': old.get('signin_expires_at'), 'signinDaysLeft': old.get('signin_days_left'),
                    **({'signinKind': old['signin_kind']} if old.get('signin_kind') else {}),
                    'credentials': [c for m in mirrors for c in m.get('credentials') or []],
                    # Its Hermes mirror carries the agent's try-first order; reordering never touches the login.
                    'priority': min((m['priority'] for m in mirrors if isinstance(m.get('priority'), int)), default=None),
                    'preferred': any(m.get('preferred') is True for m in mirrors),
                    'actions': {'reconnect': False, 'remove': False,
                                'prefer': any((m.get('actions') or {}).get('prefer') is True for m in mirrors)}})
            result['legacyStatus'] = old.get('status', 'unknown')
            if duplicate:
                result['legacyStatus'] = 'same-as-agent'
        except Exception:
            result['legacyStatus'] = 'unavailable'
        result['accountCount'] = len(result['accounts'])
    result['legacySignin'] = legacy_signin(result)
    return with_app_login(result)

ADDRESS = re.compile(r'[^@\s*]{1,64}@[^@\s*]{1,120}')


def addressed(result, owner):
    """Account emails as each reader may see them (claude-connection#38). The agent's plugin masks `email`
    (m***@g***) and adds the attested full `emailAddress`. The owner's own page (`owner`, /api/accounts) shows that
    address, since three Gmail rows that all read like m***@g*** can't be told apart; every other reader
    (/api/connection: Home, other apps, the MCP tool) keeps only the masked email and the hash."""
    for account in result.get('accounts') or []:
        if not isinstance(account, dict):
            continue
        address = account.pop('emailAddress', None)
        if owner and isinstance(address, str) and ADDRESS.fullmatch(address.strip()):
            account['email'] = address.strip()
    return result


def connection(result):
    """An inventory row is not evidence of a usable subscription."""
    rows = result['accounts']
    selected = next((row for status in ('connected', 'ready', 'renewing', 'expired', 'cooldown', 'exhausted', 'error', 'not_connected')
                     for row in rows if row.get('status') == status), {})
    status = selected.get('status', 'error' if rows or result.get('inventoryStatus') == 'unavailable' else 'not_connected')
    if status == 'ready':
        status = 'connected'
    error = selected.get('error') or result.get('error')
    if status in ('cooldown', 'exhausted'):
        status = 'error'
        error = {'code': 'limit', 'message': 'Subscription limit reached; wait for its reset.'}
    elif status == 'error' and not isinstance(error, dict):
        error = {'code': 'provider_error', 'message': 'Subscription state is unavailable.'}
    elif status == 'expired' and not isinstance(error, dict):
        error = {'code': 'expired', 'message': 'Subscription sign-in expired; reconnect it in the app.'}
    if isinstance(rows, list):
        rows = friendly_names([dict(a) for a in rows], 'Claude' if PROVIDER == 'claude' else 'ChatGPT')
        result = {**result, 'accounts': rows}
    answer = {**result, 'contract': 'wizard.ai-connection/2', 'status': status,
              'plan': selected.get('plan'), 'usage': selected.get('usage'),
              'account': selected.get('email') or selected.get('account'), 'error': error}
    if result.get('signin'):
        # The original Claude Code sign-in's own end date, for Resources and other apps.
        answer['signin_expires_at'] = result['signin'].get('expiresAt')
        answer['signin_days_left'] = result['signin'].get('daysLeft')
        if result['signin'].get('kind'):
            answer['signin_kind'] = result['signin']['kind']
    ended = selected.get('source') == 'legacy-claude-code' and (selected.get('error') or {}).get('code') == 'signin_ended'
    # The app-held ChatGPT sign-in works without the agent's dashboard (it is this app's own login).
    held = selected.get('source') == APP_LOGIN_SOURCE and selected.get('status') in ('connected', 'ready')
    if result.get('inventoryStatus') == 'unavailable' and not ended and not held and not (rows and selected.get('status') in ('connected', 'ready') and not result.get('alongside')):
        # The agent could not be asked. An empty list here would read as "signed out" on Home; say the agent is
        # unreachable instead, so Home keeps its last reading and shows why. An original sign-in past its end date is
        # known to be ended whatever the agent says, so it stays `expired`.
        answer.pop('accounts', None)
        answer['accountCount'] = None
        answer.update(status='error', plan=None, usage=None, account=None,
                      error={'code': 'unreachable', 'message': (result.get('error') or {}).get('message') or REASONS['unreachable']})
    try:
        answer['models'] = owner.inference.models(owner.Hermes) if PROVIDER == 'chatgpt' else owner.inference.models()
    except (owner.inference.Fault, getattr(owner, 'HermesError', owner.inference.Fault)) as error:
        answer['models'] = []
        answer['models_error'] = {'code': error.code, 'message': str(error)}
    if not answer['models'] and held:
        # The agent could not list models; the app-held sign-in's own catalogue is what its gateway serves.
        # A copy: the sign-in's catalogue is cached for a minute, and adding to it in place grew it on every call
        # until the Router refused the repeated ids (wizard-thai#4).
        answer['models'] = list((app_login_state() or {}).get('models') or [])
        if answer['models']:
            answer.pop('models_error', None)
            # Its realtime voice models too: /api/realtime/calls opens them with that sign-in (wizard-thai#4).
            listed = {m.get('id') for m in answer['models'] if isinstance(m, dict)}
            answer['models'] += [dict(m, abilities=list(m['abilities'])) for m in getattr(owner.inference, 'REALTIME_MODELS', ())
                                 if m['id'] not in listed]
    return answer


# ---------- automatic order: the Claude account that resets soonest is used first ----------
# Quota that is not used before its weekly reset is lost, so the agent should spend the account whose all-models
# weekly meter resets soonest first, while it still has room. Accounts stopped by a full shared meter (session or
# all-models weekly) go last. Reordering uses only the agent's own `prefer` action (stock `hermes auth priority`),
# runs only when the order really changes, and does nothing on missing or stale usage. Off: WIZARD_CLAUDE_AUTO_ORDER=0.
AUTO_ORDER = PROVIDER == 'claude' and os.environ.get('WIZARD_CLAUDE_AUTO_ORDER', '1').strip().lower() not in ('0', 'off', 'false', 'no')
AUTO_FRESH = 900          # usage older than this (seconds) is stale: change nothing
AUTO_MIN_GAP = 60         # at most one reorder attempt a minute
AUTO_EVERY = 600          # background check interval (seconds), sooner right after a reset
AUTO_STATE = {'lastRun': 0.0, 'changedAt': None, 'lastChange': None}
AUTO_LOCK = threading.Lock()
OK_STATES = ('ready', 'connected', 'ok')


def _epoch(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        when = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        return None
    return when.timestamp()


def _meter_kind(limit):
    """'session' / 'weekly' for the shared meters that stop a whole account; None for model-scoped ones."""
    lid = str(limit.get('id') or '')
    if lid.startswith('session:') or lid == 'five_hour':
        return 'session'
    if lid.startswith('weekly_all:') or lid == 'seven_day':
        return 'weekly'
    return None


def _used(limit):
    used = limit.get('usedPercent')
    if isinstance(used, (int, float)) and not isinstance(used, bool) and math.isfinite(used):
        return used
    left = limit.get('remainingPercent')
    if isinstance(left, (int, float)) and not isinstance(left, bool) and math.isfinite(left):
        return 100 - left
    return None


def order_plan(result, now=None):
    """Pure decision over an /api/accounts result (after with_legacy). Never changes anything.

    Returns {status, order (row ids, wanted order), wanted, needsSignIn, moves (credential ids to `prefer`, in this
    order), reason}. status: 'ok' (nothing to do), 'reorder', 'blocked' (the soonest account can't lead through the
    agent: a seeded Claude Code login) or 'waiting' (missing/stale usage, unavailable inventory)."""
    now = time.time() if now is None else now
    base = {'enabled': AUTO_ORDER, 'rule': 'soonest-reset-first', 'order': [], 'wanted': None, 'needsSignIn': False, 'moves': []}
    management = result.get('management') or {}
    if result.get('inventoryStatus') == 'unavailable' or management.get('contract') != 'wizard.account-management/1' \
            or management.get('status') != 'available':
        return {**base, 'status': 'waiting', 'reason': 'agent-unavailable'}
    rows = [a for a in result.get('accounts') or [] if a.get('credentials')]
    if len(rows) < 2:
        return {**base, 'status': 'ok', 'reason': 'single-account'}
    big = float('inf')
    facts = []
    for a in rows:
        prio = a.get('priority') if isinstance(a.get('priority'), int) and not isinstance(a.get('priority'), bool) else 1 << 30
        if a.get('status') not in OK_STATES:
            facts.append((2, big, prio, a))      # signed out / broken: last, never decides the leader
            continue
        usage = a.get('usage') or {}
        limits = [l for l in usage.get('limits') or [] if isinstance(l, dict)]
        fetched = _epoch(usage.get('fetchedAt'))
        if not limits or fetched is None or now - fetched > AUTO_FRESH:
            return {**base, 'status': 'waiting', 'reason': 'usage-missing-or-stale'}
        shared = [(l, _meter_kind(l), _epoch(l.get('resetsAt')), _used(l)) for l in limits if _meter_kind(l)]
        if not shared or any(used is None for _, _, _, used in shared):
            return {**base, 'status': 'waiting', 'reason': 'usage-missing-or-stale'}
        if any(reset is not None and reset <= now - 120 for _, _, reset, _ in shared):
            return {**base, 'status': 'waiting', 'reason': 'usage-missing-or-stale'}   # a reset passed: wait for a fresh reading
        full = [reset for _, _, reset, used in shared if used >= 100 and (reset is None or reset > now)]
        if full:
            back = max((r for r in full if r is not None), default=big) if None not in full else big
            facts.append((1, back // 60, prio, a))
            continue
        weekly = [reset for _, kind, reset, used in shared if kind == 'weekly' and reset is not None and reset > now]
        binding = [reset for _, _, reset, used in shared if used < 100 and reset is not None and reset > now]
        key = min(weekly) if weekly else (min(binding) if binding else big)
        facts.append((0, key // 60, prio, a))   # whole minutes: reset times jitter by milliseconds between reads
    facts.sort(key=lambda f: (f[0], f[1], f[2]))
    order = [f[3] for f in facts]
    wanted = order[0]
    leadable = [a for a in order if (a.get('actions') or {}).get('prefer') is True]
    current = sorted(leadable, key=lambda a: a['priority'] if isinstance(a.get('priority'), int) else 1 << 30)
    # Fewest `prefer` calls: keep the longest tail of the wanted order that already runs in the agent's order, then
    # move the others to the front from last to first (each `prefer` puts one sign-in at priority 0).
    pos = {a['id']: i for i, a in enumerate(current)}
    t = len(leadable) - 1
    while t > 0 and pos[leadable[t - 1]['id']] < pos[leadable[t]['id']]:
        t -= 1
    moves = [leadable[i]['credentials'][0]['id'] for i in range(t - 1, -1, -1)] if t > 0 else []
    needs = (wanted.get('actions') or {}).get('prefer') is not True and wanted.get('preferred') is not True
    status = 'reorder' if moves else ('blocked' if needs else 'ok')
    return {**base, 'status': status, 'order': [a['id'] for a in order], 'wanted': wanted['id'], 'needsSignIn': needs,
            'moves': moves, 'reason': 'seeded-login-cannot-lead' if needs else None}


def _log(text):
    print('auto-order: ' + text, flush=True)


def _prefer(credential):
    """One stock `hermes auth priority <id> 0` through the agent's broker; waits for it to finish."""
    job = Hermes.request(PROVIDER, '/operations', {'action': 'prefer', 'target': credential, 'label': '', 'confirmed': True})
    deadline = time.time() + 45
    while job.get('status') not in ('succeeded', 'failed', 'cancelled', 'expired', 'needs_review') and time.time() < deadline:
        time.sleep(1)
        job = Hermes.request(PROVIDER, '/operations/' + str(job.get('id')))
    return job.get('status')


def auto_order(result=None, force=False):
    """Apply order_plan once. Single-flight, rate-limited, fail-safe (any error changes nothing more)."""
    if not AUTO_ORDER or not AUTO_LOCK.acquire(blocking=False):
        return None
    try:
        if not force and time.monotonic() - AUTO_STATE['lastRun'] < AUTO_MIN_GAP:
            return None
        AUTO_STATE['lastRun'] = time.monotonic()
        if result is None:
            result = with_legacy(Hermes.accounts(PROVIDER))
        plan = order_plan(result)
        if plan['status'] != 'reorder':
            return plan
        names = {a['id']: (a.get('name') or a['id']) for a in result.get('accounts') or []}
        before = [a['id'] for a in sorted(result.get('accounts') or [], key=lambda a: a['priority'] if isinstance(a.get('priority'), int) else 1 << 30)]
        for credential in plan['moves']:
            status = _prefer(credential)
            if status != 'succeeded':
                _log('stopped: prefer %s -> %s' % (credential, status))
                return plan
        change = {'at': datetime.now().astimezone().isoformat(timespec='seconds'), 'from': before, 'to': plan['order'],
                  'moved': plan['moves'], 'blocked': plan['wanted'] if plan['needsSignIn'] else None}
        AUTO_STATE.update(changedAt=change['at'], lastChange=change)
        _log('order %s -> %s (moved %s)%s' % (' > '.join(names.get(i, i) for i in before), ' > '.join(names.get(i, i) for i in plan['order']),
             ', '.join(plan['moves']), ('; %s resets soonest but needs one agent sign-in to lead' % names.get(plan['wanted'])) if plan['needsSignIn'] else ''))
        return plan
    except BridgeError as error:
        _log('skipped: agent busy or unavailable (%s %s)' % (getattr(error, 'status', ''), getattr(error, 'code', 'error')))
    except Exception as error:
        _log('skipped: %s' % type(error).__name__)
    finally:
        AUTO_LOCK.release()
    return None


def auto_order_view(result):
    """Secret-free summary for the page: whether the order is automatic and who should lead."""
    plan = order_plan(result)
    return {'enabled': AUTO_ORDER, 'rule': 'soonest-reset-first', 'status': plan['status'], 'wanted': plan['wanted'],
            'needsSignIn': plan['needsSignIn'] and plan['status'] in ('blocked', 'reorder'), 'order': plan['order'],
            'changedAt': AUTO_STATE['changedAt']}


def _next_wait(result, now=None):
    now = time.time() if now is None else now
    resets = [_epoch(l.get('resetsAt')) for a in result.get('accounts') or [] for l in ((a.get('usage') or {}).get('limits') or [])
              if isinstance(l, dict) and _meter_kind(l)]
    soon = [r - now + 90 for r in resets if r is not None and r > now]
    return max(60, min([AUTO_EVERY] + soon))


def auto_order_loop():
    """Background check: every AUTO_EVERY seconds and ~90 s after the next shared reset."""
    time.sleep(30)
    while True:
        wait = AUTO_EVERY
        try:
            result = with_legacy(Hermes.accounts(PROVIDER))
            auto_order(result, force=True)
            wait = _next_wait(result)
        except Exception as error:
            _log('check failed: %s' % type(error).__name__)
        time.sleep(wait)


# ---------- Use first for the original Claude Code login: one tap, sign-in included ----------
# The seeded Claude Code login can only lead once it is signed in to the agent too. Its Use first therefore runs the
# normal add flow and then puts the new grant first. The intent to do that second step lives here, keyed to the add
# operation, and a background watcher finishes it, so a page reload, a closed sheet or the app being reopened after
# signing in never makes the owner tap Use first again. Only the exact same account (email hash) is put first.
USE_FIRST = {}                  # add operation id -> record (secret-free: ids, hashes, states)
USE_FIRST_LOCK = threading.Lock()
USE_FIRST_ACTIVE = ('signing-in', 'checking', 'preferring')
USE_FIRST_LIMIT = 1200          # seconds an intent may wait for its sign-in (the agent's job expires sooner)
USE_FIRST_KEEP = 600            # seconds a finished result stays readable for a page that comes back
USE_FIRST_POLL = 2.0


def _use_first_view(record):
    if not record:
        return None
    return {k: record.get(k) for k in ('operation', 'account', 'email', 'state', 'credential', 'signedInAs', 'kept', 'startedAt', 'endedAt')}


def use_first_for(operation):
    with USE_FIRST_LOCK:
        return _use_first_view(USE_FIRST.get(operation))


def use_first_latest(now=None):
    """The newest intent still worth showing: running, or finished within USE_FIRST_KEEP."""
    now = time.time() if now is None else now
    with USE_FIRST_LOCK:
        for op in [k for k, r in USE_FIRST.items() if r.get('endedAt') and now - r['endedAt'] > USE_FIRST_KEEP]:
            USE_FIRST.pop(op, None)
        live = sorted(USE_FIRST.values(), key=lambda r: r['startedAt'], reverse=True)
        return _use_first_view(live[0]) if live else None


def _use_first_set(operation, **change):
    with USE_FIRST_LOCK:
        record = USE_FIRST.get(operation)
        if record is None:
            return {'state': change.get('state')}
        record.update(change)
        if change.get('state') and change['state'] not in USE_FIRST_ACTIVE:
            record['endedAt'] = time.time()
            print('use-first: %s %s' % (operation[:8], change['state']), flush=True)
        return dict(record)


def use_first_resolve(operation, job, accounts=None, sleep=time.sleep):
    """Decide and finish one intent after its add job ended. Returns the final state."""
    with USE_FIRST_LOCK:
        record = dict(USE_FIRST.get(operation) or {})
    if not record or record.get('state') not in USE_FIRST_ACTIVE:
        return record.get('state')
    status = job.get('status')
    if status != 'succeeded':
        return _use_first_set(operation, state={'cancelled': 'cancelled', 'expired': 'expired'}.get(status, 'failed'))['state']
    _use_first_set(operation, state='checking')
    ids = [c for c in job.get('credentialIds') or [] if isinstance(c, str)]
    reader = accounts or (lambda: with_legacy(Hermes.accounts(PROVIDER)))
    find = lambda result, cid: next((a for a in result.get('accounts') or [] if any(c.get('id') == cid for c in a.get('credentials') or [])), None)
    if job.get('duplicateOf'):
        # The browser was signed in to an account the agent already has (the agent removed the extra sign-in again
        # when the older one still renews). Change no order.
        try:
            other = find(reader(), job['duplicateOf'])
        except Exception:
            other = None
        return _use_first_set(operation, state='wrong-account', signedInAs=(other or {}).get('id'), kept=False)['state']
    if not ids:
        return _use_first_set(operation, state='failed')['state']
    row, result = None, {}
    for attempt in range(4):
        try:
            result = reader()
            row = find(result, ids[0])
        except Exception:
            row = None
        if row:
            break
        sleep(USE_FIRST_POLL)
    if not row:
        return _use_first_set(operation, state='failed', credential=ids[0])['state']
    target = record.get('emailHash') or ''
    if row.get('emailHash'):
        same = bool(target) and hmac.compare_digest(str(row['emailHash']), target)
    else:
        # An older plugin without email hashes: the original row folds away only when it is the same account.
        same = not reports_hashes(result) and not any(a.get('source') == 'legacy-claude-code' for a in result.get('accounts') or [])
    if not same:
        return _use_first_set(operation, state='wrong-account', signedInAs=row.get('id'), kept=True, credential=ids[0])['state']
    if row.get('preferred') is True and row.get('priority') == 0 and (row.get('credentials') or [{}])[0].get('id') == ids[0]:
        return _use_first_set(operation, state='done', credential=ids[0])['state']
    _use_first_set(operation, state='preferring', credential=ids[0])
    outcome = 'failed'
    for attempt in range(3):
        try:
            outcome = _prefer(ids[0])
            break
        except BridgeError as error:
            if error.status != 409:      # another account change is running (an automatic reorder): wait and retry
                break
            sleep(USE_FIRST_POLL * 2)
        except Exception:
            break
    return _use_first_set(operation, state='done' if outcome == 'succeeded' else 'failed', credential=ids[0])['state']


def use_first_watch(operation, sleep=time.sleep, clock=time.time):
    """Follows the add job without the page and finishes Use first. Never raises."""
    try:
        misses = 0
        while True:
            with USE_FIRST_LOCK:
                record = USE_FIRST.get(operation) or {}
            if record.get('state') != 'signing-in':
                return
            if clock() - record.get('startedAt', 0) >= USE_FIRST_LIMIT:
                break
            try:
                job = Hermes.request(PROVIDER, '/operations/' + operation)
                misses = 0
            except BridgeError as error:
                if error.status == 404:
                    _use_first_set(operation, state='expired')
                    return
                job, misses = None, misses + 1
            except Exception:
                job, misses = None, misses + 1
            if job and job.get('status') in ('succeeded', 'failed', 'cancelled', 'expired', 'needs_review'):
                use_first_resolve(operation, job, sleep=sleep)
                return
            sleep(USE_FIRST_POLL if misses < 3 else USE_FIRST_POLL * 5)
        _use_first_set(operation, state='expired')
    except Exception as error:
        print('use-first: watcher stopped: %s' % type(error).__name__, flush=True)
        try:
            _use_first_set(operation, state='failed')
        except Exception:
            pass


def use_first_begin(account):
    """Checks a Use first sign-in for the original login may start; returns (email hash, email) or raises ValueError.
    The email is the one the page already shows on that row."""
    if PROVIDER != 'claude' or LEGACY is None or account != 'legacy-claude-code':
        raise ValueError('unsupported')
    old = LEGACY.read()
    target = email_hash(old.get('account'))
    if old.get('status') == 'not_connected' or not target:
        raise ValueError('unsupported')
    return target, str(old.get('account'))


def one_year_inbox(signin, now):
    """A one-year sign-in (claude-connection#27) warns twice: 14 days ahead (once) and 3 days ahead (a new item, then
    back at most once a day), each opening its one-tap Reconnect. Ended: the same item as a four-week sign-in."""
    ends = _epoch(signin['signin_expires_at'])
    first, last = usage.ONE_YEAR_WARN_DAYS[0], usage.ONE_YEAR_WARN_DAYS[-1]
    if signin['signin_ended'] or signin['signin_days_left'] > first:
        return None
    date = datetime.fromtimestamp(ends, timezone.utc).strftime('%-d %b %Y')
    left = ends - now
    when = ('in %d days' % signin['signin_days_left'] if left >= 2 * 86400 else
            'in 1 day' if left >= 86400 else 'in 1 hour' if left < 1.5 * 3600 else 'in %d hours' % round(left / 3600))
    text = ('Your one-year Claude sign-in ends on %s; then your agent stops answering with this Claude subscription. '
            'Tap to reconnect Claude for another year.' % date)
    if signin['signin_days_left'] <= last:
        day = now - now % 86400
        stamp, step, priority = int(max(day, ends - (last + 1) * 86400)), last, 4
    else:
        stamp, step, priority = int(ends - (first + 1) * 86400), first, 3
    return {'key': 'claude-signin:%s:%d' % (signin['signin_expires_at'], step), 'title': 'Claude sign-in ends %s' % when,
            'text': text, 'time': stamp, 'priority': priority, 'open': 'claude-code/?connect=1'}


def signin_inbox(now=None):
    """WizardOS inbox feed (`GET /api/inbox`): one item while the original Claude Code sign-in ends within
    SIGNIN_WARN_DAYS days or has ended. Tapping it opens that sign-in's Connect (one-tap Reconnect). Its time is the
    start of the current day, so once archived it comes back at most once a day. Only the end date is read."""
    now = time.time() if now is None else now
    items = []
    if PROVIDER == 'claude' and not os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'):
        signin = usage.read_signin(owner.CLAUDE_DIR, now)
        if signin and signin.get('signin_kind') == usage.ONE_YEAR and not signin['signin_ended']:
            item = one_year_inbox(signin, now)
            return {'inbox': 1, 'items': [item] if item else []}
        if signin and (signin['signin_ended'] or signin['signin_days_left'] <= usage.SIGNIN_WARN_DAYS):
            ends = _epoch(signin['signin_expires_at'])
            day = now - now % 86400
            warn_from = ends - (usage.SIGNIN_WARN_DAYS + 1) * 86400
            date = datetime.fromtimestamp(ends, timezone.utc).strftime('%-d %b %H:%M UTC')
            if signin['signin_ended']:
                title, text = 'Claude sign-in has ended', ('Your agent can no longer use this Claude subscription. '
                                                          'Tap to reconnect Claude (sign in again).')
            else:
                left = ends - now
                when = ('in %d days' % signin['signin_days_left'] if left >= 2 * 86400 else
                        'in 1 day' if left >= 86400 else 'in 1 hour' if left < 1.5 * 3600 else 'in %d hours' % round(left / 3600))
                title = 'Claude sign-in ends %s' % when
                text = 'On %s your agent stops answering with this Claude subscription. Tap to reconnect Claude now.' % date
            items.append({'key': 'claude-signin:' + signin['signin_expires_at'], 'title': title, 'text': text,
                          'time': int(max(day, warn_from)), 'priority': 4, 'open': 'claude-code/?connect=1'})
    return {'inbox': 1, 'items': items}


class Handler(*((app_login.GatewayMixin,) if app_login is not None else ()), owner.Handler):
    def setup(self):
        super().setup()
        self.connection.settimeout(60)

    def log_message(self, *args):
        pass

    def send(self, status, data, ctype='application/json', headers=None):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        self.send_response(status)
        for k, v in (headers or {}).items():   # the gateway's Retry-After / image request id
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        origins = ["'self'"]
        for origin in os.environ.get('WIZARD_TRUSTED_ORIGINS', '').split(','):
            origin = origin.strip().rstrip('/')
            parsed = urlsplit(origin)
            if parsed.scheme in ('http', 'https') and parsed.netloc and not parsed.path and not parsed.query and not parsed.fragment and not parsed.username:
                origins.append(origin)
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors " + ' '.join(origins) + "; base-uri 'none'; form-action 'none'")
        if origins == ["'self'"]:
            self.send_header('X-Frame-Options', 'SAMEORIGIN')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def authorized(self, path=None):
        if urlsplit(self.path).path == '/api/connection' and self.headers.get('X-Wizard-Grant'):
            return super().authorized('/api/connection')
        if not PASSWORD:
            return True
        try:
            scheme, value = self.headers.get('Authorization', '').split(' ', 1)
            given = base64.b64decode(value).decode().partition(':')[2]
            if scheme == 'Basic' and hmac.compare_digest(given.encode(), PASSWORD.encode()):
                return True
        except (ValueError, UnicodeError):
            pass
        self.send_response(401)
        self.send_header('WWW-Authenticate', 'Basic realm="Subscriptions"')
        self.send_header('Content-Length', '0')
        self.end_headers()
        return False

    def legacy(self, method):
        """The original Claude Code sign-in page (Connect, code, Test, Sign out) under claude-code/: the login
        the host agent's Claude Code provider uses. Kept so that login can always be renewed from this app."""
        if PROVIDER != 'claude':
            return self.send(404, {'error': 'not found'})
        path = urlsplit(self.path).path
        if path == LEGACY_PREFIX:
            self.send_response(308)
            self.send_header('Location', 'claude-code/')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        rest = self.path[len(LEGACY_PREFIX):] or '/'
        self.path = rest
        return method(self)

    def app_login_page(self, method):
        """The 0.3.0 ChatGPT sign-in page (Connect, Test, Disconnect) under chatgpt-login/: the app-held login the
        private gateway uses. Its own routes only; the router's /api/infer stays this app's main one."""
        if not app_login_on():
            return self.send(404, {'error': 'not found'})
        path = urlsplit(self.path).path
        if path == APP_LOGIN_PREFIX:
            self.send_response(308)
            self.send_header('Location', 'chatgpt-login/')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        rest = self.path[len(APP_LOGIN_PREFIX):] or '/'
        if urlsplit(rest).path.startswith(('/v1/', '/api/infer')):
            return self.send(404, {'error': 'not found'})
        self.path = rest
        try:
            return method(self)
        finally:
            with APP_LOGIN_LOCK:
                APP_LOGIN_CACHE.update(at=0.0, value=None)   # a Connect, Test or Disconnect shows at once

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == LEGACY_PREFIX or path.startswith(LEGACY_PREFIX + '/'):
            return self.legacy(owner.Handler.do_GET)
        if app_login is not None and path.startswith('/v1/'):
            if not app_login_on():
                return self.send(404, {'error': 'not found'})
            return self.gateway(path)
        if app_login is not None and (path == APP_LOGIN_PREFIX or path.startswith(APP_LOGIN_PREFIX + '/')):
            return self.app_login_page(app_login.Handler.do_GET)
        if path == '/health':
            return self.send(200, {'status': 'ok', 'version': owner.VERSION})
        if not self.authorized():
            return
        if path == '/.well-known/mcp/server-cards.json':
            card = owner.card(self.headers.get('Host', ''))
            card['x-wizard']['credential_owner'] = 'hermes (legacy Claude Code volume read-only inventory)'
            return self.send(200, card)
        if path == '/SKILL.md':
            return self.send(200, (ROOT.parent / 'SKILL.md').read_bytes(), 'text/markdown; charset=utf-8')
        if re.fullmatch(r'/api/operations/[A-Za-z0-9_-]{20,64}', path):
            if not PASSWORD and not same_origin(self.headers):
                return self.send(403, {'error': 'Cross-site request rejected'})
            try:
                result = Hermes.request(PROVIDER, '/operations/' + path.rsplit('/', 1)[1])
                if PROVIDER == 'chatgpt' and isinstance(result, dict) and result.get('status') == 'succeeded' \
                        and result.get('action') in ('add', 'reconnect'):
                    # Fresh mode: a ChatGPT sign-in becomes the agent's model while it has none (as Claude's does);
                    # a model the owner chose is never changed, and alongside boxes are skipped.
                    result = {**result, 'agentDefault': adopt_as_agent_default(PROVIDER, CHATGPT_PROVIDER)}
                pending = use_first_for(path.rsplit('/', 1)[1]) if isinstance(result, dict) else None
                if pending:
                    result = {**result, 'useFirst': pending}
                return self.send(200, result)
            except BridgeError as error:
                return self.send(error.status, {'error': 'Operation status unavailable; check inventory'})
            except Exception:
                return self.send(503, {'error': 'Operation status unavailable; do not restart the operation'})
        if path == '/api/model-cooldowns':
            if PROVIDER != 'claude':
                return self.send(404, {'error': 'not found'})
            if any(k.lower() in ('tailscale-user-login', 'x-forwarded-for', 'forwarded', 'x-real-ip') or k.lower().startswith('cf-') for k in self.headers):
                return self.send(403, {'error': 'box-only'})
            try:
                evidence = Hermes.request(PROVIDER, '/model-cooldowns')
                if not isinstance(evidence, dict) or evidence.get('contract') != 'wizard.model-cooldowns/1':
                    return self.send(503, {'error': 'Cooldown inventory unavailable'})
                return self.send(200, {'provider': 'claude', 'owner': 'hermes', 'modelCooldowns': evidence})
            except Exception:
                return self.send(503, {'error': 'Cooldown inventory unavailable'})
        if path == '/api/inbox':
            return self.send(200, signin_inbox())
        if path in ('/api/accounts', '/api/connection'):
            if path == '/api/connection' and any(k.lower() in ('tailscale-user-login', 'x-forwarded-for', 'forwarded', 'x-real-ip') or k.lower().startswith('cf-') for k in self.headers):
                return self.send(403, {'error': 'box-only'})
            try:
                result = with_legacy(Hermes.accounts(PROVIDER))
            except BridgeError as error:
                # Existing subscriptions are unchanged; the page says why and offers Retry, never a sign-in that
                # would not reach the agent.
                result = with_legacy(unavailable(error))
            except Exception:
                result = with_legacy(unavailable(BridgeError()))
            if AUTO_ORDER and path == '/api/accounts':
                try:
                    result['autoOrder'] = auto_order_view(result)
                    if result['autoOrder']['status'] == 'reorder':
                        # A fresh usage reading changed who should lead: reorder in the background (rate-limited).
                        threading.Thread(target=auto_order, args=(json.loads(json.dumps(result)),), daemon=True).start()
                except Exception:
                    result.pop('autoOrder', None)
            if PROVIDER == 'claude' and path == '/api/accounts':
                # A Use first sign-in that is running or just ended: a page opened after signing in picks it up.
                result['useFirst'] = use_first_latest()
            if path == '/api/connection':
                result = connection(addressed(result, owner=False))
            else:
                result = addressed(result, owner=True)
                if switches.switch_on(QUIET):
                    result['quietAccounts'] = True
            return self.send(200, result)
        assets = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/app.css': ('app.css', 'text/css; charset=utf-8'), '/boot.js': ('boot.js', 'text/javascript; charset=utf-8'), '/theme-client.js': ('theme-client.js', 'text/javascript; charset=utf-8'), '/wizard-ui.css': ('wizard-ui.css', 'text/css; charset=utf-8'),
                  '/wizard-tokens.css': ('wizard-tokens.css', 'text/css; charset=utf-8'), '/wizard-layout.css': ('wizard-layout.css', 'text/css; charset=utf-8'), '/wizard-sheet.js': ('wizard-sheet.js', 'text/javascript; charset=utf-8'),
                  '/logo-claude.svg': ('logo-claude.svg', 'image/svg+xml'), '/logo-chatgpt.svg': ('logo-chatgpt.svg', 'image/svg+xml')}
        if path in assets:
            name, ctype = assets[path]
            body = (ROOT / name).read_bytes()
            if name == 'index.html' and switches.switch_on(QUIET):
                body = body.replace(b'<html ', b'<html data-quiet ', 1)  # before first paint: the status card never flashes
            return self.send(200, body, ctype)
        return self.send(404, {'error': 'not found'})

    def do_POST(self):
        if urlsplit(self.path).path in ('/api/infer', '/api/realtime/calls'):
            # Preserve main's router grants, isolated providers and SSE contract (realtime: ChatGPT only, wizard-thai#4).
            return owner.Handler.do_POST(self)
        path = urlsplit(self.path).path
        if path.startswith(LEGACY_PREFIX + '/'):
            return self.legacy(owner.Handler.do_POST)
        if app_login is not None and path.startswith('/v1/'):
            if not app_login_on():
                return self.send(404, {'error': 'not found'})
            return self.gateway(path)
        if app_login is not None and path.startswith(APP_LOGIN_PREFIX + '/'):
            return self.app_login_page(app_login.Handler.do_POST)
        if not self.authorized():
            return
        if not PASSWORD and not same_origin(self.headers):
            # No page password (Tailscale-only box, like the original Connect): same-origin browser requests only.
            return self.send(403, {'error': 'Cross-site action rejected'})
        if urlsplit(self.path).path != '/api/operations':
            return self.send(404, {'error': 'not found'})
        if self.headers.get('X-Wizard-Account-Action') != '1' or self.headers.get('Content-Type', '').split(';')[0] != 'application/json' or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            return self.send(403, {'error': 'Cross-site action rejected'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096:
                return self.send(413, {'error': 'Request too large'})
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict) or set(body) - {'action', 'target', 'label', 'confirmed', 'operation', 'code', 'useFirst'}:
                return self.send(400, {'error': 'Invalid request'})
            use_first = body.pop('useFirst', None)
            if use_first is not None and body.get('action') != 'add':
                return self.send(400, {'error': 'Invalid request'})
            inventory = Hermes.accounts(PROVIDER)
            management = inventory.get('management') or {}
            if management.get('contract') != 'wizard.account-management/1' or management.get('status') != 'available':
                return self.send(403, {'error': 'Account changes unavailable; subscriptions are unchanged'})
            action = body.get('action')
            if action == 'add':
                permitted = (inventory.get('actions') or {}).get('add') is True
            elif action in ('reconnect', 'remove'):
                permitted = any((row.get('actions') or {}).get(action) is True and
                    any(c.get('id') == body.get('target') and c.get('managed') is True for c in row.get('credentials', []))
                    for row in inventory.get('accounts', []))
            elif action == 'prefer':
                # Reordering is not destructive: any sign-in the agent lists may be tried first, mirrors included.
                permitted = any((row.get('actions') or {}).get('prefer') is True and
                    any(c.get('id') == body.get('target') for c in row.get('credentials', []))
                    for row in inventory.get('accounts', []))
            else:
                permitted = action in ('submit', 'cancel')
            if not permitted:
                return self.send(403, {'error': 'Account action unsupported'})
            target = None
            if use_first is not None:
                # Use first on the original Claude Code login: allowed only while it is still its own row (no added
                # sign-in of that account yet), which is when the agent cannot put it first by itself.
                try:
                    target, shown = use_first_begin(use_first)
                    rows = with_legacy(json.loads(json.dumps(inventory))).get('accounts') or []
                    if not any(a.get('id') == use_first and (a.get('actions') or {}).get('prefer') is not True for a in rows):
                        raise ValueError('unsupported')
                except ValueError:
                    return self.send(403, {'error': 'Account action unsupported'})
            job = Hermes.request(PROVIDER, '/operations', body)
            if target and isinstance(job, dict) and re.fullmatch(r'[A-Za-z0-9_-]{20,64}', str(job.get('id') or '')):
                with USE_FIRST_LOCK:
                    USE_FIRST[job['id']] = {'operation': job['id'], 'account': use_first, 'email': shown, 'emailHash': target,
                                            'state': 'signing-in', 'startedAt': time.time(), 'endedAt': None,
                                            'credential': None, 'signedInAs': None, 'kept': None}
                print('use-first: %s signing in' % job['id'][:8], flush=True)
                threading.Thread(target=use_first_watch, args=(job['id'],), daemon=True).start()
                job = {**job, 'useFirst': use_first_for(job['id'])}
            elif isinstance(job, dict) and body.get('action') in ('submit', 'cancel'):
                pending = use_first_for(str(body.get('operation') or ''))
                if pending:
                    job = {**job, 'useFirst': pending}
            return self.send(200, job)
        except BridgeError as error:
            if error.status == 409:
                return self.send(409, {'error': 'Another sign-in is running, or the request was refused; refresh first'})
            return self.send(503, {'error': REASONS.get(error.code, REASONS['unreachable']), 'code': error.code})
        except Exception:
            return self.send(503, {'error': 'Operation unavailable; refresh inventory before retrying'})

# The app's feature switches (wizard.app-switches/1, GET/POST /api/switches).
switches.wizard_switches_install(Handler)
switches.forget_dropped()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # A caller that hung up before its answer was written is not an engine fault: no traceback for it.
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)

    def server_bind(self):
        # HTTPServer's reverse-DNS lookup can stall an isolated container startup.
        from socketserver import TCPServer
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


if __name__ == '__main__':
    import signal
    import threading
    http = Server((os.environ.get('WIZARD_POOL_BIND', owner.BIND), int(os.environ.get('WIZARD_POOL_PORT', owner.PORT))), Handler)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=http.shutdown, daemon=True).start())
    if AUTO_ORDER:
        threading.Thread(target=auto_order_loop, daemon=True).start()
    try:
        http.serve_forever()
    finally:
        http.server_close()
        if PROVIDER == 'claude':
            owner.inference.FAST_SPARE.close()
