"""Private Tinfoil connection. Secrets never enter MCP, URLs or logs."""
import datetime
import hashlib
import hmac
import itertools
import json
import re
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import http.cookiejar
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import relay
from app.live import serve as live_serve
DATA = Path(os.environ.get('DATA_DIR', ROOT / '.data'))
PORT = os.environ.get('PORT', '18803')
LOCK = threading.RLock()
TYPES = {'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript'}
def csv(k): return {v.strip().lower() for v in os.environ.get(k,'').split(',') if v.strip()}
HOSTS = csv('WIZARD_TRUSTED_HOSTS') | {f'127.0.0.1:{PORT}',f'localhost:{PORT}',f'wizard-tinfoil:{PORT}'}
APP_PORT = os.environ.get('APP_PORT') or PORT
HOSTS |= {f'127.0.0.1:{APP_PORT}', f'localhost:{APP_PORT}'}
ORIGINS = csv('WIZARD_TRUSTED_ORIGINS') | {'http://'+h for h in HOSTS if h.startswith(('localhost:','127.0.0.1:'))}
# The box owner's tailnet login(s), written by the App Manager at install. A request that arrives through Tailscale
# Serve (or any proxy) reaches the owner's /api/* only as that login. Unset (older installs): exactly one tailnet
# user login, never a tagged device, a public Funnel visitor or a proxy with no login.
OWNERS = csv('WIZARD_OWNER_LOGINS')
def networked(headers): return any(k.lower().startswith(('tailscale-','x-forwarded-','cf-')) or k.lower() in {'forwarded','x-real-ip'} for k in headers)
def owner_ok(headers):
    logins=[v.strip().lower() for v in headers.get_all('Tailscale-User-Login') or []]
    return len(logins)==1 and bool(logins[0]) and (not OWNERS or logins[0] in OWNERS)

# The agent on this box (Hermes). Fresh installs reach the Hermes Agent app by name; alongside boxes get the host
# dashboard address from the App Manager. Connect registers this app's local gateway as a Hermes custom provider:
# Hermes gets only the box-only gateway bearer, never the Tinfoil key, and a model it already has is never changed.
DEFAULT_HERMES = 'http://hermes-agent:9119'
HERMES_URL = (os.environ.get('WIZARD_TINFOIL_HERMES_URL') or DEFAULT_HERMES).rstrip('/')
HERMES_USER = os.environ.get('HERMES_DASHBOARD_BASIC_AUTH_USERNAME') or 'hermes'
HERMES_PASSWORD = os.environ.get('HERMES_DASHBOARD_BASIC_AUTH_PASSWORD', '')
AGENT_BASE = os.environ.get('WIZARD_TINFOIL_AGENT_URL') or (f'http://wizard-tinfoil:{PORT}/v1' if HERMES_URL == DEFAULT_HERMES else f'http://127.0.0.1:{APP_PORT}/v1')
ENDPOINT_ID = 'wizard-tinfoil'
# Tinfoil also serves embeddings, speech and tools; only chat models belong in the agent's model list.
NOT_CHAT = ('embed', 'tts', 'whisper', 'voxtral', 'doc-upload', 'pii-filter', 'websearch', 'safeguard')
# The owner's private model is the newest Kimi Tinfoil serves (kimi-k3 today; kimi-k3-1 / kimi-k3.1 the day it lands),
# then the rest best first by the Hermes Index (portal.nousresearch.com/bench, 20 Oct 2026). The top REGISTERED become
# the agent's private choices, first one the default.
# 'deepseek-v4-1-flash' stands for the newest DeepSeek V4.1 Flash snapshot Tinfoil serves (deepseek_flash()).
PREFERRED = ('glm-5-3', 'deepseek-v4-1-flash', 'gpt-oss-120b', 'llama3-3-70b')
KIMI = re.compile(r'^kimi-k(\d+)(?:[.-](\d+))?(-pro)?$')
# DeepSeek V4.1 Flash: the bare id (the 1017 build) and dated snapshots (deepseek-v4-1-flash-1214); newest wins.
DEEPSEEK_FLASH = re.compile(r'^deepseek-v4-1-flash(?:-(\d{4}))?$')
# Three, so the owner can also pick a fast private model (DeepSeek V4.1 Flash today); on for everyone since
# wizard-tinfoil#23 (its 'fast-private-model' switch is retired).
REGISTERED = 3
MODEL_REFRESH = int(os.environ.get('WIZARD_TINFOIL_MODEL_REFRESH','21600'))  # re-read Tinfoil's catalogue every 6 h
# The first re-read comes shortly after start: app updates restart the container more often than every 6 h, so a box
# would otherwise keep the catalogue saved when it connected (wizard-tinfoil#57). A failed re-read retries sooner.
MODEL_REFRESH_START = int(os.environ.get('WIZARD_TINFOIL_MODEL_REFRESH_START','30'))
MODEL_REFRESH_RETRY = int(os.environ.get('WIZARD_TINFOIL_MODEL_REFRESH_RETRY','600'))
def chat_models(models): return [m for m in models if not any(x in m for x in NOT_CHAT)]
# The fast private model one-off calls use (AI Look up, wizard-agent-service#885): the first of these Tinfoil serves.
FAST = ('deepseek-v4-1-flash', 'gpt-oss-120b', 'llama3-3-70b')
def deepseek_flash(models):
    """The newest DeepSeek V4.1 Flash Tinfoil serves: the highest snapshot, else the bare id (wizard-tinfoil#54)."""
    snaps = [(int(k[1] or 0), m) for m in models if (k := DEEPSEEK_FLASH.match(m))]
    return max(snaps)[1] if snaps else None
def newest(name, models): return deepseek_flash(models) if name == 'deepseek-v4-1-flash' else name
def fast_model(models):
    chat = chat_models(models)
    return next((m for m in (newest(n, chat) for n in FAST) if m in chat), None)
def model_rows(models):
    """wizard.ai-connection/2 model list: each chat model with its tier; the fast one is tier 'fast'."""
    fast = fast_model(models)
    return [{'id':m,'label':m,'tier':'fast' if m == fast else 'standard','abilities':['text','streaming']} for m in chat_models(models)]
def kimi_version(m):
    k = KIMI.match(m); return (int(k[1]), int(k[2] or 0), bool(k[3])) if k else None
def ranked(models):
    chat = chat_models(models)
    kimis = sorted((m for m in chat if kimi_version(m)), key=kimi_version, reverse=True)
    return (kimis[:1] + [m for m in (newest(n, chat) for n in PREFERRED) if m in chat]) or chat[:1]

