"""Controlled transport doubles. These tests are NOT enclave security proof."""
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
s=load('connection_server',ROOT/'app/server.py')
p=load('provider_worker',ROOT/'app/provider.py')
KEY='synthetic-test-key-not-a-real-secret'
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();s.DATA=Path(cls.temp.name);s.initialize()
        cls.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
        cls.port=cls.http.server_address[1];cls.base=f'http://127.0.0.1:{cls.port}'
        s.HOSTS.add(f'127.0.0.1:{cls.port}');s.ORIGINS.add(cls.base)
        threading.Thread(target=cls.http.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):cls.http.shutdown();cls.http.server_close();cls.temp.cleanup()
    def call(self,path,body=None,headers=None):
        h={'Content-Type':'application/json','Origin':self.base,'X-Wizard-Request':'1'};h.update(headers or {})
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=h)
        try:
            with urllib.request.urlopen(req,timeout=5) as r:return r.status,r.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    def test_01_connect_persist_error_disconnect(self):
        with patch.object(s,'worker',return_value={'models':['test-model'],'verifiedAt':'2026-10-19T00:00:00+00:00'}):
            code,body=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200);self.assertNotIn(KEY.encode(),body)
            self.assertTrue(json.loads(body)['credentialStored']);self.assertEqual(json.loads(body)['status'],'not_connected')
        file=s.DATA/'connection.json';before=file.read_bytes();self.assertEqual(file.stat().st_mode&0o777,0o600)
        self.assertEqual(s.DATA.stat().st_mode&0o777,0o700)
        # Reload service module simulates process restart with the same data.
        other=load('restarted',ROOT/'app/server.py');other.DATA=s.DATA
        self.assertTrue(other.status()['credentialStored'])
        with patch.object(s,'worker',side_effect=ValueError(KEY)):
            code,body=self.call('/api/connect',{'apiKey':KEY+'bad'});self.assertEqual(code,400);self.assertNotIn(KEY.encode(),body)
            self.assertEqual(file.read_bytes(),before)
        old=(s.DATA/'gateway-token.json').read_bytes()
        self.assertEqual(self.call('/api/disconnect',{})[0],200)
        self.assertFalse(file.exists());self.assertEqual(old,(s.DATA/'gateway-token.json').read_bytes())
        self.assertEqual(other.status()['status'],'not_connected')
    def test_02_guards(self):
        for header in ['tailscale-user-login','x-forwarded-for','forwarded','x-real-ip','cf-ray']:
            for path in ['/mcp','/api/connection','/v1/models']:
                self.assertEqual(self.call(path,{'id':1,'method':'tools/list'} if path=='/mcp' else None,{header:'test'})[0],403)
        self.assertEqual(self.call('/api/disconnect',{}, {'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.call('/api/disconnect',{}, {'Host':'evil.invalid'})[0],403)
        self.assertEqual(self.call('/api/disconnect',{}, {'Origin':''})[0],403)
        self.assertEqual(self.call('/api/disconnect',{}, {'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.call('/v1/models',None,{'Origin':''})[0],401)
        self.assertEqual(self.call('/api/status',None,{'Tailscale-User-Login':'owner-test'})[0],200)
        self.assertEqual(self.call('/api/status',None,{'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.call('/connection.json')[0],404)
    def test_02b_network_reads_need_the_owner(self):
        # Through Tailscale Serve every /api/* read (status, key hints, billing, apps) used to answer any tailnet caller.
        for h in ({'X-Forwarded-For':'100.64.0.9'},{'Tailscale-User-Name':'Guest'},{'Forwarded':'for=1.2.3.4'},{'X-Real-IP':'1.2.3.4'},{'cf-connecting-ip':'1.2.3.4'}):
            self.assertEqual(self.call('/api/status',None,h)[0],403,h)
        with patch.object(s,'OWNERS',{'owner@example.com'}):
            for login in ('stranger@example.com','other@example.com'):
                self.assertEqual(self.call('/api/status',None,{'Tailscale-User-Login':login,'X-Forwarded-For':'100.64.0.9'})[0],403,login)
                self.assertEqual(self.call('/api/admin-key/remove',{},{'Tailscale-User-Login':login,'X-Forwarded-For':'100.64.0.9'})[0],403,login)
            code,b=self.call('/api/status',None,{'Tailscale-User-Login':'Owner@Example.com','X-Forwarded-For':'100.64.0.9'})
            self.assertEqual(code,200);self.assertEqual(json.loads(b)['provider'],'tinfoil')
        # The box itself (the Agent Service, agents, the app's checks) carries no network headers and is unchanged.
        self.assertEqual(self.call('/api/status')[0],200)
        self.assertEqual(self.call('/api/connection')[0],200)
    def test_03_mcp_and_gateway(self):
        code,b=self.call('/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/list'});self.assertEqual(code,200)
        self.assertEqual([t['name'] for t in json.loads(b)['result']['tools']],['billing_summary','connection_status'])
        code,b=self.call('/mcp',{'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'connection_status'}});self.assertEqual(code,200);self.assertNotIn(KEY.encode(),b)
        token=json.loads((s.DATA/'gateway-token.json').read_text())['token'];h={'Origin':'','Authorization':'Bearer '+token}
        self.assertEqual(self.call('/v1/models',None,h)[0],200)
        self.assertEqual(self.call('/v1/chat/completions',{'model':'test-model','messages':[]},h)[0],409)
        s.atomic('connection.json',{'key':KEY,'models':['test-model'],'verifiedAt':'test'})
        with patch.object(s,'worker',return_value={'object':'chat.completion','choices':[]}):
            self.assertEqual(self.call('/v1/chat/completions',{'model':'test-model','messages':[{'role':'user','content':'synthetic'}]},h)[0],200)
            self.assertTrue(s.status()['credentialVerified'])
            self.assertEqual(self.call('/v1/chat/completions',{'model':'test-model','messages':[{}],'base_url':'https://evil.invalid'},h)[0],400)
        with patch.object(s,'worker',return_value={'sse':'data: {"object":"chat.completion.chunk"}\n\ndata: [DONE]\n\n'}):
            code,b=self.call('/v1/chat/completions',{'model':'test-model','messages':[{'role':'user','content':'synthetic'}],'stream':True},h)
            self.assertEqual(code,200);self.assertIn(b'data: [DONE]',b)
        self.call('/api/disconnect',{})
    def test_03b_app_tokens(self):
        self.assertEqual(self.call('/api/app-tokens',{'app':'wizard-search'})[0],409)
        s.atomic('connection.json',{'key':KEY,'models':['gpt-oss-120b','nomic-embed-text'],'verifiedAt':'test','authenticated':True})
        self.assertEqual(self.call('/api/app-tokens',{'app':'Bad App'})[0],400)
        self.assertEqual(self.call('/api/app-tokens',{'app':'wizard-search'},{'Origin':''})[0],403)
        self.assertEqual(self.call('/api/app-tokens',{'app':'wizard-search'},{'Origin':'https://evil.invalid'})[0],403)
        code,b=self.call('/api/app-tokens',{'app':'wizard-search'});self.assertEqual(code,200);d=json.loads(b)
        self.assertNotIn(KEY.encode(),b);self.assertEqual(d['models'],['gpt-oss-120b']);self.assertTrue(d['baseUrl'].endswith('/v1'))
        self.assertEqual((s.DATA/'app-tokens.json').stat().st_mode&0o777,0o600)
        h={'Origin':'','Authorization':'Bearer '+d['token']}
        self.assertEqual(self.call('/v1/models',None,h)[0],200)
        self.assertEqual(s.status()['apps'],['wizard-search'])
        self.assertEqual(self.call('/v1/models',None,{'Origin':'','Authorization':'Bearer '+d['token'],'X-Forwarded-For':'1.2.3.4'})[0],403)
        self.assertEqual(self.call('/api/app-tokens/remove',{'app':'wizard-search'})[0],200)
        self.assertEqual(self.call('/v1/models',None,h)[0],401)
        self.assertEqual(s.status()['apps'],[])
        self.call('/api/disconnect',{})
    def test_04_sdk_fail_closed(self):
        calls=[]
        def blocked(**kwargs):calls.append('attestation');raise RuntimeError('simulated attestation failure')
        for action in ['verify','infer']:
            with self.assertRaises(RuntimeError):p.run(action,{'key':KEY,'payload':{'model':'test-model','messages':[]}},factory=blocked)
        self.assertEqual(calls,['attestation','attestation'])
    def test_05_sdk_verified_transport_used(self):
        from types import SimpleNamespace as NS
        events=[]
        class Client:
            def __init__(self,**kw):
                events.append('verified-constructor')
                self.client=NS(models=NS(list=lambda: NS(data=[NS(id='test-model')])),close=lambda: events.append('close'))
                self.chat=NS(completions=NS(create=lambda **kw: NS(model_dump=lambda **kw:{'object':'chat.completion'})))
        v=p.run('verify',{'key':KEY},Client)
        self.assertEqual(v['models'],['test-model']); self.assertIs(v['authenticated'],True)
        self.assertEqual(p.run('infer',{'key':KEY,'payload':{'model':'test-model','messages':[]}},Client)['object'],'chat.completion')
        self.assertEqual(events,['verified-constructor','close','verified-constructor','close'])
    def test_06_real_sdk_attestation_failure_blocks_requests(self):
        try:
            import tinfoil
        except ImportError:
            self.skipTest('Run in the built image for the actual SDK test')
        with patch('tinfoil.get_router_address',return_value='synthetic.invalid'), patch('tinfoil.client.SecureClient.verify',side_effect=ValueError('controlled attestation rejection')), patch('openai.resources.chat.completions.Completions.create') as sent:
            with self.assertRaises(ValueError):
                p.run('infer',{'key':KEY,'payload':{'model':'test-model','messages':[{'role':'user','content':'synthetic'}]}})
            sent.assert_not_called()

    def test_07_connect_registers_agent_model_without_upstream_key(self):
        calls=[]
        def fake(method,path,body=None,timeout=40):
            if method=='GET':return {'provider':'claude-subscription-directsdk-experimental','model':'claude-opus-5-5'}
            calls.append((method,path,body));return {}
        models=['deepseek-v4-1-flash','glm-5-3','kimi-k3','nomic-embed-text','whisper-large-v3-turbo','websearch']
        with patch.object(s,'worker',return_value={'models':models,'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
            code,b=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200)
            self.assertEqual(json.loads(b)['chatIntegration'],'registered')
        (m,path,body),=calls
        self.assertEqual((m,path),('POST','/api/providers/custom-endpoints'))
        self.assertEqual(body['model'],'kimi-k3');self.assertEqual(body['models'],['kimi-k3','glm-5-3','deepseek-v4-1-flash'])
        self.assertFalse(body['make_default']);self.assertFalse(body['discover_models'])
        token=json.loads((s.DATA/'gateway-token.json').read_text())['token']
        self.assertEqual(body['api_key'],token);self.assertNotIn(KEY,json.dumps(body))
        self.assertTrue(body['base_url'].endswith('/v1'))
        self.assertEqual(s.chat_models(models),['deepseek-v4-1-flash','glm-5-3','kimi-k3'])
        calls.clear()
        with patch.object(s,'agent_call',side_effect=fake):self.assertEqual(self.call('/api/disconnect',{})[0],200)
        self.assertEqual(calls[0][:2],('DELETE','/api/providers/custom-endpoints/wizard-tinfoil'))
    def test_07a_three_private_models_for_everyone(self):
        # wizard-tinfoil#23: approved, on for everyone: Connect registers Kimi, GLM 5.3 and DeepSeek V4.1 Flash; the
        # fast-private-model switch is gone and a saved value for it is forgotten.
        models=['deepseek-v4-1-flash','glm-5-3','kimi-k3','nomic-embed-text']
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'WIZARD_SWITCHES_DIR':d}):
            self.assertEqual(s.switches_doc()['switches'],[])
            f=Path(d)/'switches.json';f.write_text(json.dumps({'fast-private-model':False}))
            s.forget_retired_switches();self.assertEqual(json.loads(f.read_text()),{})
            calls=[]
            def fake(method,path,body=None,timeout=40):
                if method=='GET':return {'provider':'x','model':'y'}
                calls.append(body);return {}
            with patch.object(s,'worker',return_value={'models':models,'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
                code,_=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200)
                self.assertEqual(calls[-1]['models'],['kimi-k3','glm-5-3','deepseek-v4-1-flash'])
                self.assertEqual(s.stored()['picked'],['kimi-k3','glm-5-3','deepseek-v4-1-flash'])
                n=len(calls);s.reconcile();self.assertEqual(len(calls),n)  # settled: no repeat registration
                # an older box that saved two picks gets the third on its next start
                atomic_prev={**s.stored(),'picked':['kimi-k3','glm-5-3']};s.atomic('connection.json',atomic_prev)
                s.reconcile();self.assertEqual(calls[-1]['models'],['kimi-k3','glm-5-3','deepseek-v4-1-flash'])
            self.call('/api/disconnect',{})
    def test_07c_a_model_that_cannot_answer_gets_tinfoil(self):
        # wizard-ux#1749: the agent still pointed at a ChatGPT that was never signed in (or a virtual model): Connect
        # makes Tinfoil its model; so does one Hermes leaves out of its picker (not signed in). Signed in and real: kept.
        def row(**k): return {'slug':'openai-codex','models':['gpt-6.1-sol'],**k}
        for listed,want in (([row(authenticated=False)],True),([row(authenticated=True,source='virtual')],True),
                            ([row(authenticated=True)],False),([],True),
                            ([{'slug':'custom:x','is_current':True,'authenticated':True}],False)):
            calls=[]
            def fake(method,path,body=None,timeout=40):
                if method=='GET':
                    if path==s.PRIVATE_FIRST_ROUTE:raise OSError('404: older plugin, private first off')
                    if path=='/api/model/info':return {'provider':'openai-codex','model':'gpt-6.1-sol'}
                    self.assertEqual(path,'/api/model/options');return {'providers':listed}
                calls.append((method,path,body));return {}
            with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
                self.assertEqual(self.call('/api/connect',{'apiKey':KEY})[0],200)
            (m,path,body),=calls
            self.assertEqual((path,body['make_default']),('/api/providers/custom-endpoints',want),listed)
            with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_07b_fresh_agent_without_a_model_gets_tinfoil_as_its_model(self):
        # Fresh Wizard, Tinfoil chosen in the Welcome: the Hermes Agent app has no model, so its first chat failed
        # ("no model configured") although Tinfoil was listed as connected. Unreadable agent model: never default.
        for info,want in (({'provider':'','model':''},True),(OSError('down'),False)):
            calls=[]
            def fake(method,path,body=None,timeout=40):
                if method=='GET':
                    if path==s.PRIVATE_FIRST_ROUTE:raise OSError('404: older plugin, private first off')
                    self.assertIn(path,('/api/model/info','/api/model/options'))
                    if path=='/api/model/options':return {'providers':[]}
                    if isinstance(info,Exception):raise info
                    return info
                calls.append((method,path,body));return {}
            with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
                self.assertEqual(self.call('/api/connect',{'apiKey':KEY})[0],200)
            (m,path,body),=calls
            self.assertEqual((m,path,body['make_default'],body['model']),('POST','/api/providers/custom-endpoints',want,'kimi-k3'))
            with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_08_agent_unreachable_keeps_key_and_reports_it(self):
        with patch.object(s,'worker',return_value={'models':['kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=OSError('down')):
            code,b=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200)
            d=json.loads(b);self.assertTrue(d['credentialStored']);self.assertEqual(d['chatIntegration'],'unavailable')
        with patch.object(s,'agent_call',return_value={}):s.reconcile()
        self.assertEqual(s.status()['chatIntegration'],'registered')
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_09_agent_request_fields_and_kimi_effort(self):
        seen={}
        class Client:
            def __init__(self,**kw):
                from types import SimpleNamespace as NS
                self.client=NS(close=lambda:None)
                def create(**kw):seen.update(kw);return NS(model_dump=lambda **k:{'object':'chat.completion'})
                self.chat=NS(completions=NS(create=create))
        p.run('infer',{'key':KEY,'payload':{'model':'kimi-k3','messages':[{'role':'user','content':'x'}],'reasoning_effort':'medium','thinking':{'type':'enabled'}}},Client)
        self.assertEqual(seen['reasoning_effort'],'high');self.assertEqual(seen['extra_body'],{'thinking':{'type':'enabled'}});self.assertNotIn('thinking',seen)
        seen.clear();p.run('infer',{'key':KEY,'payload':{'model':'deepseek-v4-1-flash','messages':[],'reasoning_effort':'medium'}},Client)
        self.assertNotIn('reasoning_effort',seen)
        # wizard-tinfoil#54: a dated snapshot has the same quirk.
        seen.clear();p.run('infer',{'key':KEY,'payload':{'model':'deepseek-v4-1-flash-1214','messages':[],'reasoning_effort':'medium'}},Client)
        self.assertNotIn('reasoning_effort',seen)

    def test_09b_newest_deepseek_flash_snapshot(self):
        # wizard-tinfoil#54: the fast model and the DeepSeek private choice are the newest V4.1 Flash snapshot Tinfoil
        # serves, the bare id (the 1017 build) only when no snapshot is listed; the next snapshot wins on its own.
        live=['deepseek-v4-1-flash','deepseek-v4-1-flash-1214','glm-5-3','kimi-k3-1-pro','gpt-oss-120b','nomic-embed-text']
        self.assertEqual(s.fast_model(live),'deepseek-v4-1-flash-1214')
        self.assertEqual([m['id'] for m in s.model_rows(live) if m['tier']=='fast'],['deepseek-v4-1-flash-1214'])
        self.assertEqual(s.ranked(live)[:s.REGISTERED],['kimi-k3-1-pro','glm-5-3','deepseek-v4-1-flash-1214'])
        self.assertEqual(s.fast_model(['deepseek-v4-1-flash','glm-5-3']),'deepseek-v4-1-flash')
        self.assertEqual(s.fast_model(live+['deepseek-v4-1-flash-0302']),'deepseek-v4-1-flash-1214')
        self.assertEqual(s.fast_model(live+['deepseek-v4-1-flash-1230']),'deepseek-v4-1-flash-1230')
        self.assertEqual(s.fast_model(['deepseek-v4-1-flash-1214-pro','deepseek-v4-2-flash','gpt-oss-120b']),'gpt-oss-120b')
        self.assertEqual(s.ranked(['glm-5-3','deepseek-v4-1-flash-1214']),['glm-5-3','deepseek-v4-1-flash-1214'])
        # The key check's one-token probe also finds a snapshot-only catalogue's DeepSeek.
        seen={}
        class Client:
            def __init__(self,**kw):
                from types import SimpleNamespace as NS
                self.client=NS(close=lambda:None,max_retries=2,models=NS(list=lambda:NS(data=[NS(id='deepseek-v4-1-flash-1214'),NS(id='llama3-3-70b'),NS(id='nomic-embed-text')])))
                def create(**kw):seen.update(kw)
                self.chat=NS(completions=NS(create=create))
        p.run('verify',{'key':KEY},Client)
        self.assertEqual(seen['model'],'deepseek-v4-1-flash-1214')

    def test_10_private_first_connect_goes_to_the_private_agent(self):
        # wizard-os DECISIONS #115: with private first on (the Agent Service says so on the main Hermes's wizard-os
        # plugin), Connect hands Tinfoil to the private agent and adds nothing to the main Hermes.
        calls=[];state={'on':True,'ok':True}
        def fake(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':state['on']}
            if method=='GET':return {'provider':'','model':''}
            calls.append((method,path,body));return {'ok':state['ok'],'agent':'private-1'}
        with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3','websearch'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
            code,b=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200)
            self.assertEqual(json.loads(b)['chatIntegration'],'private_agent')
        (m,path,body),=calls
        self.assertEqual((m,path),('POST','/api/plugins/wizard-os/private-first/private-agent'))
        self.assertEqual(body,{'provider':'tinfoil','model':'kimi-k3','models':['kimi-k3','glm-5-3']})
        token=json.loads((s.DATA/'gateway-token.json').read_text())['token']
        self.assertNotIn(KEY,json.dumps(body));self.assertNotIn(token,json.dumps(body))
        # A refused hand-off registers nothing on the main Hermes; the next start retries.
        calls.clear();state['ok']=False
        with patch.object(s,'agent_call',side_effect=fake):s.reconcile()
        self.assertEqual(s.status()['chatIntegration'],'unavailable')
        self.assertEqual([c[1] for c in calls],['/api/plugins/wizard-os/private-first/private-agent'])
        # Switched off later: the old main-agent registration comes back on the next start.
        calls.clear();state['on']=False
        with patch.object(s,'agent_call',side_effect=fake):s.reconcile()
        self.assertEqual(s.status()['chatIntegration'],'registered')
        self.assertEqual([c[1] for c in calls],['/api/providers/custom-endpoints'])
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_10c2_a_slow_first_hand_off_waits_long_and_is_retried(self):
        # wizard-agent-service#582: a fresh box's first hand-off builds the private agent and took ~50 s, past the old
        # 40 s wait, so Tinfoil saved 'unavailable' until the next start. It now waits HANDOFF_WAIT, and a hand-off
        # that still times out is retried by itself.
        state={'slow':True};waits=[];calls=[]
        def fake(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':True}
            if method=='GET':return {'provider':'','model':''}
            calls.append(path);waits.append(timeout)
            if state['slow']:raise TimeoutError('timed out')
            return {'ok':True,'agent':'private'}
        timers=[]
        class T:
            def __init__(self,delay,fn):self.delay,self.fn=delay,fn;self.daemon=False
            def start(self):timers.append(self)
            def is_alive(self):return True   # a pending timer, and also the timer while its own run goes on
            def cancel(self):self.cancelled=True
        s.RETRY['tries']=0;s.RETRY['timer']=None
        with patch.object(s,'worker',return_value={'models':['kimi-k3','glm-5-3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake), patch.object(s.threading,'Timer',T):
            code,b=self.call('/api/connect',{'apiKey':KEY});self.assertEqual(code,200)
            self.assertEqual(json.loads(b)['chatIntegration'],'unavailable');self.assertEqual(json.loads(b)['status'],'not_connected')
            self.assertEqual(waits,[s.HANDOFF_WAIT]);self.assertGreater(s.HANDOFF_WAIT,240)
            self.assertEqual(len(timers),1);self.assertEqual(timers[0].delay,s.HANDOFF_RETRY_S)
            s.reconcile();self.assertEqual(len(timers),1)   # a start while a retry is pending adds no second timer
            # A retry that times out again schedules the next one from inside its own timer run, backing off to the cap
            # and then going on at the cap (wizard-tinfoil#35: never give up while the key is saved).
            for _ in range(8):timers[-1].fn()
            delays=[t.delay for t in timers]
            self.assertEqual(delays,[min(s.HANDOFF_RETRY_S*2**n,s.HANDOFF_RETRY_MAX_S) for n in range(9)])
            self.assertEqual(max(delays),s.HANDOFF_RETRY_MAX_S);self.assertEqual(delays[-1],s.HANDOFF_RETRY_MAX_S)
            self.assertEqual(delays,sorted(delays))
            state['slow']=False;timers[-1].fn()
            self.assertEqual(s.status()['chatIntegration'],'private_agent');self.assertEqual(s.status()['status'],'connected')
            self.assertEqual(len(timers),9)   # a hand-off that worked schedules nothing more
            self.assertEqual(s.RETRY['tries'],0);self.assertIsNone(s.RETRY['timer'])
            s.HANDED['agent']=None
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_10d_registered_box_moves_to_the_private_agent(self):
        # wizard-app-store#80: connected while private first could not be reached (wizard-agent-service#575), the box
        # stayed 'registered' on the main Hermes. Once private first answers on, the next start hands it over; a
        # refused hand-off keeps it registered. The main-agent endpoint is removed only when the Service says the
        # private agent is now the box's default (state private_agent == the agent handed to).
        calls=[];state={'on':False,'ok':True,'default':None}
        def fake(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':state['on'],'private_agent':state['default']}
            if method=='GET':return {'provider':'x','model':'y'}
            calls.append((method,path));return {'ok':state['ok'],'agent':'private-1'}
        with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
            self.assertEqual(json.loads(self.call('/api/connect',{'apiKey':KEY})[1])['chatIntegration'],'registered')
            calls.clear();s.reconcile();self.assertEqual(calls,[])  # private first still off: nothing changes
            state.update(on=True,ok=False);s.reconcile()
            self.assertEqual(calls,[('POST',s.PRIVATE_FIRST_ROUTE+'/private-agent')])
            self.assertEqual(s.status()['chatIntegration'],'registered')
            calls.clear();state.update(ok=True,default='private-1');s.reconcile()  # the Service made it the box's default
            self.assertEqual(calls,[('POST',s.PRIVATE_FIRST_ROUTE+'/private-agent'),('DELETE','/api/providers/custom-endpoints/'+s.ENDPOINT_ID)])
            self.assertEqual(s.status()['chatIntegration'],'private_agent')
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})

    def test_10e_registered_box_keeps_main_endpoint_when_main_stays_default(self):
        # wizard-app-store#80 review: on a box registered before wizard-agent-service#576 the main Hermes already has
        # Tinfoil's model, so the Service adds a plain private agent and keeps the main Hermes as the default
        # (state private_agent null). Tinfoil must keep its main-agent endpoint there, or the main agent has no model.
        for default in (None,'other-private'):
            calls=[];state={'on':False}
            def fake(method,path,body=None,timeout=40):
                if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':state['on'],'private_agent':default}
                if method=='GET':return {'provider':'custom:wizard-tinfoil','model':'kimi-k3'}
                calls.append((method,path));return {'ok':True,'agent':'private-1'}
            with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
                self.assertEqual(json.loads(self.call('/api/connect',{'apiKey':KEY})[1])['chatIntegration'],'registered')
                calls.clear();state['on']=True;s.reconcile()
                self.assertEqual(calls,[('POST',s.PRIVATE_FIRST_ROUTE+'/private-agent')])
                self.assertEqual(s.status()['chatIntegration'],'private_agent')
                # Reconnecting a registered box (picked models change path) keeps the main endpoint too.
                state['on']=False;s.reconcile();self.assertEqual(s.status()['chatIntegration'],'registered')
                calls.clear();state['on']=True
                self.assertEqual(json.loads(self.call('/api/connect',{'apiKey':KEY})[1])['chatIntegration'],'private_agent')
                self.assertNotIn(('DELETE','/api/providers/custom-endpoints/'+s.ENDPOINT_ID),calls)
            with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_10b_private_first_env_zero_never_asks(self):
        seen=[]
        def fake(method,path,body=None,timeout=40):
            seen.append(path)
            if path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':True}
            return {}
        with patch.dict(os.environ,{'WIZARD_PRIVATE_FIRST':'0'}), patch.object(s,'worker',return_value={'models':['kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
            self.assertEqual(json.loads(self.call('/api/connect',{'apiKey':KEY})[1])['chatIntegration'],'registered')
        self.assertNotIn(s.PRIVATE_FIRST_ROUTE,seen)
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_10c_unknown_answer_means_off(self):
        for answer in ({'on':True},{'schema':'wizard.private-first/1','on':'yes'},[]):
            calls=[]
            def fake(method,path,body=None,timeout=40):
                if path==s.PRIVATE_FIRST_ROUTE:return answer
                if method=='GET':return {}
                calls.append(path);return {}
            with patch.object(s,'worker',return_value={'models':['kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
                self.assertEqual(json.loads(self.call('/api/connect',{'apiKey':KEY})[1])['chatIntegration'],'registered')
            self.assertEqual(calls,['/api/providers/custom-endpoints'])
            with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})

if __name__=='__main__':unittest.main(verbosity=2)

class Billing(unittest.TestCase):
    """Optional admin key: read-only billing, never echoed, rejected keys never saved."""
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();s.DATA=Path(cls.temp.name);s.initialize()
        cls.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler);cls.port=cls.http.server_address[1];cls.base=f'http://127.0.0.1:{cls.port}'
        s.HOSTS.add(f'127.0.0.1:{cls.port}');s.ORIGINS.add(cls.base);threading.Thread(target=cls.http.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):cls.http.shutdown();cls.http.server_close();cls.temp.cleanup()
    call=Tests.call
    ADMIN='admin_synthetic-not-a-real-admin-key'
    def fake(self,key,path):
        self.paths.append(path)
        if path=='/api/auth/context':return {'context_type':'personal'}
        if path=='/api/billing/usage?time=all':return {'cost':7.25}
        if path.startswith('/api/billing/usage'):return {'cost':1.5}
        if path=='/api/billing/transactions':return {'transactions':[{'date':'2026-10-01T00:00:00Z','type':'Charge','description':'API credit purchase','amount':10,'status':'completed'},{'date':'2026-10-05T00:00:00Z','type':'Charge','description':'API credit purchase','amount':20,'status':'completed'},{'date':'2026-10-06T00:00:00Z','type':'Invoice','description':'Chat subscription','amount':20,'status':'completed'}]}
        raise AssertionError(path)
    def test_10_newest_kimi_is_the_private_default(self):
        self.assertEqual(s.ranked(['glm-5-3','kimi-k3','websearch'])[:2],['kimi-k3','glm-5-3'])
        self.assertEqual(s.ranked(['glm-5-3','kimi-k3','kimi-k3-1'])[:2],['kimi-k3-1','glm-5-3'])
        self.assertEqual(s.ranked(['kimi-k3','kimi-k3.1-pro','kimi-k3.1-pro-highspeed','glm-5-3'])[:2],['kimi-k3.1-pro','glm-5-3'])
        self.assertEqual(s.ranked(['llama3-3-70b','nomic-embed-text']),['llama3-3-70b'])
        self.assertEqual(s.ranked(['nomic-embed-text']),[])
    def test_11_new_model_on_tinfoil_reregisters_without_reconnect(self):
        calls=[]
        def fake(method,path,body=None,timeout=40):
            if method!='GET':calls.append(body)
            return {}
        with patch.object(s,'worker',return_value={'models':['glm-5-3','kimi-k3'],'verifiedAt':'t'}), patch.object(s,'agent_call',side_effect=fake):
            self.assertEqual(self.call('/api/connect',{'apiKey':KEY})[0],200)
        with patch.object(s,'agent_call',side_effect=fake):s.reconcile()
        self.assertEqual(len(calls),1)  # unchanged choices: no second registration
        conn=json.loads((s.DATA/'connection.json').read_text())
        s.atomic('connection.json',{**conn,'models':['glm-5-3','kimi-k3','kimi-k3-1']})
        with patch.object(s,'agent_call',side_effect=fake):s.reconcile()
        self.assertEqual(calls[-1]['model'],'kimi-k3-1');self.assertEqual(calls[-1]['models'],['kimi-k3-1','glm-5-3'])
        with patch.object(s,'agent_call',return_value={}):self.call('/api/disconnect',{})
    def test_billing_flow(self):
        self.paths=[]
        with patch.object(s,'admin_get',side_effect=self.fake):
            code,b=self.call('/api/admin-key',{'adminKey':self.ADMIN});self.assertEqual(code,200);self.assertNotIn(self.ADMIN.encode(),b)
            d=json.loads(b);self.assertTrue(d['adminKeyStored']);self.assertEqual(d['billing'],'ok')
            paid=d['usage']['paid'];self.assertEqual(paid['balanceMinor'],100+3000-725);self.assertEqual(paid['usedMinor'],150);self.assertEqual(paid['limitMinor'],2000)
            self.assertEqual((s.DATA/'admin.json').stat().st_mode&0o777,0o600)
            code,b=self.call('/mcp',{'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'billing_summary'}});self.assertEqual(code,200);self.assertNotIn(self.ADMIN.encode(),b)
            self.assertEqual(json.loads(b)['result']['structuredContent']['summary']['balanceMinor'],2375)
        # Only read paths are ever called with the admin key.
        self.assertTrue(all(p.startswith(('/api/auth/context','/api/billing/')) for p in self.paths),self.paths)
        for path in ['/api/status','/api/connection']:self.assertNotIn(self.ADMIN.encode(),self.call(path)[1])
        self.assertEqual(self.call('/admin.json')[0],404)
        self.assertEqual(self.call('/api/admin-key/remove',{})[0],200);self.assertFalse((s.DATA/'admin.json').exists())
        self.assertFalse(s.status()['adminKeyStored']);self.assertIsNone(s.status()['usage'])
    def test_rejected_key_not_saved(self):
        with patch.object(s,'admin_get',side_effect=PermissionError('rejected')):
            code,b=self.call('/api/admin-key',{'adminKey':self.ADMIN});self.assertEqual(code,400);self.assertNotIn(self.ADMIN.encode(),b)
        self.assertFalse((s.DATA/'admin.json').exists())
        self.assertEqual(self.call('/api/admin-key',{'adminKey':self.ADMIN},{'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.call('/api/admin-key',{'adminKey':self.ADMIN},{'X-Wizard-Request':''})[0],403)
    def test_starting_dollar_counts_before_any_topup(self):
        d=s.summarize({'cost':0.77},{'cost':0.77},{'transactions':[]})
        self.assertEqual(d['balanceMinor'],23);self.assertEqual(d['lastTopUpMinor'],100);self.assertEqual(d['periodSpendMinor'],77)
        self.assertEqual(s.summarize({'cost':0},{'cost':0},{'transactions':[]})['balanceMinor'],100)
    def test_hints_show_only_last_four(self):
        s.atomic('connection.json',{'key':KEY,'models':['m'],'verifiedAt':'t'})
        st=s.status();self.assertEqual(st['apiKeyHint'],'…'+KEY[-4:]);self.assertNotIn(KEY[:-4],json.dumps(st))
        (s.DATA/'connection.json').unlink()

class WelcomeConnectView(unittest.TestCase):
    """?connect=1 (Wizard Welcome): with no key saved the API key paste box opens by itself, focused."""
    APP=ROOT/'web/app.js'
    def test_connect_param_opens_key_box_only_without_a_key(self):
        js=self.APP.read_text()
        self.assertIn("get('connect')==='1'",js)
        self.assertIn("if(CONNECT&&!s.credentialStored)openKey('api')",js)
    @unittest.skipUnless(shutil.which('node'),'node not installed (the image has none; the store bun test runs it)')
    def test_connect_param_behaviour_in_page(self):
        def run(search,stored):
            out=subprocess.run(['node',str(ROOT/'tests/view_harness.cjs'),str(self.APP),search,
                json.dumps({'status':'not_connected','credentialStored':stored})],capture_output=True,text=True,timeout=20,check=True)
            return json.loads(out.stdout)
        self.assertEqual(run('?connect=1',False),{'open':True,'focused':True})
        self.assertEqual(run('?connect=1',True)['open'],False)
        self.assertEqual(run('',False)['open'],False)


class WelcomeSignInFeedback(unittest.TestCase):
    """wizard-tinfoil#30: in the Welcome, Save shows progress, then Connected or a plain error with Retry; the
    Replace / Remove / Test sheet never stays open, and a failed agent hand-off is never reported as error: null."""
    APP=ROOT/'web/app.js'
    @unittest.skipUnless(shutil.which('node'),'node not installed (the image has none; the store bun test runs it)')
    def test_save_shows_progress_then_connected(self):
        def run(reply):
            out=subprocess.run(['node',str(ROOT/'tests/connect_flow_harness.cjs'),str(self.APP),json.dumps(reply)],capture_output=True,text=True,timeout=20,check=True)
            return json.loads(out.stdout)
        ok=run({'body':{'status':'not_connected','credentialStored':True,'keyVerified':True,'agentReady':True,'chatIntegration':'private_agent','privateModels':['kimi-k3-1-pro','glm-5-3'],'error':None}})
        self.assertTrue(ok['openBefore']);self.assertFalse(ok['open'])
        self.assertEqual(ok['whileSaving'],['Connecting…','Checking your key with Tinfoil…'])
        self.assertEqual(ok['button'],'Save')
        self.assertEqual(ok['status'],'Connected: Kimi K3.1 Pro and GLM 5.3 ready for your private agent.')
        self.assertIn('ok',ok['statusClass']);self.assertEqual(ok['pill'],'Connected');self.assertFalse(ok['retry'])
        err="Tinfoil accepted your key, but your Wizard couldn't create the private agent (runtime unavailable). Try again in a minute or open Troubleshoot."
        bad=run({'body':{'status':'not_connected','credentialStored':True,'keyVerified':True,'agentReady':False,'chatIntegration':'unavailable','privateModels':['kimi-k3'],'error':err}})
        self.assertFalse(bad['open']);self.assertEqual(bad['status'],err)
        self.assertEqual(bad['pill'],'Key OK');self.assertTrue(bad['retry'])
        # wizard-tinfoil#35: the app retries the hand-off itself once the runtime arrives; the open page notices and
        # turns Connected with no tap.
        out=subprocess.run(['node',str(ROOT/'tests/connect_flow_harness.cjs'),str(self.APP),json.dumps({'body':{'status':'not_connected','credentialStored':True,'keyVerified':True,'agentReady':False,'chatIntegration':'unavailable','privateModels':['kimi-k3'],'error':err}}),
            json.dumps({'status':'connected','credentialStored':True,'credentialVerified':True,'keyVerified':True,'agentReady':True,'chatIntegration':'private_agent','privateModels':['kimi-k3'],'error':None})],capture_output=True,text=True,timeout=20,check=True)
        first,after=[json.loads(x) for x in out.stdout.splitlines()]
        self.assertEqual(first['pill'],'Key OK')
        self.assertEqual(after['pill'],'Connected');self.assertFalse(after['retry'])
        self.assertEqual(after['status'],'Connected: Kimi K3 ready for your private agent.');self.assertIn('ok',after['statusClass'])
        rej=run({'ok':False,'body':{'error':"Tinfoil didn't accept this key, or its enclave check failed. Nothing was saved. Check the key and try again."}})
        self.assertTrue(rej['open']);self.assertIn("didn't accept this key",rej['status'])

class HandOffErrorIsReported(unittest.TestCase):
    """wizard-tinfoil#30: the Agent Service's refusal (503 runtime_unavailable) reaches status() as a plain error."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.old=s.DATA;s.DATA=Path(self.temp.name);s.initialize()
    def tearDown(self):
        s.DATA=self.old;self.temp.cleanup()
    def test_runtime_unavailable_is_shown_then_cleared(self):
        import io
        def refuse(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':True}
            if method=='GET':return {}
            raise urllib.error.HTTPError(s.HERMES_URL+path,503,'x',{},io.BytesIO(b'{"ok":false,"error":"runtime_unavailable"}'))
        s.atomic('connection.json',{'key':KEY,'authenticated':False,'models':['kimi-k3','glm-5-3'],'verifiedAt':'t'})
        with patch.object(s,'agent_call',side_effect=refuse):s.reconcile()
        st=s.status()
        self.assertEqual(st['chatIntegration'],'unavailable');self.assertTrue(st['keyVerified']);self.assertFalse(st['agentReady'])
        self.assertEqual(st['error'],"Tinfoil accepted your key, but your Wizard couldn't create the private agent (runtime unavailable). Try again in a minute or open Troubleshoot.")
        self.assertNotIn(KEY,json.dumps(st))
        def accept(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':True}
            return {'ok':True,'agent':'private-1'}
        with patch.object(s,'agent_call',side_effect=accept):s.reconcile()
        st=s.status();self.assertTrue(st['agentReady']);self.assertIsNone(st['error']);self.assertEqual(st['privateModels'],['kimi-k3','glm-5-3'])
    def test_late_runtime_is_retried_and_then_reads_connected(self):
        """wizard-tinfoil#35: the runtime arrived (through an update) after the hand-off said runtime_unavailable. Tinfoil
        retries by itself with backoff, and once the private agent has it, status says connected without a Test tap."""
        import io
        runtime={'up':False};timers=[]
        def agent(method,path,body=None,timeout=40):
            if method=='GET' and path==s.PRIVATE_FIRST_ROUTE:return {'schema':'wizard.private-first/1','on':True}
            if method=='GET':return {}
            if not runtime['up']:raise urllib.error.HTTPError(s.HERMES_URL+path,503,'x',{},io.BytesIO(b'{"ok":false,"error":"runtime_unavailable"}'))
            return {'ok':True,'agent':'private-1'}
        class T:
            def __init__(self,delay,fn):self.delay,self.fn=delay,fn;self.daemon=False
            def start(self):timers.append(self)
            def is_alive(self):return True
            def cancel(self):pass
        s.RETRY.update(tries=0,timer=None)
        s.atomic('connection.json',{'key':KEY,'authenticated':False,'models':['kimi-k3','glm-5-3'],'verifiedAt':'t'})
        with patch.object(s,'agent_call',side_effect=agent),patch.object(s.threading,'Timer',T):
            s.reconcile()
            st=s.status();self.assertEqual(st['status'],'not_connected');self.assertFalse(st['credentialVerified'])
            self.assertEqual(len(timers),1);self.assertEqual(timers[0].delay,s.HANDOFF_RETRY_S)
            timers[-1].fn();self.assertEqual(len(timers),2);self.assertEqual(timers[1].delay,2*s.HANDOFF_RETRY_S)
            runtime['up']=True;timers[-1].fn()
            st=s.status()
            self.assertEqual((st['status'],st['credentialVerified'],st['agentReady'],st['chatIntegration'],st['error']),('connected',True,True,'private_agent',None))
            self.assertEqual(len(timers),2);self.assertEqual(s.RETRY['tries'],0)
        # A refusal that no wait can fix (no chat model) is not retried on a timer.
        s.RETRY.update(tries=0,timer=None);timers.clear()
        with patch.object(s,'agent_call',side_effect=agent),patch.object(s.threading,'Timer',T):
            s.retry_handoff_later(s.agent_failed('private_agent','no_chat_model'))
        self.assertEqual(timers,[])
    def test_verified_key_without_an_agent_is_not_connected(self):
        s.atomic('connection.json',{'key':KEY,'authenticated':False,'models':['kimi-k3'],'verifiedAt':'t','agent':'unavailable'})
        self.assertEqual(s.status()['status'],'not_connected')
        s.atomic('connection.json',{'key':KEY,'authenticated':False,'models':['kimi-k3'],'verifiedAt':'t','agent':'registered'})
        self.assertEqual(s.status()['status'],'connected')
    def test_progress_is_visible_while_connect_runs(self):
        seen=[]
        def slow(action,key,payload=None):seen.append(s.status()['progress']);return {'models':['kimi-k3'],'verifiedAt':'t'}
        def agent(method,path,body=None,timeout=40):seen.append(s.status()['progress']);return {}
        with patch.object(s,'worker',side_effect=slow),patch.object(s,'agent_call',side_effect=agent):
            with s.LOCK,s.progress():
                s.worker('verify',KEY);s.PROGRESS['step']='agent';s.register(['kimi-k3'])
        self.assertEqual(seen[0],'verifying');self.assertIn('agent',seen[1:]);self.assertIsNone(s.status()['progress'])

    def test_catalogue_refresh_runs_shortly_after_start_then_every_interval(self):
        # wizard-tinfoil#57: app updates restart the container more often than every 6 h, so the first re-read must
        # not wait a whole interval; a failed one retries sooner. Saved models move to the newest Flash snapshot.
        old=['deepseek-v4-1-flash','glm-5-3','kimi-k3-1-pro']
        s.atomic('connection.json',{'key':KEY,'models':old,'authenticated':True,'verifiedAt':'2026-10-24T09:00:00+00:00','agent':'registered','picked':s.ranked(old)[:3]})
        results=iter([OSError('network not up'),{'models':old+['deepseek-v4-1-flash-1214'],'authenticated':True,'verifiedAt':'2026-12-16T12:00:00+00:00'}])
        def verify(action,key,payload=None):
            r=next(results)
            if isinstance(r,Exception):raise r
            return r
        sleeps=[]
        def sleep(n):
            sleeps.append(n)
            if len(sleeps)==3:raise SystemExit
        try:
            with patch.object(s,'worker',side_effect=verify),patch.object(s,'agent_call',return_value={}),patch.object(s.time,'sleep',side_effect=sleep):
                self.assertEqual(s.stored()['verifiedAt'],'2026-10-24T09:00:00+00:00')
                with self.assertRaises(SystemExit):s.refresh_models()
            self.assertEqual(sleeps,[s.MODEL_REFRESH_START,s.MODEL_REFRESH_RETRY,s.MODEL_REFRESH])
            self.assertEqual((s.MODEL_REFRESH_START,s.MODEL_REFRESH_RETRY,s.MODEL_REFRESH),(30,600,21600))
            self.assertEqual([m['id'] for m in s.status()['models'] if m['tier']=='fast'],['deepseek-v4-1-flash-1214'])
            self.assertEqual(s.stored()['verifiedAt'],'2026-12-16T12:00:00+00:00')
        finally:(s.DATA/'connection.json').unlink(missing_ok=True)

    def test_catalogue_refresh_failure_keeps_saved_connection(self):
        s.atomic('connection.json',{'key':KEY,'models':['kimi-k3'],'verifiedAt':'2026-10-24T09:00:00+00:00','agent':'registered','picked':['kimi-k3']})
        try:
            before=(s.DATA/'connection.json').read_bytes()
            with patch.object(s,'worker',side_effect=ValueError('down')):self.assertFalse(s.refresh_once())
            self.assertEqual((s.DATA/'connection.json').read_bytes(),before)
        finally:(s.DATA/'connection.json').unlink(missing_ok=True)
        with patch.object(s,'worker',side_effect=AssertionError('no key, no call')):self.assertTrue(s.refresh_once())
