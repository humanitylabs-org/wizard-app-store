"""chatgpt-connection#22: a box that ran ChatGPT 0.3.0 keeps its app-held sign-in and private gateway on the shared
accounts page. The real pool_server over loopback HTTP, a fake ChatGPT (OAuth + backend) and a fake agent only:
no Hermes, no real login, no credentials.

Seeds `connection.json` and `gateway-token.json` exactly as 0.3.0 wrote them, then checks what the issue asks:
/api/connection connected on the same plan with no new sign-in (also when the agent can't be asked), the
gateway's models (account-gated rows included), responses and images, and that nothing of it exists without
APP_DATA_DIR (every box that never ran 0.3.0)."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2] / 'images' / 'wizard-chatgpt'
sys.path.insert(0, str(ROOT))
os.environ['WIZARD_POOL_PROVIDER'] = 'chatgpt'
spec = importlib.util.spec_from_file_location('pool_server_app_login', ROOT / 'pool_server.py')
pool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pool)
from app_login import codex, server as app_login  # noqa: E402

GATED = 'gpt-6-astra'


def jwt(claims):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return part({'alg': 'none'}) + '.' + part(claims) + '.sig'


class FakeChatGPT(BaseHTTPRequestHandler):
    state = {'refreshes': 0, 'seen': []}

    def log_message(self, *a):
        pass

    def reply(self, code, obj, kind='application/json', headers=None):
        raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.state['seen'].append(('GET', self.path, self.headers.get('Authorization'), self.headers.get('ChatGPT-Account-ID')))
        if self.path.startswith('/backend-api/codex/models'):
            return self.reply(200, {'models': [{'slug': 'gpt-5.5', 'display_name': 'GPT-5.5'},
                                               {'slug': GATED, 'display_name': 'GPT-6 Astra'}]})
        if self.path == '/backend-api/wham/usage':
            return self.reply(200, {'plan_type': 'pro', 'rate_limit': {
                'primary_window': {'used_percent': 12, 'limit_window_seconds': 18000, 'reset_at': 1900000000},
                'secondary_window': {'used_percent': 40, 'limit_window_seconds': 604800, 'reset_at': 1900500000}}})
        self.reply(404, {'error': 'nope'})

    def do_POST(self):
        n = int(self.headers.get('Content-Length', '0'))
        body = self.rfile.read(n)
        self.state['seen'].append(('POST', self.path, self.headers.get('Authorization'), body[:200]))
        if self.path == '/oauth/token':
            self.state['refreshes'] += 1
            return self.reply(200, {'access_token': jwt({'exp': time.time() + 3600, 'https://api.openai.com/auth': {'chatgpt_account_id': 'acct-1'}}),
                                    'refresh_token': 'FAKE-ROTATED-%d' % self.state['refreshes']})
        if self.path == '/backend-api/codex/responses':
            done = json.dumps({'type': 'response.completed', 'response': {'model': json.loads(body).get('model'), 'usage': {}}})
            sse = b'data: {"type":"response.output_text.delta","delta":"hi"}\n\ndata: ' + done.encode() + b'\n\n'
            return self.reply(200, sse, 'text/event-stream', {'x-codex-primary-used-percent': '12'})
        if self.path == '/backend-api/codex/realtime/calls':
            self.state['realtime'] = {'accept': self.headers.get('Accept'), 'account': self.headers.get('ChatGPT-Account-ID'),
                                      'auth': self.headers.get('Authorization'), 'body': json.loads(body)}
            return self.reply(201, b'v=0 answer', 'application/sdp', {'Location': '/v1/realtime/calls/rtc_test1'})
        if self.path == '/backend-api/codex/images/generations':
            return self.reply(200, {'data': [{'b64_json': 'iVBORw0KGgo='}]}, headers={'x-codex-imagegen-request-id': 'img-1'})
        self.reply(404, {'error': 'nope'})


class AppLoginPoolTests(unittest.TestCase):
    def setUp(self):
        FakeChatGPT.state = {'refreshes': 0, 'seen': []}
        self.upstream = ThreadingHTTPServer(('127.0.0.1', 0), FakeChatGPT)
        threading.Thread(target=self.upstream.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % self.upstream.server_port
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir(mode=0o700)
        # Exactly what a signed-in 0.3.0 left in its app-data folder.
        self.access = jwt({'exp': time.time() + 3600, 'https://api.openai.com/auth': {'chatgpt_account_id': 'acct-1'}})
        (self.data / 'connection.json').write_text(json.dumps({'status': 'connected', 'access_token': self.access,
            'refresh_token': 'FAKE-REFRESH-0', 'expires_at': time.time() + 3600, 'last_refresh': time.time()}))
        (self.data / 'gateway-token.json').write_text(json.dumps({'token': 'local-gateway-bearer-from-0.3.0'}))
        (self.data / 'registration.json').write_text(json.dumps({'status': 'registered'}))
        for p in self.data.iterdir():
            p.chmod(0o600)
        os.environ['APP_DATA_DIR'] = str(self.data)
        app_login.OWNER = codex.Connection(self.data, base, base + '/backend-api')
        pool.APP_LOGIN_CACHE.update(at=0.0, value=None)
        pool.PASSWORD = ''
        self.agent_rows = None   # None: the agent can't be asked (alongside box without a host dashboard)

        test = self

        class Agent:
            @staticmethod
            def accounts(provider):
                if test.agent_rows is None:
                    raise pool.BridgeError()
                return {'owner': 'hermes', 'provider': provider, 'name': 'ChatGPT', 'accounts': json.loads(json.dumps(test.agent_rows)),
                        'actions': {'add': True}, 'management': {'contract': 'wizard.account-management/1', 'status': 'available'}}

            @staticmethod
            def request(provider, suffix, body=None):
                raise AssertionError('no account change expected')
        pool.Hermes = Agent
        self.server = pool.Server(('127.0.0.1', 0), pool.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.upstream.shutdown()
        self.upstream.server_close()
        os.environ.pop('APP_DATA_DIR', None)
        app_login.OWNER = None
        self.tmp.cleanup()

    def call(self, path, body=None, headers=None, method=None):
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.setdefault('Content-Type', 'application/json')
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.server.server_port, path), data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def bearer(self):
        return {'Authorization': 'Bearer local-gateway-bearer-from-0.3.0'}

    def test_connection_stays_connected_on_the_same_plan_without_the_agent(self):
        code, raw, _ = self.call('/api/connection')
        out = json.loads(raw)
        self.assertEqual(code, 200)
        self.assertEqual(out['contract'], 'wizard.ai-connection/2')
        self.assertEqual(out['status'], 'connected', out)
        self.assertEqual(out['plan'], 'pro')
        self.assertEqual(out['accounts'][0]['id'], 'legacy-chatgpt')
        self.assertEqual([l['label'] for l in out['usage']['limits']], ['Session', 'Weekly'])
        self.assertIn(GATED, [m['id'] for m in out['models']])
        self.assertNotIn('local-gateway-bearer', raw.decode())
        self.assertNotIn('FAKE-REFRESH', raw.decode())
        self.assertNotIn(self.access, raw.decode())
        # No new sign-in: the saved chain was used as is (nothing refreshed, nothing rewritten).
        self.assertEqual(FakeChatGPT.state['refreshes'], 0)
        self.assertEqual(json.loads((self.data / 'connection.json').read_text())['refresh_token'], 'FAKE-REFRESH-0')

    def test_router_calls_use_the_app_held_sign_in_when_the_agent_dashboard_is_missing(self):
        # wizard-thai#4: Hermes runs on the host (alongside box), so there is no hermes-agent:9119. The models this
        # connection lists (realtime voice included) are the ones its router calls can open, with this sign-in.
        out = json.loads(self.call('/api/connection')[1])
        self.assertIn({'id': 'gpt-realtime', 'label': 'GPT Realtime (voice)', 'tier': 'standard', 'abilities': ['realtime_voice']}, out['models'])
        self.assertIn(GATED, [m['id'] for m in out['models']])
        code, raw, _ = self.call('/api/realtime/calls', {'model': 'gpt-realtime', 'sdp': 'v=0 offer', 'session': {'instructions': 'x'}},
                                 {'X-Wizard-Grant': 'router-grant'})
        self.assertEqual((code, json.loads(raw)), (201, {'sdp': 'v=0 answer', 'call_id': 'rtc_test1'}))
        seen = FakeChatGPT.state['realtime']
        self.assertEqual(seen['body'], {'sdp': 'v=0 offer', 'session': {'instructions': 'x', 'type': 'realtime', 'model': 'gpt-realtime'}})
        self.assertEqual((seen['auth'], seen['account'], seen['accept']), ('Bearer ' + self.access, 'acct-1', 'application/sdp'))
        self.assertNotIn(self.access, raw.decode())
        code, raw, _ = self.call('/api/infer', {'model': 'gpt-5.5', 'messages': [{'role': 'user', 'content': 'hi'}]})
        self.assertEqual(code, 200, raw)
        self.assertIn(b'"type": "delta", "text": "hi"', raw)
        self.assertIn(b'"type": "done"', raw)
        # Browsers and unknown contracts are refused before anything reaches ChatGPT.
        self.assertEqual(self.call('/api/realtime/calls', {'model': 'gpt-realtime', 'sdp': 'v=0 offer', 'session': {}},
                                   {'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.call('/api/realtime/calls', {'model': 'gpt-5.5', 'sdp': 'v=0 offer', 'session': {}})[0], 400)

    def test_repeated_connection_reads_list_each_model_once(self):
        # wizard-thai#4: on a box with Hermes on the host, every /api/connection read added gpt-realtime and
        # gpt-realtime-mini again to the cached catalogue (21 -> 23 -> 25), and the Router refuses repeated ids.
        reads = [[m['id'] for m in json.loads(self.call('/api/connection')[1])['models']] for _ in range(5)]
        for ids in reads:
            self.assertEqual(len(ids), len(set(ids)), ids)
            self.assertEqual(ids, reads[0])
        self.assertEqual(reads[0].count('gpt-realtime'), 1)
        self.assertEqual(reads[0].count('gpt-realtime-mini'), 1)

    def test_a_reachable_agent_dashboard_keeps_the_router_calls(self):
        with mock.patch.object(pool.owner.Hermes, 'configured', return_value=True), mock.patch.object(pool.owner, 'reachable', return_value=True):
            self.assertIsNone(pool.owner.held_signin())
        self.assertIsNotNone(pool.owner.held_signin())
        (self.data / 'connection.json').write_text(json.dumps({'status': 'expired'}))
        self.assertIsNone(pool.owner.held_signin())

    def test_agent_rows_follow_and_the_gateway_bearer_row_folds_in(self):
        self.agent_rows = [
            {'id': 'gw', 'name': 'wizard-chatgpt', 'status': 'ready', 'credentials': [{'id': 'c0', 'name': 'wizard-chatgpt', 'managed': False}], 'priority': 0},
            {'id': 'a1', 'name': 'openai-codex-oauth-1', 'email': 'o***@e***', 'status': 'ready', 'plan': 'plus',
             'credentials': [{'id': 'c1', 'name': 'openai-codex-oauth-1', 'managed': True}], 'actions': {'remove': True, 'reconnect': True}, 'priority': 1}]
        code, raw, _ = self.call('/api/accounts')
        out = json.loads(raw)
        self.assertEqual(code, 200)
        self.assertEqual([a['id'] for a in out['accounts']], ['legacy-chatgpt', 'a1'])
        held = out['accounts'][0]
        self.assertEqual((held['status'], held['plan'], held['priority']), ('connected', 'pro', 0))
        self.assertEqual(held['actions'], {'reconnect': False, 'remove': False, 'prefer': False})
        self.assertEqual(out['appLogin']['page'], 'chatgpt-login/')
        self.assertTrue(out['accounts'][1]['actions']['remove'])   # the agent's own sign-ins keep Reconnect / Remove

    def test_gateway_serves_models_responses_and_images_with_the_saved_bearer(self):
        code, raw, _ = self.call('/v1/models', headers=self.bearer())
        self.assertEqual(code, 200, raw)
        out = json.loads(raw)
        self.assertIn(GATED, [m['id'] for m in out['data']])
        self.assertIn(GATED, [m['slug'] for m in out['models']])
        code, raw, headers = self.call('/v1/responses', {'model': 'gpt-5.5', 'input': 'hi', 'max_output_tokens': 9}, self.bearer())
        self.assertEqual(code, 200)
        self.assertEqual(headers['Content-Type'], 'text/event-stream')
        self.assertIn(b'response.completed', raw)
        posted = [s for s in FakeChatGPT.state['seen'] if s[1] == '/backend-api/codex/responses'][0]
        self.assertEqual(posted[2], 'Bearer ' + self.access)   # the app's own login reaches ChatGPT, never the local bearer
        code, raw, headers = self.call('/v1/images/generations', {'model': 'gpt-image-1', 'prompt': 'a cat'}, self.bearer())
        self.assertEqual(code, 200, raw)
        self.assertEqual(json.loads(raw)['data'][0]['b64_json'], 'iVBORw0KGgo=')
        self.assertEqual(headers['x-codex-imagegen-request-id'], 'img-1')

    def test_gateway_refuses_without_the_bearer_and_from_browsers(self):
        self.assertEqual(self.call('/v1/models')[0], 401)
        self.assertEqual(self.call('/v1/models', headers={'Authorization': 'Bearer wrong'})[0], 401)
        self.assertEqual(self.call('/v1/models', headers={**self.bearer(), 'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.call('/v1/models', headers={**self.bearer(), 'X-Forwarded-For': '1.2.3.4'})[0], 403)
        self.assertEqual(self.call('/v1/anything', headers=self.bearer())[0], 404)
        self.assertFalse([s for s in FakeChatGPT.state['seen'] if s[1] != '/backend-api/codex/models'])

    def test_sign_in_page_is_mounted_but_not_the_router(self):
        code, raw, _ = self.call('/chatgpt-login/')
        self.assertEqual(code, 200)
        self.assertIn(b'ChatGPT', raw)
        code, raw, _ = self.call('/chatgpt-login/api/accounts')
        self.assertEqual((code, json.loads(raw)['accounts'][0]['status']), (200, 'connected'))
        self.assertEqual(self.call('/chatgpt-login/app.js')[0], 200)
        self.assertEqual(self.call('/chatgpt-login/v1/models', headers=self.bearer())[0], 404)
        self.assertEqual(self.call('/chatgpt-login/api/infer', {'model': 'x', 'messages': []})[0], 404)
        # Owner actions need the page's own header (the 0.3.0 CSRF rule).
        self.assertEqual(self.call('/chatgpt-login/api/chatgpt/logout', {})[0], 403)
        self.assertTrue((self.data / 'connection.json').exists())

    def test_disconnect_on_its_page_removes_the_row(self):
        app_login.HERMES_PASSWORD = ''
        code, raw, _ = self.call('/chatgpt-login/api/chatgpt/logout', {}, {'X-Wizard-Request': '1'})
        self.assertEqual(code, 200, raw)
        self.assertFalse((self.data / 'connection.json').exists())
        self.agent_rows = []
        out = json.loads(self.call('/api/accounts')[1])
        self.assertEqual(out['accounts'], [])
        self.assertNotIn('appLogin', out)
        self.assertEqual(self.call('/v1/models', headers=self.bearer())[0], 401)

    def test_nothing_of_it_without_app_data(self):
        os.environ.pop('APP_DATA_DIR')
        self.agent_rows = [{'id': 'a1', 'name': 'x', 'status': 'ready', 'credentials': [{'id': 'c1', 'managed': True}]}]
        out = json.loads(self.call('/api/accounts')[1])
        self.assertEqual([a['id'] for a in out['accounts']], ['a1'])
        self.assertNotIn('appLogin', out)
        self.assertEqual(self.call('/v1/models', headers=self.bearer())[0], 404)
        self.assertEqual(self.call('/chatgpt-login/')[0], 404)
        self.assertEqual(FakeChatGPT.state['seen'], [])

    def test_nothing_of_it_on_a_wizard_that_never_ran_0_3_0(self):
        # Every box gets the data folder with this release; only a 0.3.0 one has anything in it.
        empty = Path(self.tmp.name) / 'empty'
        empty.mkdir()
        os.environ['APP_DATA_DIR'] = str(empty)
        self.agent_rows = []
        out = json.loads(self.call('/api/accounts')[1])
        self.assertEqual(out['accounts'], [])
        self.assertEqual(self.call('/v1/models', headers=self.bearer())[0], 404)
        self.assertEqual(self.call('/chatgpt-login/')[0], 404)
        self.assertEqual(list(empty.iterdir()), [])

    def test_expired_sign_in_says_so_and_links_its_own_page(self):
        (self.data / 'connection.json').write_text(json.dumps({'status': 'expired'}))
        self.agent_rows = []
        out = json.loads(self.call('/api/connection')[1])
        self.assertEqual(out['status'], 'expired')
        self.assertEqual(out['accounts'][0]['id'], 'legacy-chatgpt')
        page = (ROOT / 'pool-static' / 'app.js').read_text()
        self.assertIn("a?.source === 'legacy-chatgpt'", page)
        self.assertIn("'chatgpt-login/'", page)


if __name__ == '__main__':
    unittest.main()
