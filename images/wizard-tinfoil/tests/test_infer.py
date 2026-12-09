"""POST /api/infer: stateless fast-model calls for AI Look up (wizard-agent-service#885). Transport doubles only."""
import importlib.util
import hashlib
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('infer_server', ROOT / 'app/server.py')
s = importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
KEY = 'synthetic-test-key-not-a-real-secret'
GRANT = 'g' * 64
OTHER = 'o' * 64
MODELS = ['deepseek-v4-1-flash', 'glm-5-3', 'kimi-k3', 'nomic-embed-text']


def chunk(text, model='deepseek-v4-1-flash'):
    return 'data: ' + json.dumps({'model': model, 'choices': [{'delta': {'content': text}}]}) + '\n\n'


SSE = chunk('A word ') + 'data: ' + json.dumps({'choices': [{'delta': {'reasoning_content': 'hidden'}}]}) + '\n\n' + chunk('in context.') + 'data: [DONE]\n\n'


class InferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(); s.DATA = Path(cls.temp.name); s.initialize()
        cls.http = s.ThreadingHTTPServer(('127.0.0.1', 0), s.Handler)
        cls.port = cls.http.server_address[1]; cls.base = f'http://127.0.0.1:{cls.port}'
        s.HOSTS.add(f'127.0.0.1:{cls.port}'); s.ORIGINS.add(cls.base)
        s.GRANTS_FILE = str(Path(cls.temp.name) / 'grants.json')
        Path(s.GRANTS_FILE).write_text(json.dumps({'incoming': [{'from': 'host:agent-service', 'sha256': hashlib.sha256(GRANT.encode()).hexdigest()},
                                                                {'from': 'wisdom', 'sha256': hashlib.sha256(OTHER.encode()).hexdigest()}]}))
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls): cls.http.shutdown(); cls.http.server_close(); cls.temp.cleanup()

    def setUp(self):
        s.atomic('connection.json', {'key': KEY, 'models': MODELS, 'verifiedAt': 't', 'agent': 'registered'})

    def post(self, body, headers=None):
        h = {'Content-Type': 'application/json', 'Accept': 'text/event-stream', 'X-Wizard-Grant': GRANT}; h.update(headers or {})
        req = urllib.request.Request(self.base + '/api/infer', data=json.dumps(body).encode(), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, r.headers.get('Content-Type'), r.read().decode()
        except urllib.error.HTTPError as e: return e.code, e.headers.get('Content-Type'), e.read().decode()

    def ask(self, **extra):
        return {'model': 'deepseek-v4-1-flash', 'system': 'Explain briefly.', 'max_tokens': 1024,
                'messages': [{'role': 'user', 'content': 'Explain "idempotent" in: retries are idempotent.'}], **extra}

    def test_connection_is_contract_2_with_a_fast_model(self):
        st = s.status()
        self.assertEqual(st['contract'], 'wizard.ai-connection/2')
        self.assertEqual([m['id'] for m in st['models'] if m['tier'] == 'fast'], ['deepseek-v4-1-flash'])
        self.assertNotIn('nomic-embed-text', [m['id'] for m in st['models']])
        self.assertEqual(s.fast_model(['kimi-k3', 'gpt-oss-120b']), 'gpt-oss-120b')
        self.assertIsNone(s.fast_model(['kimi-k3']))

    def test_answers_sse_with_content_only_and_the_asked_model(self):
        seen = []
        def worker(action, key, payload): seen.append((action, key, payload)); return {'sse': SSE}
        with patch.object(s, 'worker', side_effect=worker):
            code, kind, text = self.post(self.ask())
        self.assertEqual(code, 200); self.assertTrue(kind.startswith('text/event-stream'))
        frames = [json.loads(f.split('data: ', 1)[1]) for f in text.strip().split('\n\n')]
        self.assertEqual(frames[-1], {'type': 'done', 'model': 'deepseek-v4-1-flash', 'text': 'A word in context.'})
        self.assertNotIn('hidden', text); self.assertNotIn(KEY, text)
        action, key, payload = seen[0]
        self.assertEqual((action, key), ('infer', KEY))
        self.assertEqual(payload['messages'][0], {'role': 'system', 'content': 'Explain briefly.'})
        self.assertEqual(set(payload), {'model', 'messages', 'max_tokens', 'stream'})  # no tools, no history beyond the call

    def test_refuses_other_models_tools_and_big_calls(self):
        with patch.object(s, 'worker', side_effect=AssertionError('must not run')):
            for body in (self.ask(model='kimi-k3'), self.ask(tools=[]), self.ask(max_tokens=4096), self.ask(stream=False),
                         self.ask(messages=[{'role': 'system', 'content': 'x'}]), self.ask(messages=[])):
                self.assertEqual(self.post(body)[0], 400, body)

    def test_box_only(self):
        with patch.object(s, 'worker', side_effect=AssertionError('must not run')):
            for header in ({'X-Wizard-Grant': ''}, {'X-Wizard-Grant': OTHER}, {'X-Wizard-Grant': 'x' * 64}, {'Origin': self.base}, {'Tailscale-User-Login': 'a@b.c'}, {'X-Forwarded-For': '1.2.3.4'}, {'Host': 'evil.invalid'}):
                self.assertEqual(self.post(self.ask(), header)[0], 403, header)

    def test_no_grants_file_refuses(self):
        saved = s.GRANTS_FILE; s.GRANTS_FILE = str(Path(self.temp.name) / 'missing.json')
        try:
            with patch.object(s, 'worker', side_effect=AssertionError('must not run')):
                self.assertEqual(self.post(self.ask())[0], 403)
        finally: s.GRANTS_FILE = saved

    def test_not_connected_reads_signed_out(self):
        (s.DATA / 'connection.json').unlink()
        code, _, text = self.post(self.ask())
        self.assertEqual((code, json.loads(text)['code']), (401, 'signed_out'))

    def test_provider_failures_name_a_code_without_secrets(self):
        for error, want in ((ValueError(KEY), (502, 'provider_error')), (subprocess.TimeoutExpired('x', 1), (504, 'unreachable'))):
            with patch.object(s, 'worker', side_effect=error):
                code, _, text = self.post(self.ask())
            self.assertEqual((code, json.loads(text)['code']), want); self.assertNotIn(KEY, text)
        with patch.object(s, 'worker', return_value={'sse': 'data: [DONE]\n\n'}):
            self.assertEqual(self.post(self.ask())[0], 502)


if __name__ == '__main__':
    unittest.main()
