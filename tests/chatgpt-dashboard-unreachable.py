"""chatgpt-connection#24: on a box whose agent dashboard can't be reached (no Hermes Agent app, an alongside box not
re-pointed), /api/connection and /api/accounts answer from the app-held ChatGPT sign-in in under a second.

The real pool_server, pool_client and server.py over loopback HTTP, a fake ChatGPT and a dashboard name whose lookup
hangs for 5 s before it fails (what Docker's resolver does for `hermes-agent` on such a box). No Hermes, no real login.
Before the fix every dashboard call paid the 5 s again: /api/accounts took 5 s and /api/connection 10 s."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / 'images' / 'wizard-chatgpt'
sys.path.insert(0, str(ROOT))
os.environ['WIZARD_POOL_PROVIDER'] = 'chatgpt'
os.environ['WIZARD_CHATGPT_HERMES_URL'] = 'http://hermes-agent:9119'
os.environ['WIZARD_CHATGPT_HERMES_PASSWORD'] = 'dashboard-password'

SLOW_NAME = 'hermes-agent'
AGENT = {'up': False}   # True: the name resolves to this machine (the dashboard came back)
real_getaddrinfo = socket.getaddrinfo


def slow_getaddrinfo(host, *args, **kwargs):
    if host == SLOW_NAME:
        if AGENT['up']:
            return real_getaddrinfo('127.0.0.1', *args, **kwargs)
        time.sleep(5)
        raise socket.gaierror(socket.EAI_AGAIN, 'Try again')
    return real_getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = slow_getaddrinfo

spec = importlib.util.spec_from_file_location('pool_server_unreachable', ROOT / 'pool_server.py')
pool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pool)
import pool_client  # noqa: E402
from app_login import codex, server as app_login  # noqa: E402


def jwt(claims):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return part({'alg': 'none'}) + '.' + part(claims) + '.sig'


class FakeChatGPT(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith('/backend-api/codex/models'):
            return self.reply({'models': [{'slug': 'gpt-5.5', 'display_name': 'GPT-5.5'}]})
        if self.path == '/backend-api/wham/usage':
            return self.reply({'plan_type': 'prolite', 'rate_limit': {
                'primary_window': {'used_percent': 12, 'limit_window_seconds': 18000, 'reset_at': 1900000000}}})
        self.send_error(404)


class FakeDashboard(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.reply({'ok': True})

    def do_GET(self):
        if self.path.startswith('/api/plugins/wizard-os/provider-accounts/chatgpt'):
            return self.reply({'owner': 'hermes', 'provider': 'chatgpt', 'name': 'ChatGPT', 'accounts': [],
                               'actions': {'add': True}, 'management': {'contract': 'wizard.account-management/1', 'status': 'available'}})
        self.send_error(404)


class DashboardUnreachableTests(unittest.TestCase):
    def setUp(self):
        self.upstream = ThreadingHTTPServer(('127.0.0.1', 0), FakeChatGPT)
        threading.Thread(target=self.upstream.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % self.upstream.server_port
        self.tmp = tempfile.TemporaryDirectory()
        data = Path(self.tmp.name)
        (data / 'connection.json').write_text(json.dumps({'status': 'connected', 'refresh_token': 'FAKE-REFRESH-0',
            'access_token': jwt({'exp': time.time() + 3600, 'https://api.openai.com/auth': {'chatgpt_account_id': 'acct-1'}}),
            'expires_at': time.time() + 3600, 'last_refresh': time.time()}))
        (data / 'gateway-token.json').write_text(json.dumps({'token': 'local-gateway-bearer'}))
        os.environ['APP_DATA_DIR'] = str(data)
        app_login.OWNER = codex.Connection(data, base, base + '/backend-api')
        pool.APP_LOGIN_CACHE.update(at=0.0, value=None)
        pool.PASSWORD = ''
        getattr(pool_client, '_REACH', {}).clear()
        pool_client.Hermes.opener = None
        pool.owner.Hermes.opener = None
        self.set_dashboard('http://hermes-agent:9119')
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

    def set_dashboard(self, url):
        os.environ['WIZARD_CHATGPT_HERMES_URL'] = url
        pool.owner.HERMES_URL = url

    def timed(self, path):
        start = time.monotonic()
        with urllib.request.urlopen('http://127.0.0.1:%d%s' % (self.server.server_port, path), timeout=30) as r:
            out = json.loads(r.read())
        return time.monotonic() - start, out

    def test_status_answers_in_under_a_second_when_the_dashboard_name_hangs(self):
        for i in range(10):
            took, out = self.timed('/api/connection')
            self.assertLess(took, 1.0, 'poll %d took %.2f s' % (i, took))
            self.assertEqual(out['status'], 'connected', out)
            self.assertEqual(out['plan'], 'prolite')
            self.assertEqual(out['accounts'][0]['id'], 'legacy-chatgpt')
        took, out = self.timed('/api/accounts')
        self.assertLess(took, 1.0)
        self.assertEqual(out['accounts'][0]['status'], 'connected')
        self.assertEqual(out['error']['code'], 'unreachable')

    def test_status_answers_in_under_a_second_when_the_dashboard_refuses(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        self.set_dashboard('http://127.0.0.1:%d' % port)
        for _ in range(3):
            took, out = self.timed('/api/connection')
            self.assertLess(took, 1.0)
            self.assertEqual(out['status'], 'connected', out)

    def test_dashboard_found_again_once_it_is_back(self):
        self.timed('/api/connection')
        dashboard = ThreadingHTTPServer(('127.0.0.1', 0), FakeDashboard)
        threading.Thread(target=dashboard.serve_forever, daemon=True).start()
        try:
            self.set_dashboard('http://127.0.0.1:%d' % dashboard.server_port)
            took, out = self.timed('/api/accounts')
            self.assertLess(took, 1.0)
            self.assertNotIn('error', out)            # the agent answered: no "unreachable" any more
            self.assertEqual(out['management']['status'], 'available')
        finally:
            dashboard.shutdown()
            dashboard.server_close()

    def test_the_same_dashboard_is_found_again_after_a_failed_check_lapses(self):
        dashboard = ThreadingHTTPServer(('127.0.0.1', 0), FakeDashboard)
        threading.Thread(target=dashboard.serve_forever, daemon=True).start()
        old = pool_client.REACH_DOWN
        pool_client.REACH_DOWN = 0.5
        try:
            self.set_dashboard('http://hermes-agent:%d' % dashboard.server_port)
            took, out = self.timed('/api/accounts')
            self.assertLess(took, 1.0)
            self.assertEqual(out['error']['code'], 'unreachable')
            time.sleep(5.2)   # the background lookup ends and records the failure
            self.assertIs(pool_client._REACH[('hermes-agent', dashboard.server_port)]['ok'], False)
            AGENT['up'] = True
            time.sleep(0.6)   # the remembered failure lapses
            took, out = self.timed('/api/accounts')
            self.assertNotIn('error', out)
            self.assertEqual(out['management']['status'], 'available')
        finally:
            AGENT['up'] = False
            pool_client.REACH_DOWN = old
            dashboard.shutdown()
            dashboard.server_close()

    def test_a_caller_that_hung_up_logs_no_traceback(self):
        import io
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                raise BrokenPipeError(32, 'Broken pipe')
            except BrokenPipeError:
                self.server.handle_error(None, ('127.0.0.1', 1))
        self.assertEqual(err.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