def atomic(name, obj):
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(DATA,0o700)
    fd, tmp = tempfile.mkstemp(dir=DATA, prefix='.pending-')
    try:
        with os.fdopen(fd,'w') as f:
            os.fchmod(f.fileno(),0o600)
            json.dump(obj,f); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, DATA/name)
        d = os.open(DATA,os.O_DIRECTORY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def stored():
    try: return json.loads((DATA/'connection.json').read_text())
    except FileNotFoundError: return None

# Relay mode for the Private agent (wizard-os spec/PRIVATE_PROVIDERS.md, DECISIONS #66), on for everyone (its
# 'private-relay' switch was retired in wizard-tinfoil#16). The Agent Service mints one client token per private agent (box-only route); only its
# SHA-256 is stored. A token works only on the ciphertext relay (app/relay.py, relay_port 8090), never on /v1 or /api.
RELAY_PORT = 8090
RETIRED_SWITCHES = ('private-relay', 'fast-private-model')  # now always on; forget any saved on/off value

def private_clients():
    try: return json.loads((DATA/'private-clients.json').read_text())
    except FileNotFoundError: return {}

def valid_agent(agent):
    if not isinstance(agent, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', agent):
        raise ValueError('Invalid agent id')
    return agent

def private_client(agent):
    valid_agent(agent)
    token = secrets.token_urlsafe(48)
    with LOCK:
        clients = private_clients()
        clients[agent] = hashlib.sha256(token.encode()).hexdigest()
        atomic('private-clients.json', clients)
    return {'token':token, 'relay_url':f'http://wizard-tinfoil-relay:{RELAY_PORT}'}

def revoke_private_client(agent):
    valid_agent(agent)
    with LOCK:
        clients = private_clients()
        clients.pop(agent, None)
        atomic('private-clients.json', clients)

def private_token_ok(token):
    if not isinstance(token, str) or not 43 <= len(token) <= 128: return False
    digest = hashlib.sha256(token.encode()).hexdigest()
    return any(hmac.compare_digest(digest, saved) for saved in private_clients().values())

def agent_call(method, path, body=None, timeout=40):
    """One signed-in call to the agent's dashboard. Errors never carry credentials."""
    if not HERMES_PASSWORD: raise RuntimeError('agent dashboard login missing')
    jar = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    login = urllib.request.Request(HERMES_URL+'/auth/password-login', data=json.dumps({'provider':'basic','username':HERMES_USER,'password':HERMES_PASSWORD}).encode(), method='POST', headers={'Content-Type':'application/json'})
    with op.open(login, timeout=20) as r: r.read()
    req = urllib.request.Request(HERMES_URL+path, data=None if body is None else json.dumps(body).encode(), method=method, headers={'Content-Type':'application/json'} if body is not None else {})
    with op.open(req, timeout=timeout) as r: return json.loads(r.read() or b'{}')

# Private first (wizard-os DECISIONS #115, spec/AGENTS.md section 10; switch wizard/private-first-setup, off by
# default). The Agent Service reads the switch and answers on the wizard-os plugin of the main Hermes (contract:
# images/PRIVATE_FIRST.md in wizard-app-store). On, Connect makes Tinfoil the private agent's provider (the Agent
# Service's first-run private agent, created if missing) instead of a custom provider on the main Hermes; the Service
# fetches that agent's relay token from /api/private-clients itself, so no key or token travels in this call. No
# answer (an older plugin's 404, unreachable) means off: the old main-agent registration. WIZARD_PRIVATE_FIRST=0 in
# this app's env turns it off here without asking.
PRIVATE_FIRST_ROUTE = '/api/plugins/wizard-os/private-first'
PRIVATE_FIRST_SCHEMA = 'wizard.private-first/1'
def private_first_on():
    if os.environ.get('WIZARD_PRIVATE_FIRST','').strip() == '0': return False
    try: doc = agent_call('GET', PRIVATE_FIRST_ROUTE)
    except Exception: return False
    return isinstance(doc, dict) and doc.get('schema') == PRIVATE_FIRST_SCHEMA and doc.get('on') is True
# Why the last hand-off or registration failed, kept so the page can say it (wizard-tinfoil#30): a short code only
# ('runtime_unavailable', 'unreachable'), never a body, header or credential.
AGENT_ERROR = {'step': None, 'code': None}
def agent_failed(step, code='unreachable'):
    AGENT_ERROR.update(step=step, code=code if isinstance(code, str) and re.fullmatch(r'[a-z0-9_.-]{1,60}', code) else 'refused')
    return 'unavailable'
def refusal_code(e):
    """The plugin's refusal code ({ok:false,error:'runtime_unavailable'}), or 'unreachable'."""
    if not isinstance(e, urllib.error.HTTPError): return 'unreachable'
    try: doc = json.loads(e.read(4096) or b'{}')
    except Exception: return 'refused'
    err = doc.get('error') if isinstance(doc, dict) else None
    if isinstance(err, dict): err = err.get('code')
    return err if isinstance(err, str) else 'refused'
# What Connect or Test is doing right now, for the page's progress line: 'verifying', 'agent' or 'private_agent'.
PROGRESS = {'step': None}
def hand_to_private_agent(picked):
    """'private_agent' when the Agent Service made Tinfoil the private agent's provider, else 'unavailable'
    (reconcile retries on the next start)."""
    HANDED['agent'] = None; AGENT_ERROR.update(step=None, code=None)
    if PROGRESS['step']: PROGRESS['step'] = 'private_agent'
    try: done = agent_call('POST', PRIVATE_FIRST_ROUTE+'/private-agent', {'provider':'tinfoil','model':picked[0],'models':picked}, timeout=HANDOFF_WAIT)
    except Exception as e: return agent_failed('private_agent', refusal_code(e))
    if not (isinstance(done, dict) and done.get('ok') is True):
        err = done.get('error') if isinstance(done, dict) else None
        return agent_failed('private_agent', err.get('code') if isinstance(err, dict) else err)
    HANDED['agent'] = done.get('agent') if isinstance(done.get('agent'), str) and done.get('agent') else None
    return 'private_agent'
HANDED = {'agent': None}  # the private agent id of the last successful hand-off
# A fresh box's first hand-off builds the private agent (image pull, Runtipi install, restart): it can take minutes
# (wizard-agent-service#582), longer than any plain dashboard call. Wait a little past the wizard-os plugin's own 240 s
# wait for the Service; when even that runs out (a slow first pull) the agent still finishes, so try again by itself
# instead of waiting for the next start. A box whose agent runtime is not there yet ('runtime_unavailable') gets it
# later, often through an update (wizard-tinfoil#35): retry that too, with backoff (2, 4, 8, 16 min, then every 30 min)
# until the hand-off works or the key is removed, so the owner never has to tap Test.
HANDOFF_WAIT = 260
HANDOFF_RETRY_S = int(os.environ.get('WIZARD_TINFOIL_HANDOFF_RETRY','120'))
HANDOFF_RETRY_MAX_S = int(os.environ.get('WIZARD_TINFOIL_HANDOFF_RETRY_MAX','1800'))
HANDOFF_RETRY_CODES = ('unreachable', 'runtime_unavailable')
RETRY = {'tries': 0, 'timer': None}
def retry_delay(tries): return min(HANDOFF_RETRY_S * 2 ** min(tries, 16), max(HANDOFF_RETRY_MAX_S, HANDOFF_RETRY_S))
def retry_handoff_later(agent):
    """After a hand-off that timed out, could not reach the agent, or found no agent runtime yet, run reconcile again
    in a while, backing off to every HANDOFF_RETRY_MAX_S."""
    if agent != 'unavailable' or AGENT_ERROR.get('step') != 'private_agent' or AGENT_ERROR.get('code') not in HANDOFF_RETRY_CODES:
        if agent == 'private_agent':
            RETRY['tries'] = 0
            if RETRY['timer'] and RETRY['timer'] is not threading.current_thread(): RETRY['timer'].cancel()
            RETRY['timer'] = None
        return
    if HANDOFF_RETRY_S <= 0 or (RETRY['timer'] and RETRY['timer'].is_alive()): return
    delay = retry_delay(RETRY['tries']); RETRY['tries'] += 1
    RETRY['timer'] = threading.Timer(delay, retry_handoff_now); RETRY['timer'].daemon = True; RETRY['timer'].start()
def retry_handoff_now():
    """The timer's run: it still reads alive while it runs, so let go of it first, then this try may schedule the next."""
    RETRY['timer'] = None
    reconcile()
def private_agent_is_box_default():
    """True only when the Agent Service set the private agent up as the box's default (a fresh box): its state names
    the agent Tinfoil was just handed to as `private_agent`. On a box that already had a main model (one 'registered'
    before wizard-agent-service#576), the Service adds a plain private agent and the main Hermes stays the default;
    there Tinfoil's main-agent endpoint is that agent's model and must stay (wizard-app-store#80 review)."""
    agent = HANDED.get('agent')
    if not agent: return False
    try: doc = agent_call('GET', PRIVATE_FIRST_ROUTE)
    except Exception: return False
    return isinstance(doc, dict) and doc.get('schema') == PRIVATE_FIRST_SCHEMA and doc.get('private_agent') == agent

def model_works():
    """True when the agent's current main model can answer: Hermes' model picker (GET /api/model/options) lists its
    provider as signed in and not virtual. A provider name alone is not enough (wizard-ux#1749: a model still pointing
    at a never signed-in ChatGPT was kept, and the agent could not chat). Its row is the one Hermes marks is_current
    (else the one with its slug); not listed at all: False (Hermes leaves out providers that are not signed in). No
    model: False. Anything that can't be read: True, so a model is never replaced on a guess."""
    try: provider = str((agent_call('GET', '/api/model/info') or {}).get('provider') or '').strip()
    except Exception: return True
    if not provider: return False
    try: rows = (agent_call('GET', '/api/model/options') or {}).get('providers')
    except Exception: return True
    if not isinstance(rows, list): return True
    rows = [p for p in rows if isinstance(p, dict)]
    row = next((p for p in rows if p.get('is_current') is True), None) or next((p for p in rows if p.get('slug') == provider), None)
    if row is None: return False
    if row.get('auth_type') == 'virtual' or row.get('source') == 'virtual': return False
    return row.get('authenticated') is not False

def register(models):
    """Add (or refresh) Tinfoil in the agent's model list. Returns 'registered', 'private_agent' (private first on:
    handed to the private agent, nothing added to the main Hermes) or 'unavailable'."""
    AGENT_ERROR.update(step=None, code=None)
    picked = ranked(models)[:REGISTERED]
    if not picked: return agent_failed('agent', 'no_chat_model')
    if private_first_on(): return hand_to_private_agent(picked)
    model = picked[0]
    token = json.loads((DATA/'gateway-token.json').read_text())['token']
    try:
        # A fresh Wizard's agent starts with no model: Tinfoil chosen in the Welcome must be the model it chats with,
        # or its first message fails ("no model configured"). The same when its model can't answer (its provider was
        # never signed in, or is virtual; wizard-ux#1749). A working model the owner (or another app) chose is never changed.
        first = not model_works()
        agent_call('POST', '/api/providers/custom-endpoints', {'id':ENDPOINT_ID,'name':'Tinfoil','base_url':AGENT_BASE,'model':model,'models':picked,'api_key':token,'api_mode':'chat_completions','discover_models':False,'make_default':first})
        return 'registered'
    except Exception as e:
        return agent_failed('agent', refusal_code(e))

# Apps on this box (e.g. Search's AI overviews) can use the same private gateway when the owner turns that on from
# the app's own page. Each app gets its own box-only token (app-tokens.json, 0600): the Tinfoil key never leaves
# this app, the agent's token is unchanged, and Remove here (or Turn off in the app) revokes it at once.
APP_ID = re.compile(r'^[a-z0-9][a-z0-9-]{1,40}$')
APP_BASE = f'http://wizard-tinfoil:{PORT}/v1'
def app_tokens():
    try: return json.loads((DATA/'app-tokens.json').read_text())
    except FileNotFoundError: return {}
def bearer_ok(header):
    gateway=json.loads((DATA/'gateway-token.json').read_text())['token']
    ok=hmac.compare_digest(header,'Bearer '+gateway)
    for t in app_tokens().values(): ok=hmac.compare_digest(header,'Bearer '+t['token']) or ok
    return ok

def unregister():
    try: agent_call('DELETE', f'/api/providers/custom-endpoints/{ENDPOINT_ID}')
    except Exception: pass

def placed(prev, models):
    """place() as the fields saved in connection.json: the agent result and, when it failed, why."""
    agent = place(prev, models)
    retry_handoff_later(agent)
    return {'agent':agent, 'agentError':dict(AGENT_ERROR) if agent == 'unavailable' and AGENT_ERROR['code'] else None}

def place(prev, models):
    """register(), and when a box that was 'registered' on the main Hermes is now handed to the private agent that the
    Service made the box's default, remove the custom endpoint it added there (wizard-app-store#80): nothing of
    Tinfoil's stays on the standard agent. Otherwise the main Hermes is still the default and keeps its model."""
    agent = register(models)
    if prev == 'registered' and agent == 'private_agent' and private_agent_is_box_default(): unregister()
    return agent


# Billing (optional second key). The owner pastes a Tinfoil *admin* key on this app's page; it lives only in
# admin.json (0600) and is used for exactly two read-only calls: usage cost and transaction history. It is never
# used to create, change or delete keys, never returned by any route, and never reaches the agent or MCP.
ADMIN_API = 'https://api.tinfoil.sh'
BILLING_TTL = 300
BILL = {'at': 0.0, 'data': None, 'error': None}
STARTING_CREDIT_MINOR = 100
TOPUP = ('credit', 'top-up', 'top up', 'topup', 'reload', 'prepaid', 'promo')
def admin_stored():
    try: return json.loads((DATA/'admin.json').read_text())
    except FileNotFoundError: return None
def admin_get(key, path):
    req = urllib.request.Request(ADMIN_API+path, headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'wizard-tinfoil/0.3'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        raise PermissionError('rejected') if e.code in (401,403) else RuntimeError('provider') from None
    except Exception:
        raise RuntimeError('unreachable') from None
def money(v):
    try: v=float(v)
    except (TypeError,ValueError): return None
    return round(v*100) if v==v and abs(v)<1e9 else None
def summarize(period, alltime, tx):
    """Turn Tinfoil billing reads into minor-unit numbers. Balance = $1 starting credit + credit top-ups minus
    all-time usage cost. Full tank = the last top-up (or the $1 starting credit before any)."""
    rows = [t for t in (tx or {}).get('transactions') or [] if isinstance(t,dict) and str(t.get('status','completed')).lower() in ('completed','succeeded','paid')]
    tops = [t for t in rows if any(w in (str(t.get('description',''))+' '+str(t.get('type',''))).lower() for w in TOPUP) and (money(t.get('amount')) or 0) > 0]
    tops.sort(key=lambda t: str(t.get('date','')))
    spent_all, spent_period = money((alltime or {}).get('cost')), money((period or {}).get('cost'))
    # Every Tinfoil account starts with $1 of API credit that never appears as a transaction.
    bought = STARTING_CREDIT_MINOR + sum(money(t.get('amount')) or 0 for t in tops)
    balance = max(0, bought-(spent_all or 0)) if spent_all is not None else None
    last = money(tops[-1].get('amount')) if tops else STARTING_CREDIT_MINOR
    return {'periodSpendMinor':spent_period,'allTimeSpendMinor':spent_all,'topUpsMinor':bought,'lastTopUpMinor':last,'balanceMinor':balance,
            'transactions':[{'date':str(t.get('date',''))[:25],'type':str(t.get('type',''))[:40],'description':str(t.get('description',''))[:80],'amountMinor':money(t.get('amount'))} for t in rows[-20:]]}
REFRESHING = threading.Lock()
def billing(force=False, wait=True):
    """Cached read; failures keep the last good numbers and report the error. Never raises. wait=False (status
    reads) returns the cache at once and refreshes in the background, so /api/connection never waits on Tinfoil."""
    import time
    if not wait:
        if admin_stored() and (BILL['data'] is None or time.time()-BILL['at'] >= BILLING_TTL) and REFRESHING.acquire(blocking=False):
            def run():
                try: billing(True)
                finally: REFRESHING.release()
            threading.Thread(target=run, daemon=True).start()
        return BILL['data'] if admin_stored() else None
    a = admin_stored()
    if not a:
        BILL.update(at=0.0, data=None, error=None); return None
    if not force and BILL['data'] is not None and time.time()-BILL['at'] < BILLING_TTL: return BILL['data']
    if not force and BILL['error'] and time.time()-BILL['at'] < 60: return BILL['data']
    try:
        d = summarize(admin_get(a['key'],'/api/billing/usage?time=period'), admin_get(a['key'],'/api/billing/usage?time=all'), admin_get(a['key'],'/api/billing/transactions'))
        d['fetchedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        BILL.update(at=time.time(), data=d, error=None)
    except PermissionError:
        BILL.update(at=time.time(), error='rejected')
    except Exception:
        BILL.update(at=time.time(), error='unreachable')
    return BILL['data']
def usage():
    d = billing(wait=False)
    if not d: return None
    paid = {'type':'credits','enabled':True,'currency':'USD','exponent':2,'usedMinor':d['periodSpendMinor'],'limitMinor':d['lastTopUpMinor'],'balanceMinor':d['balanceMinor'],'unlimited':False}
    return {'fetchedAt':d['fetchedAt'],'limits':[],'paid':paid}
def hint(k): return ('…'+k[-4:]) if isinstance(k,str) and len(k)>=16 else None
def billing_status():
    a = admin_stored()
    return {'adminKeyStored':bool(a),'adminKeyHint':hint((a or {}).get('key')),'billing':'off' if not a else ('rejected' if BILL['error']=='rejected' else 'unavailable' if BILL['error'] and not BILL['data'] else 'ok' if BILL['data'] else 'pending')}

import contextlib
@contextlib.contextmanager
def progress():
    PROGRESS['step'] = 'verifying'
    try: yield
    finally: PROGRESS['step'] = None

AGENT_HELP = {'runtime_unavailable': 'runtime unavailable', 'unreachable': 'agent not reachable', 'no_chat_model': 'no chat model on Tinfoil'}
def connection_error(s):
    """One plain sentence for a saved key whose agent set-up failed (wizard-tinfoil#30), else None."""
    if not s or s.get('agent') != 'unavailable': return None
    e = s.get('agentError') or {}
    why = AGENT_HELP.get(e.get('code'), str(e.get('code') or 'no answer').replace('_', ' '))
    what = 'create the private agent' if e.get('step') == 'private_agent' else 'add Tinfoil to your agent'
    return f"Tinfoil accepted your key, but your Wizard couldn't {what} ({why}). Try again in a minute or open Troubleshoot."

def connected(s):
    """Connected = a chat already went through this app's gateway, or Tinfoil verified the key (attestation) and the
    agent has it. A private agent chats over the relay, never /v1, so 'authenticated' alone stayed false next to a
    working private agent (wizard-tinfoil#35)."""
    return bool(s and (s.get('authenticated') or (s.get('verifiedAt') and s.get('agent') in ('registered','private_agent'))))

def status():
    # Atomic replace makes this a safe snapshot; never wait behind network verification.
    s = stored()
    return {'keyVerified':bool(s and s.get('verifiedAt')),'agentReady':(s or {}).get('agent') in ('registered','private_agent'),'privateModels':list((s or {}).get('picked') or []),'progress':PROGRESS['step'],'contract':'wizard.ai-connection/2','provider':'tinfoil','name':'Tinfoil','status':'connected' if connected(s) else 'not_connected','credentialStored':bool(s),'credentialVerified':connected(s),'plan':None,'account':None,'usage':usage(),'error':connection_error(s),**billing_status(),'models':model_rows(s['models']) if s else [],'verification':{'mode':'official-sdk-attestation','sdk':'tinfoil==0.14.0','lastVerifiedAt':s['verifiedAt'] if s else None},'chatIntegration':(s or {}).get('agent','not_registered'),'apiKeyHint':hint((s or {}).get('key')),'apps':sorted(app_tokens())}

def worker(action, key, payload=None):
    # Kill on timeout; no upstream exception/headers/body may reach logs or clients.
    result = subprocess.run([sys.executable,str(ROOT/'app/provider.py'),action],input=json.dumps({'key':key,'payload':payload}),text=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45 if action=='verify' else 180)
    if result.returncode: raise ValueError('Verification or provider request failed. Saved connection unchanged.')
    return json.loads(result.stdout)

# Standard chat-completions fields, plus model hints OpenAI-compatible agents send. None can change the
# enclave, URL, headers or key; extras ride in the SDK's extra_body (provider.py).
CHAT_FIELDS = {'model','messages','temperature','top_p','max_tokens','max_completion_tokens','tools','tool_choice','parallel_tool_calls','stop','response_format','stream','stream_options','seed','presence_penalty','frequency_penalty','reasoning_effort','prompt_cache_key','user','n','logprobs','top_logprobs','logit_bias'}
BODY_EXTRAS = {'thinking','reasoning','chat_template_kwargs','top_k','min_p','repetition_penalty'}

def key_ok(k): return isinstance(k,str) and 16 <= len(k) <= 512 and all(33<=ord(c)<=126 for c in k)

TOOLS = [{'name':'billing_summary','description':'Read Tinfoil spend and credit balance (USD minor units) from the owner\'s saved billing key. Read-only; never returns credentials. If adminKeyStored is false, the owner adds a Tinfoil admin key on the Tinfoil app page; never ask for keys in chat.','inputSchema':{'type':'object','properties':{},'additionalProperties':False},'annotations':{'readOnlyHint':True}},{'name':'connection_status','description':'Read Tinfoil connection and attestation status. Never returns credentials. To connect, the owner enters a key in the Tinfoil app; do not request keys in chat.','inputSchema':{'type':'object','properties':{},'additionalProperties':False},'annotations':{'readOnlyHint':True}}]
def rpc(m):
    i=m.get('id'); method=m.get('method'); p=m.get('params') or {}
    if 'id' not in m: return None
    if method=='initialize': r={'protocolVersion':'2025-06-18','capabilities':{'tools':{}},'serverInfo':{'name':'wizard-tinfoil','version':'0.4.5'}}
    elif method=='tools/list': r={'tools':TOOLS}
    elif method=='ping': r={}
    elif method=='tools/call' and p.get('name')=='connection_status' and not p.get('arguments'):
        s=status(); r={'content':[{'type':'text','text':json.dumps(s)}],'structuredContent':s,'isError':False}
    elif method=='tools/call' and p.get('name')=='billing_summary' and not p.get('arguments'):
        b={**billing_status(),'summary':billing()}; r={'content':[{'type':'text','text':json.dumps(b)}],'structuredContent':b,'isError':False}
    else: return {'jsonrpc':'2.0','id':i,'error':{'code':-32602,'message':'Unknown method, tool or arguments.'}}
    return {'jsonrpc':'2.0','id':i,'result':r}

def web_asset(path):
    name=path[1:]
    return path.startswith('/') and name!='index.html' and '/' not in name and not name.startswith('.') and Path(name).suffix in TYPES and (ROOT/'web'/name).is_file()

INFER_HTTP = {'signed_out':401,'limit':429,'unreachable':504,'provider_error':502}
INFER_MESSAGES = {'signed_out':'Tinfoil did not accept the saved key.','limit':'Tinfoil is out of credit or busy.','unreachable':'Tinfoil took too long.'}
INFER_FIELDS = {'model','system','messages','max_tokens','stream','abilities'}
# Who may spend the owner's Tinfoil credit on /api/infer: the Agent Service gateway (its per-app grant key, wizard-os
# spec/PERMISSIONS.md layer 2: the App Manager writes a `host:agent-service` row with the key's SHA-256 into this app's
# grants file) or the Connection Router. Re-read on every call, so a revoke takes effect at once; no file = refused.
GRANTS_FILE = os.environ.get('WIZARD_GRANTS_FILE') or '/wizard/grants.json'
ROUTER = 'wizard-connection-router'
INFER_CALLERS = ('host:agent-service', ROUTER)
def grant_caller(token, callers=INFER_CALLERS):
    """The granted caller ('from') whose grant this token is, else None."""
    if not token or len(token) > 256: return None
    try: rows = json.loads(Path(GRANTS_FILE).read_text()).get('incoming')
    except Exception: return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    if not isinstance(rows, list): return None
    return next((r['from'] for r in rows if isinstance(r, dict) and r.get('from') in callers and isinstance(r.get('sha256'), str)
                 and hmac.compare_digest(r['sha256'], digest)), None)
def infer_caller_ok(token): return grant_caller(token) is not None
# Look up (the Agent Service) gets the fast model for small one-off calls; the Connection Router routes any chat model
# Tinfoil serves (router inference v2, from the live-transcription build).
INFER_LIMITS = {'host:agent-service': {'messages': 16, 'content': 8000, 'system': 4000, 'max_tokens': 1024},
                ROUTER: {'messages': 128, 'content': 200000, 'system': 200000, 'max_tokens': 32768}}
def infer_payload(body, models, caller='host:agent-service'):
    """The chat-completions body for a valid /api/infer request (small and stateless), else None."""
    lim, msgs, system = INFER_LIMITS[caller], body.get('messages'), body.get('system', '')
    allowed = chat_models(models) if caller == ROUTER else [fast_model(models)]
    if (set(body)-INFER_FIELDS or not body.get('model') or body.get('model') not in allowed or not isinstance(system,str) or len(system)>lim['system']
            or body.get('stream',True) is not True
            or not isinstance(body.get('abilities',[]),list) or any(a not in ('text','streaming') for a in body.get('abilities',[]))
            or not isinstance(msgs,list) or not 1<=len(msgs)<=lim['messages']
            or any(not isinstance(m,dict) or set(m)!={'role','content'} or m['role'] not in ('user','assistant')
                   or not isinstance(m['content'],str) or len(m['content'])>lim['content'] for m in msgs)
            or type(body.get('max_tokens',512)) is not int or not 1<=body.get('max_tokens',512)<=lim['max_tokens']): return None
    return {'model':body['model'],'messages':([{'role':'system','content':system}] if system else [])+msgs,'max_tokens':body.get('max_tokens',512),
            'stream':True,'stream_options':{'include_usage':True}}

def infer_events(key, payload):
    """Stream one call through the attested SDK worker (provider.py infer-router) as it arrives: delta events, then
    done or error. The worker is reaped on disconnect or after 180 s."""
    process = subprocess.Popen([sys.executable, str(ROOT/'app/provider.py'), 'infer-router'],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    timer = threading.Timer(180, process.kill); timer.daemon = True; timer.start()
    try:
        process.stdin.write(json.dumps({'key': key, 'payload': payload}) + '\n'); process.stdin.close()
        for line in process.stdout:
            event = json.loads(line)
            if event.get('type') not in ('delta', 'done', 'error'): raise ValueError()
            yield event
            if event['type'] in ('done', 'error'): return
        yield {'type': 'error', 'code': 'unreachable'}
    except (OSError, ValueError):
        yield {'type': 'error', 'code': 'provider_error'}
    finally:
        timer.cancel()
        if process.poll() is None: process.kill()
        process.wait(); process.stdout.close()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,code,obj=None,kind='application/json'):
        b=obj if isinstance(obj,bytes) else json.dumps(obj).encode()
        self.send_response(code)
        for k,v in {'Content-Type':kind,'Content-Length':str(len(b)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self' "+' '.join(sorted(ORIGINS))}.items(): self.send_header(k,v)
        self.end_headers()
        if self.command!='HEAD': self.wfile.write(b)
    def refused(self,path,write=False):
        # Relay-network peers (10.252.x) only ever reach the relay port, never management.
        if self.client_address[0].startswith('10.252.'):
            self.send(403,{'error':'Box-only endpoint.'}); return True
        if self.headers.get('Host','').lower() not in HOSTS: self.send(403,{'error':'Untrusted host.'}); return True
        origin=self.headers.get('Origin','').lower()
        # Under the browser boundary (wizard-os#133) the page runs in a sandboxed window: its scripts and styles load
        # cross-site with Origin null. Those public files (never the page itself, the API or a write) still load.
        if self.command in ('GET','HEAD') and web_asset(path) and origin in ('','null'): return False
        if origin and origin not in ORIGINS or self.headers.get('Sec-Fetch-Site')=='cross-site': self.send(403,{'error':'Cross-site request refused.'}); return True
        if path in ('/mcp','/api/connection','/api/infer') or path.startswith(('/v1/','/api/private-clients')):
            if any(k.lower() in {'tailscale-user-login','x-forwarded-for','forwarded','x-real-ip'} or k.lower().startswith('cf-') for k in self.headers): self.send(403,{'error':'Box-only endpoint.'}); return True
        if path.startswith('/api/') and networked(self.headers) and not owner_ok(self.headers): self.send(403,{'error':'Open Tinfoil from your Wizard as its owner.'}); return True
        if path=='/api/infer':
            # Box-only, never a browser (no Origin), and only for a granted caller (the Agent Service gateway's key).
            if origin: self.send(403,{'type':'error','code':'provider_error','message':'Inference is box-only.'}); return True
            if not infer_caller_ok(self.headers.get('X-Wizard-Grant','')): self.send(403,{'type':'error','code':'provider_error','message':'Unknown caller grant.'}); return True
            return False
        if path=='/v1/live':
            # Live transcription (wizard.live-transcription/1): box-only and only for the Connection Router's grant.
            if origin or grant_caller(self.headers.get('X-Wizard-Grant',''),(ROUTER,)) is None: self.send(403,{'error':'Connection Router grant required.'}); return True
            return False
        if write and path.startswith('/api/') and (origin not in ORIGINS or self.headers.get('X-Wizard-Request')!='1'): self.send(403,{'error':'Use the trusted connection page.'}); return True
        if path.startswith('/v1/'):
            if origin or not bearer_ok(self.headers.get('Authorization','')): self.send(401,{'error':'Local gateway credential required.'}); return True
        return False
    def infer(self, body):
        """POST /api/infer (wizard.ai-connection/2): one stateless call through the official SDK, streamed as it arrives.
        No agent, memory, persona or tools; answers SSE delta/done (done carries the whole text), or an error
        {type:'error', code}: before the first word as an HTTP error, after it as a final error event."""
        s=stored()
        if not s or not s.get('verifiedAt'): return self.send(401,{'type':'error','code':'signed_out','message':'Tinfoil is not connected.'})
        caller=grant_caller(self.headers.get('X-Wizard-Grant',''))
        if caller is None: return self.send(403,{'type':'error','code':'provider_error','message':'Unknown caller grant.'})  # revoked since refused()
        payload=infer_payload(body,s.get('models') or [],caller)
        if payload is None: return self.send(400,{'type':'error','code':'provider_error','message':'Invalid inference request or model.'})
        events=infer_events(s['key'],payload); text=[]
        try:
            first=next(events)
            if first['type']=='done': first={'type':'error','code':'provider_error'}  # no text at all
            if first['type']=='error':
                return self.send(INFER_HTTP.get(first['code'],502),{**first,'message':INFER_MESSAGES.get(first['code'],'Tinfoil inference failed.')})
            self.send_response(200)
            for k,v in {'Content-Type':'text/event-stream','Cache-Control':'no-store','X-Accel-Buffering':'no','X-Content-Type-Options':'nosniff'}.items(): self.send_header(k,v)
            self.end_headers(); self.close_connection=True
            for event in itertools.chain([first],events):
                if event['type']=='delta': text.append(event['text'])
                if event['type']=='done':
                    event={**event,'model':payload['model'],'text':''.join(text).strip()}
                    with LOCK:
                        current=stored()
                        if current and hmac.compare_digest(current['key'],s['key']): atomic('connection.json',{**current,'authenticated':True})
                self.wfile.write(('event: '+event['type']+'\ndata: '+json.dumps(event)+'\n\n').encode()); self.wfile.flush()
        except (BrokenPipeError,ConnectionResetError): pass
        finally: events.close()
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        path=urlsplit(self.path).path
        if self.refused(path): return
        if path=='/healthz': return self.send(200,{'ok':True,'app':'wizard-tinfoil','version':'0.4.5'})
        if path in ('/api/connection', '/api/status'): return self.send(200,status())
        if path=='/v1/live':
            if self.command!='GET' or self.headers.get('Upgrade','').lower()!='websocket': return self.send(400,{'error':'WebSocket upgrade required.'})
            return live_serve(self,(stored() or {}).get('key'))
        if path=='/v1/models': return self.send(200,{'object':'list','data':[{'id':x,'object':'model','owned_by':'tinfoil'} for x in (stored() or {}).get('models') or []]})
        if path=='/openapi.json': return self.send(200,(ROOT/'openapi.json').read_bytes())
        name='index.html' if path=='/' else path[1:]
        if '/' not in name and not name.startswith('.') and Path(name).suffix in TYPES and (ROOT/'web'/name).is_file(): return self.send(200,(ROOT/'web'/name).read_bytes(),TYPES[Path(name).suffix])
        self.send(404,{'error':'Not found.'})
    def do_DELETE(self):
        path=urlsplit(self.path).path
        if self.refused(path,True): return
        if not path.startswith('/api/private-clients/'): return self.send(404,{'error':'Not found.'})
        try: revoke_private_client(path[len('/api/private-clients/'):])
        except ValueError: return self.send(400,{'error':'Invalid agent id.'})
        self.send(204,b'')
    def do_POST(self):
        path=urlsplit(self.path).path
        if self.refused(path,True): return
        try:
            if self.headers.get('Content-Type','').split(';')[0]!='application/json': return self.send(415,{'error':'Use application/json.'})
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=1048576: return self.send(413,{'error':'Invalid body size.'})
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict): raise ValueError()
            if path=='/api/private-clients':
                if set(body)!={'agent'}: raise ValueError()
                return self.send(200,private_client(body['agent']))
            if path=='/mcp':
                r=rpc(body); return self.send(202 if r is None else 200,r)
            if path=='/api/connect':
                if set(body)!={'apiKey'} or not key_ok(body['apiKey']): return self.send(400,{'error':'Enter a valid API key (16–512 non-space ASCII characters).'})
                with LOCK, progress():
                    try: result=worker('verify',body['apiKey'])
                    except ValueError: return self.send(400,{'error':"Tinfoil didn't accept this key, or its enclave check failed. Nothing was saved. Check the key and try again."})
                    prev=(stored() or {}).get('agent'); PROGRESS['step']='agent'
                    atomic('connection.json',{'key':body['apiKey'],'authenticated':False,**result})
                    atomic('connection.json',{**stored(),**placed(prev,result['models']),'picked':ranked(result['models'])[:REGISTERED]})
                return self.send(200,status())
            if path=='/api/admin-key':
                if set(body)!={'adminKey'} or not key_ok(body['adminKey']): return self.send(400,{'error':'Enter a valid admin key.'})
                k=body['adminKey']
                try:
                    ctx=admin_get(k,'/api/auth/context'); admin_get(k,'/api/billing/usage?time=24h')
                except PermissionError: return self.send(400,{'error':'Tinfoil rejected that key for billing. Use an unscoped admin key (Dashboard → Admin Keys), not an API key.'})
                except Exception: return self.send(503,{'error':'Could not reach Tinfoil. Nothing was saved.'})
                with LOCK: atomic('admin.json',{'key':k,'context':str((ctx or {}).get('context_type',''))[:20],'savedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()})
                billing(True); return self.send(200,status())
            if path=='/api/admin-key/remove':
                if body: raise ValueError()
                with LOCK: (DATA/'admin.json').unlink(missing_ok=True)
                billing(True); return self.send(200,status())
            if path=='/api/app-tokens':
                # Owner action from an app's own page on this box (trusted origin + X-Wizard-Request, checked above).
                if set(body)!={'app'} or not isinstance(body['app'],str) or not APP_ID.match(body['app']): return self.send(400,{'error':'Name the app.'})
                with LOCK:
                    s=stored()
                    if not s: return self.send(409,{'error':'Connect Tinfoil first.'})
                    token=secrets.token_urlsafe(48); atomic('app-tokens.json',{**app_tokens(),body['app']:{'token':token,'createdAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}})
                return self.send(200,{'app':body['app'],'token':token,'baseUrl':APP_BASE,'models':chat_models(s['models']),'recommended':ranked(s['models'])[:1]})
            if path=='/api/app-tokens/remove':
                if set(body)!={'app'} or not isinstance(body['app'],str): return self.send(400,{'error':'Name the app.'})
                with LOCK:
                    t=app_tokens(); t.pop(body['app'],None); atomic('app-tokens.json',t)
                return self.send(200,status())
            if path=='/api/test':
                if body: raise ValueError()
                with LOCK, progress():
                    s=stored()
                    if not s: return self.send(409,{'error':'Connect an API key first.'})
                    try: result=worker('verify',s['key'])
                    except ValueError: return self.send(400,{'error':"Tinfoil didn't accept your saved key, or its enclave check failed. Replace the key, or try again in a minute."})
                    atomic('connection.json',{**s,**result}); PROGRESS['step']='agent'
                    atomic('connection.json',{**stored(),**placed(s.get('agent'),result['models']),'picked':ranked(result['models'])[:REGISTERED]})
                return self.send(200,status())
            if path=='/api/disconnect':
                if body: raise ValueError()
                with LOCK:
                    (DATA/'connection.json').unlink(missing_ok=True)
                    unregister()
                    # Keep the box-only app credential stable across provider logout.
                    # Removing connection.json immediately disables all inference.

                return self.send(200,status())
            if path=='/api/infer':
                return self.infer(body)
            if path=='/v1/chat/completions':
                s=stored()
                if not s: return self.send(409,{'error':'Tinfoil is not connected.'})
                if not isinstance(body.get('messages'),list) or not body['messages'] or body.get('model') not in s['models']: return self.send(400,{'error':'Choose a connected Tinfoil model and supply messages.'})
                # SDK owns transport; callers cannot override enclave, URL, headers or key.
                # Body fields only: agents (Hermes) add reasoning/thinking/cache hints per model.
                allowed=CHAT_FIELDS|BODY_EXTRAS
                unknown=sorted(set(body)-allowed)
                if unknown: return self.send(400,{'error':'Unsupported request field(s): '+', '.join(k[:40] for k in unknown[:8])})
                if body.get('stream') not in (None,False,True): raise ValueError()
                result=worker('infer',s['key'],body)
                with LOCK:
                    current=stored()
                    if current and hmac.compare_digest(current['key'],s['key']): atomic('connection.json',{**current,'authenticated':True})
                if body.get('stream'):
                    return self.send(200,result['sse'].encode(),'text/event-stream')
                return self.send(200,result)
            self.send(404,{'error':'Not found.'})
        except (ValueError,TypeError,KeyError,json.JSONDecodeError): self.send(400,{'error':'Invalid request or provider verification failed. Saved connection unchanged.'})
        except subprocess.TimeoutExpired: self.send(504,{'error':'Provider verification timed out. Saved connection unchanged.'})
        except Exception: self.send(503,{'error':'Connection unavailable. No unverified fallback was used.'})

def initialize():
    os.umask(0o077)
    DATA.mkdir(mode=0o700,parents=True,exist_ok=True); os.chmod(DATA,0o700)
    if not (DATA/'gateway-token.json').exists(): atomic('gateway-token.json',{'token':secrets.token_urlsafe(48)})

def reconcile():
    """Register a saved key whose agent registration is missing (older version, agent installed later) or whose
    private choices changed (a newer Kimi on Tinfoil, a new ranking in this version). A 'private_agent' hand-off is
    repeated on every start (idempotent), so turning private first off falls back to the main-agent registration.
    A box 'registered' on the main Hermes moves to the private agent once private first answers on (a box connected
    while private first could not be reached, wizard-app-store#80); a refused hand-off keeps it 'registered' and the
    next start retries. Its main-agent endpoint is removed only when the Service says the private agent is now the
    box's default (private_agent_is_box_default)."""
    with LOCK:
        s = stored()
        if not s: return
        prev = s.get('agent'); want = ranked(s.get('models') or [])[:REGISTERED]
        if prev != 'registered' or s.get('picked') != want:
            atomic('connection.json',{**s,**placed(prev,s.get('models') or []),'picked':want})
        elif private_first_on() and want:
            if hand_to_private_agent(want) == 'private_agent':
                if private_agent_is_box_default(): unregister()
                atomic('connection.json',{**s,'agent':'private_agent','agentError':None,'picked':want})

def refresh_models():
    """Shortly after start, then every MODEL_REFRESH seconds, re-read Tinfoil's verified model list, so a new model
    (Kimi K3.1, a new DeepSeek Flash snapshot) becomes the private choice without the owner reconnecting. Failures keep
    the saved connection unchanged and try again after MODEL_REFRESH_RETRY."""
    if MODEL_REFRESH <= 0: return
    delay = MODEL_REFRESH_START
    while True:
        time.sleep(delay)
        delay = MODEL_REFRESH if refresh_once() else min(MODEL_REFRESH_RETRY, MODEL_REFRESH)

def refresh_once():
    """One re-read of the saved key's catalogue. True when done (or nothing is connected), False when it failed."""
    try:
        s = stored()
        if not s: return True
        result = worker('verify', s['key'])
        with LOCK:
            cur = stored()
            if cur and hmac.compare_digest(cur['key'], s['key']): atomic('connection.json',{**cur,**result})
        reconcile()
        return True
    except Exception: return False

# ---- wizard.app-switches/1 ------------------------------------------------------------------------------------------
# Owner feature switches for the Tracker's Try it (wizard-os docs/APP_SWITCHES.md). Shared block: the same text ships in
# every Wizard app (template: wizard-app-manager templates/hello-wizard). Every new feature ships behind a switch, off by
# default: append it to SWITCHES with the issue it delivers, e.g.
#   {'id': 'compact-header', 'name': 'Compact top bar', 'description': '...', 'default': False,
#    'issues': ['humanitylabs-org/<repo>#20']}
# and gate the feature on switch_on('compact-header'). State lives on the box (DATA_DIR/switches.json), so the app's
# page, the Tracker (through the App Manager) and the agent see one state. GET/POST /api/switches, owner only, with
# X-Wizard-Switch: 1 and never a bearer or agent grant. An app with a platform owner-proof key (owner_proof in wizard.md,
# wizard-os spec/OWNER_PROOF.md) accepts only a valid signed proof: any process on the box can set the other headers.
# An app without one accepts the box's Tailscale Serve owner login, never a box-local host.
import hashlib as _sw_hashlib
import hmac as _sw_hmac
import json as _sw_json
import os as _sw_os
import re as _sw_re
import threading as _sw_threading
import time as _sw_time
from pathlib import Path as _SwPath
from urllib.parse import urlsplit as _sw_urlsplit

SWITCHES = []
_SW_CONTRACT = 'wizard.app-switches/1'
_SW_ROUTE = _sw_re.compile(r'(?:/[a-z0-9][a-z0-9-]{0,62})?/api/switches/?')
_SW_LOCAL = {'localhost', '127.0.0.1', '::1', '[::1]', '0.0.0.0'}
_sw_lock = _sw_threading.Lock()
_sw_nonces = {}
_SW_PROOF = _sw_re.compile(r'(\d{1,12})\.([0-9a-f]{48})\.([0-9a-f]{64})')


def _sw_file():
    return _SwPath(_sw_os.environ.get('WIZARD_SWITCHES_DIR') or _sw_os.environ.get('DATA_DIR') or '/data') / 'switches.json'


def _sw_saved():
    try:
        saved = _sw_json.loads(_sw_file().read_text())
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def switches_doc():
    saved = _sw_saved()
    return {'contract': _SW_CONTRACT, 'switches': [
        dict(s, on=saved[s['id']] if isinstance(saved.get(s['id']), bool) else bool(s.get('default'))) for s in SWITCHES]}


def switch_on(switch_id):
    return next((s['on'] for s in switches_doc()['switches'] if s['id'] == switch_id), False)


def _sw_set(switch_id, on):
    with _sw_lock:
        ids = {s['id'] for s in SWITCHES}
        saved = {k: v for k, v in _sw_saved().items() if k in ids and isinstance(v, bool)}
        saved[switch_id] = on
        f = _sw_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + '.tmp')
        tmp.write_text(_sw_json.dumps(saved))
        _sw_os.replace(tmp, f)
    return switches_doc()


def _sw_proof(h):
    """None when this app has no platform owner-proof key, else whether the request carries a valid, unused proof."""
    key_file = _sw_os.environ.get('WIZARD_OWNER_PROOF_KEY_FILE')
    if not key_file:
        return None
    try:
        with open(key_file, 'rb') as f:
            key = f.read(33)
    except OSError:
        return False                    # a key is named but unreadable: refuse, never fall back to headers
    app = _sw_os.environ.get('WIZARD_OWNER_PROOF_APP') or ''
    values = h.headers.get_all('X-Wizard-App-Owner-Proof') or []
    m = _SW_PROOF.fullmatch(values[0].strip()) if len(values) == 1 else None
    if len(key) != 32 or not app or not m or abs(_sw_time.time() - int(m.group(1))) > 30:
        return False
    msg = '\n'.join(('wizard-app-owner-v1', app, m.group(1), m.group(2), h.command, h.path)).encode()
    if not _sw_hmac.compare_digest(_sw_hmac.new(key, msg, _sw_hashlib.sha256).hexdigest(), m.group(3)):
        return False
    now = _sw_time.monotonic()
    with _sw_lock:
        for n in [n for n, until in _sw_nonces.items() if until < now]:
            del _sw_nonces[n]
        if m.group(2) in _sw_nonces:
            return False
        _sw_nonces[m.group(2)] = now + 60
    return True


def _sw_owner(h, write):
    hd = h.headers
    if hd.get('Authorization') or hd.get('X-Wizard-Switch') != '1':
        return False
    proof = _sw_proof(h)
    if proof is not None:
        return proof
    if (hd.get('Sec-Fetch-Site') or 'same-origin').lower() not in ('same-origin', 'none'):
        return False
    host = (hd.get('Host') or '').strip().lower()
    name = host.split(']')[0] + ']' if host.startswith('[') else host.rsplit(':', 1)[0]
    if not name or name in _SW_LOCAL or '.' not in name:      # box-local and container hosts never prove the owner
        return False
    origin = hd.get('Origin')
    trusted = {o.strip() for o in (_sw_os.environ.get('WIZARD_TRUSTED_ORIGINS') or '').split(',') if o.strip()}
    if origin and _sw_urlsplit(origin).netloc.lower() != host and origin not in trusted:
        return False
    if write and not origin:
        return False
    logins = [x.strip() for x in (hd.get_all('Tailscale-User-Login') or [])]
    owners = {x.strip().lower() for x in (_sw_os.environ.get('WIZARD_OWNER_LOGINS') or '').split(',') if x.strip()}
    return len(logins) == 1 and '@' in logins[0] and (not owners or logins[0].lower() in owners)


def _sw_send(h, code, doc):
    body = _sw_json.dumps(doc).encode()
    h.send_response(code)
    h.send_header('Content-Type', 'application/json')
    h.send_header('Cache-Control', 'no-store')
    h.send_header('Content-Length', str(len(body)))
    h.end_headers()
    if h.command != 'HEAD':
        h.wfile.write(body)


def _sw_handle(h):
    """Serve /api/switches (or /<app>/api/switches) and return True; False for every other request."""
    if not _SW_ROUTE.fullmatch(_sw_urlsplit(h.path).path):
        return False
    if h.command in ('GET', 'HEAD'):
        if not _sw_owner(h, False):
            _sw_send(h, 403, {'error': "Only this Wizard's owner can see these switches.", 'code': 'owner_only'})
        else:
            _sw_send(h, 200, switches_doc())
        return True
    if not _sw_owner(h, True):
        _sw_send(h, 403, {'error': "Only this Wizard's owner can change these switches.", 'code': 'owner_only'})
        return True
    try:
        if (h.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            raise ValueError
        size = int(h.headers.get('Content-Length') or '0')
        if size <= 0 or size > 4096:
            raise ValueError
        body = _sw_json.loads(h.rfile.read(size))
        if not isinstance(body, dict) or not isinstance(body.get('id'), str) or not isinstance(body.get('on'), bool) \
                or set(body) - {'id', 'on'}:
            raise ValueError
    except (ValueError, TypeError):
        _sw_send(h, 400, {'error': 'Send JSON {"id": "...", "on": true|false}', 'code': 'invalid_input'})
        return True
    if body['id'] not in {s['id'] for s in SWITCHES}:
        _sw_send(h, 404, {'error': 'No such switch', 'code': 'unknown_switch'})
        return True
    try:
        _sw_send(h, 200, _sw_set(body['id'], body['on']))
    except OSError:
        _sw_send(h, 500, {'error': 'storage_failure'})
    return True


def wizard_switches_install(handler_cls):
    """Route the switch endpoint ahead of the app's own GET/HEAD/POST handlers."""
    for method in ('do_GET', 'do_HEAD', 'do_POST'):
        orig = getattr(handler_cls, method, None)
        if getattr(orig, '_wizard_switches', False):
            continue

        def wrapped(self, _orig=orig):
            if _sw_handle(self):
                return None
            if _orig is None:
                return self.send_error(501)
            return _orig(self)
        wrapped._wizard_switches = True
        setattr(handler_cls, method, wrapped)
    return handler_cls
# ---- end wizard.app-switches/1 ---------------------------------------------------------------------------------------

wizard_switches_install(Handler)


def forget_retired_switches():
    """Drop saved values of switches that are now always on, so switches.json holds no stale private-relay or fast-private-model entry."""
    saved = _sw_saved()
    if not any(k in saved for k in RETIRED_SWITCHES): return
    with _sw_lock:
        f = _sw_file(); tmp = f.with_name(f.name + '.tmp')
        tmp.write_text(json.dumps({k: v for k, v in saved.items() if k not in RETIRED_SWITCHES}))
        os.replace(tmp, f)


if __name__=='__main__':
    initialize()
    try: forget_retired_switches()
    except OSError: pass
    private_relay = relay.make_server(('0.0.0.0',RELAY_PORT),private_token_ok,stored)
    threading.Thread(target=private_relay.serve_forever, daemon=True).start()
    threading.Thread(target=reconcile, daemon=True).start()
    threading.Thread(target=refresh_models, daemon=True).start()
    ThreadingHTTPServer((os.environ.get('BIND','0.0.0.0'),int(PORT)),Handler).serve_forever()
