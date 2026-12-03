"""Authenticated dashboard bridge; provider credentials never leave Hermes."""
import http.cookiejar
import json
import os
import re
import socket
import threading
import time
import urllib.request
import urllib.error
from urllib.parse import urlsplit

DEFAULT_URL = 'http://hermes-agent:9119'

# Why the agent's account broker could not be read. The page shows the line and a Retry; it never offers a sign-in
# that would not reach the agent (see pool_server.legacy_signin).
REASONS = {
    'not_configured': "This app isn't linked to your agent yet. Ask your agent to reconnect it to itself.",
    'unreachable': "Can't reach your agent right now. Retry in a moment; if it keeps failing, ask your agent to "
                   "reconnect this app.",
    'login_rejected': "Your agent didn't accept this app's login. Ask your agent to reconnect this app.",
    'no_broker': "Your agent can't add sign-ins from this app yet.",
}


class BridgeError(RuntimeError):
    def __init__(self, status=503, code='unreachable'):
        super().__init__('Hermes operation unavailable')
        self.status = status if status in (404, 409, 413) else 503
        self.code = code if code in REASONS else 'unreachable'


def agent_url(provider):
    return os.environ.get('WIZARD_' + provider.upper() + '_HERMES_URL', '').strip().rstrip('/') or DEFAULT_URL


def alongside(provider):
    """True when the app drives a Hermes on the host (alongside mode), not the Hermes Agent app."""
    return agent_url(provider) != DEFAULT_URL


def agent_address(provider):
    """host:port of the agent dashboard this app talks to (never credentials), for the error line."""
    try:
        parts = urlsplit(agent_url(provider))
        return (parts.hostname or '') + (':%d' % parts.port if parts.port else '')
    except (TypeError, ValueError):
        return ''


# A box may have no agent dashboard at the address this app was given (no Hermes Agent app, or an alongside box not
# yet re-pointed). Looking that name up can then hang for seconds per call before it fails, so status reads took
# 5-15 s (chatgpt-connection#24). Every dashboard call first asks reachable(): a name lookup plus connect, waited on
# for at most REACH_WAIT. A failed check is remembered for REACH_DOWN seconds and a good one for REACH_UP, and the
# check keeps running in the background, so the page answers at once and finds the dashboard again when it is back.
REACH_WAIT = 0.3
REACH_DOWN = 30
REACH_UP = 15
REACH_TIMEOUT = 5
_REACH = {}
_REACH_LOCK = threading.Lock()


def _reach_probe(key):
    try:
        with socket.create_connection(key, timeout=REACH_TIMEOUT):
            ok = True
    except (OSError, ValueError):
        ok = False
    with _REACH_LOCK:
        _REACH[key] = {'ok': ok, 'at': time.monotonic(), 'probe': None}


def reachable(url):
    """False when the dashboard at `url` is known to be unreachable or can't be reached within REACH_WAIT seconds."""
    try:
        parts = urlsplit(url)
        key = (parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))
    except (TypeError, ValueError):
        return True
    if not key[0]:
        return True
    with _REACH_LOCK:
        entry = _REACH.setdefault(key, {'ok': None, 'at': 0.0, 'probe': None})
        if entry['ok'] is not None and time.monotonic() - entry['at'] < (REACH_UP if entry['ok'] else REACH_DOWN):
            return entry['ok']
        if entry['probe'] is None:
            entry['probe'] = threading.Thread(target=_reach_probe, args=(key,), daemon=True)
            entry['until'] = time.monotonic() + REACH_WAIT   # every caller waits on the same check, at most this long
            entry['probe'].start()
        probe, until = entry['probe'], entry['until']
    probe.join(max(0.0, until - time.monotonic()))
    with _REACH_LOCK:
        entry = _REACH[key]
        return entry['probe'] is None and entry['ok'] is True


class Hermes:
    lock = threading.Lock()
    opener = None

    @classmethod
    def request(cls, provider, suffix='', body=None):
        prefix = 'WIZARD_' + provider.upper()
        origin = agent_url(provider)
        if (cls.opener is not None or os.environ.get(prefix + '_HERMES_PASSWORD', '')) and not reachable(origin):
            raise BridgeError(503, 'unreachable')
        with cls.lock:
            if cls.opener is None:
                password = os.environ.get(prefix + '_HERMES_PASSWORD', '')
                if not password:
                    raise BridgeError(503, 'not_configured')
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                data = json.dumps({'provider': 'basic', 'username': os.environ.get(prefix + '_HERMES_USER', 'hermes'), 'password': password}).encode()
                request = urllib.request.Request(origin + '/auth/password-login', data=data, headers={'Content-Type': 'application/json'}, method='POST')
                try:
                    with opener.open(request, timeout=15) as response:
                        response.read()
                except urllib.error.HTTPError as error:
                    status = error.code
                    error.close()
                    # 401/403: wrong password; 404: something that is not the agent's dashboard answered.
                    raise BridgeError(503, 'login_rejected' if status in (401, 403, 404) else 'unreachable') from None
                except Exception:
                    raise BridgeError(503, 'unreachable') from None
                cls.opener = opener
            try:
                req = urllib.request.Request(origin + '/api/plugins/wizard-os/provider-accounts/' + provider + suffix,
                    data=json.dumps(body).encode() if body is not None else None,
                    headers={'Content-Type': 'application/json', 'X-Wizard-Account-Action': '1'},
                    method='POST' if body is not None else 'GET')
                with cls.opener.open(req, timeout=45) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                cls.opener = None
                status = error.code
                error.close()
                # A 404 on the inventory itself: the agent has no Wizard OS account broker (older plugin or the
                # fresh-mode agent). 401: the dashboard session lapsed; the next call logs in again.
                code = 'no_broker' if status == 404 and not suffix else 'login_rejected' if status in (401, 403) and not suffix else 'unreachable'
                raise BridgeError(status, code) from None
            except Exception:
                cls.opener = None
                # Never automatically retry a start/submit/remove after ambiguity.
                raise BridgeError(503, 'unreachable') from None

    @classmethod
    def accounts(cls, provider):
        result = cls.request(provider)
        if result.get('owner') != 'hermes' or result.get('provider') != provider or not isinstance(result.get('accounts'), list):
            raise BridgeError(503, 'no_broker')
        return result


SUBSCRIPTION_PROVIDER = 'claude-subscription-directsdk-experimental'
# The Hermes provider a ChatGPT sign-in adds (the plugin's account broker runs `hermes auth add openai-codex`).
CHATGPT_PROVIDER = 'openai-codex'


def _opus_version(model_id):
    """'claude-opus-5-5[1m]' -> (5, 5); dated snapshots ('...-20250805') drop the date. None if not Opus."""
    name = model_id.split('[', 1)[0].lower()
    if 'opus' not in name:
        return None
    tail = name.split('opus', 1)[1]
    return tuple(int(part) for part in re.findall(r'\d+', tail) if len(part) < 8)


def newest_opus(options, hermes_provider=SUBSCRIPTION_PROVIDER):
    """The newest Opus in the provider's model list from the dashboard's GET /api/model/options, or '' when the
    list has no Opus. On a tie the long-context ('[1m]') id wins."""
    best, best_key = '', None
    for entry in (options or {}).get('providers') or []:
        if not isinstance(entry, dict) or entry.get('slug') != hermes_provider:
            continue
        for item in entry.get('models') or []:
            model_id = item.get('id') if isinstance(item, dict) else item
            version = _opus_version(model_id) if isinstance(model_id, str) and model_id else None
            if version is None:
                continue
            key = (version, '[1m]' in model_id)
            if best_key is None or key > best_key:
                best, best_key = model_id, key
    return best


# Private first (wizard-os DECISIONS #115, spec/AGENTS.md section 10; switch wizard/private-first-setup, off by
# default). The Agent Service reads the switch (the owner's Look file, or its WIZARD_PRIVATE_FIRST env) and answers on
# the wizard-os plugin of the main Hermes, the standard agent's dashboard this app already signs in to (contract:
# images/PRIVATE_FIRST.md). This app never reads the Look file: no answer (an older plugin's 404, unreachable, any
# other shape) means off, and the sign-in does exactly what it did before. WIZARD_PRIVATE_FIRST=0 in this app's env
# turns it off here without asking.
PRIVATE_FIRST_ROUTE = '/api/plugins/wizard-os/private-first'
PRIVATE_FIRST_SCHEMA = 'wizard.private-first/1'


def private_first_on(call):
    """True only when the Agent Service says private first is on. Never raises."""
    if os.environ.get('WIZARD_PRIVATE_FIRST', '').strip() == '0':
        return False
    try:
        doc = call(PRIVATE_FIRST_ROUTE)
    except Exception:
        return False
    return isinstance(doc, dict) and doc.get('schema') == PRIVATE_FIRST_SCHEMA and doc.get('on') is True


def pick_model(call, hermes_provider):
    """The model a fresh sign-in suggests: the newest Opus the provider lists, else Hermes' recommended default,
    else the first model the picker lists for the signed-in provider. '' when none."""
    # Opus, the strongest model, not Hermes' recommended default (Sonnet): Miguel, 30 Oct 2026, "it looks like
    # it's on Sonnet which is not our default ... Opus is available".
    model = newest_opus(call('/api/model/options'), hermes_provider) \
        or (call('/api/model/recommended-default?provider=' + hermes_provider) or {}).get('model') or ''
    if not model:
        # Hermes recommends a model for some providers only (not openai-codex): then the first model its own
        # model picker lists for the signed-in provider (Hermes' order, best first).
        options = call('/api/model/options') or {}
        row = next((p for p in options.get('providers') or [] if isinstance(p, dict)
                    and p.get('slug') == hermes_provider and p.get('authenticated') is True), {})
        model = next((m for m in row.get('models') or [] if isinstance(m, str) and m), '')
    return model


def model_works(call):
    """True when the agent's current main model can answer: Hermes' model picker (GET /api/model/options) lists its
    provider as signed in and not virtual. A provider name alone is not enough (wizard-ux#1749): a box whose model
    still points at a provider that was never signed in (an earlier ChatGPT default) kept it, so the sign-in the
    owner just made never became the agent's model and Welcome waited forever. Its row is the one Hermes marks
    `is_current` (else the one with its slug). Not listed at all: False (Hermes leaves out providers that are not
    signed in). No model at all: False. Anything that can't be read: True, so a model is never replaced on a guess."""
    try:
        provider = str((call('/api/model/info') or {}).get('provider') or '').strip()
    except Exception:
        return True
    if not provider:
        return False
    try:
        rows = (call('/api/model/options') or {}).get('providers')
    except Exception:
        return True
    if not isinstance(rows, list):
        return True
    rows = [p for p in rows if isinstance(p, dict)]
    row = next((p for p in rows if p.get('is_current') is True), None) or next((p for p in rows if p.get('slug') == provider), None)
    if row is None:
        return False
    if row.get('auth_type') == 'virtual' or row.get('source') == 'virtual':
        return False
    return row.get('authenticated') is not False


def adopt_as_agent_default(provider, hermes_provider=SUBSCRIPTION_PROVIDER, timeout=20):
    """Fresh mode: a sign-in on this app (Claude, or ChatGPT) is the agent's only model, but the Hermes Agent app starts with no
    main model, so its first chat failed with "not connected to any AI provider". After a sign-in, make it the
    agent's main model through the dashboard's own POST /api/model/set (the same call the model picker uses) with
    the newest Opus that provider lists (Hermes' recommended default if it lists none), only while the agent has no
    model that works (none set, or one whose provider is not signed in or is virtual: model_works). Never changes a
    working model.
    It only ever talks to the main Hermes (the standard agent), never to a private agent.
    Private first on (see private_first_on): instead of setting the main model itself, it asks the Agent Service to
    switch the standard agent on and attach this provider there (POST .../private-first/standard-agent); the private
    agent's model, provider list and apps are never touched.
    Returns 'set', 'kept', 'standard' (handed to the Agent Service), or 'skipped'; never raises."""
    if alongside(provider):
        return 'skipped'
    prefix = 'WIZARD_' + provider.upper()
    password = os.environ.get(prefix + '_HERMES_PASSWORD', '')
    if not password:
        return 'skipped'
    origin = agent_url(provider)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path, body=None):
        req = urllib.request.Request(origin + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
        with opener.open(req, timeout=timeout) as response:
            return json.load(response)
    try:
        call('/auth/password-login', {'provider': 'basic', 'username': os.environ.get(prefix + '_HERMES_USER', 'hermes'), 'password': password})
        if private_first_on(call):
            # The Agent Service decides whether the suggested model applies (it never changes a chosen one).
            model = pick_model(call, hermes_provider)
            done = call(PRIVATE_FIRST_ROUTE + '/standard-agent', {'provider': hermes_provider, 'model': model})
            return 'standard' if isinstance(done, dict) and done.get('ok') is True else 'skipped'
        if model_works(call):
            return 'kept'
        model = pick_model(call, hermes_provider)
        if not model:
            return 'skipped'
        # A subscription is flat-rate, so Hermes' per-token price warning does not apply.
        done = call('/api/model/set', {'scope': 'main', 'provider': hermes_provider, 'model': model, 'confirm_expensive_model': True})
        return 'set' if isinstance(done, dict) and done.get('ok') is not False else 'skipped'
    except Exception:
        return 'skipped'
