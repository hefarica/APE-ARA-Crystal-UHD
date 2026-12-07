#!/usr/bin/env python3
"""Real loopback HTTP tests; test payloads are synthetic, not real OTT backups."""
import argparse, copy, hashlib, json, os, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from runtime import Runtime

HERE=Path(__file__).resolve().parent
MASTER=Path(os.environ.get('APE_TEST_MASTER',HERE/'APE-Fusion-Premium-OTT-API.json'))
W='w'*40;R='r'*40;A='a'*40

def sample(seq=1,gen=1,amount=4_000_000,buffer=20,render=2,pid='P0'):
    return {'session_id':'00000000-0000-4000-8000-000000000001','profile_id':pid,'generation':gen,'seq':seq,'download_bytes':amount,'download_ms':1000,'source_bitrate_mbps':10,'buffer_s':buffer,'render_p95_ms':render,'presented_fps':60}

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.doc=json.loads(MASTER.read_bytes());i=self.doc['_meta']['ott_navigator_api'];self.now=0;self.g=Runtime(i['runtime_contract']['profile_index'],i['live_governor'],lambda:self.now)
    def test_hysteresis(self):
        self.assertEqual(self.g.ingest(sample(1))['state'],'RISK')
        self.g.ingest(sample(2));v=self.g.ingest(sample(3));self.assertEqual(v['state'],'STABLE_ESTIMATE');self.assertFalse(v['source_profile_change']);self.assertEqual(v['foreground_sessions_max'],1)
        v=self.g.ingest(sample(4,amount=100000,buffer=0.2));self.assertTrue(v['pause_speculative_prefetch']);self.assertTrue(v['defer_optional_postprocessing'])
    def test_stale(self):
        self.g.ingest(sample());self.assertRaises(RuntimeError,self.g.ingest,sample());self.assertRaises(RuntimeError,self.g.ingest,sample(2,pid='P1'));self.g.ingest(sample(1,gen=2,pid='P1'));self.assertRaises(RuntimeError,self.g.ingest,sample(3,gen=1))
    def test_expiration(self):
        s=sample();self.g.ingest(s);self.now=91;self.assertIsNone(self.g.get(s['session_id']))
    def test_invalid(self):
        s=sample();s['buffer_s']=float('nan');self.assertRaises(ValueError,self.g.ingest,s)
        s=sample();s['provider_password']='never-collected';self.assertRaises(ValueError,self.g.ingest,s)
    def test_processing_budget(self):
        self.g.ingest(sample(1));self.g.ingest(sample(2));v=self.g.ingest(sample(3,render=20));self.assertEqual(v['state'],'STABLE_ESTIMATE');self.assertTrue(v['defer_optional_postprocessing']);self.assertFalse(v['pause_speculative_prefetch'])
    def test_unknown_renderer(self):
        s=sample();s['render_p95_ms']=None;s['presented_fps']=None;v=self.g.ingest(s);self.assertFalse(v['render_budget_measured']);self.assertTrue(v['defer_optional_postprocessing'])
    def test_master_integrity(self):
        i=self.doc['_meta']['integrity'];sig=i['self_sha256'];i['self_sha256']='';self.assertEqual(sig,hashlib.sha256(json.dumps(self.doc,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest());self.assertEqual(len(self.doc['profiles']),12)

@unittest.skipIf(os.name=='nt','Linux filesystem durability tests require Linux')
class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        with socket.socket() as s:s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
        token=Path(self.tmp.name)/'test-device-token';token.write_text('z'*48)
        self.env=os.environ|{'APE_ARA_TOKEN_FILE':str(token),'APE_STORE':self.tmp.name,'APE_MASTER':str(MASTER),'APE_WRITE_TOKEN':W,'APE_READ_TOKEN':R,'APE_AGENT_TOKEN':A,'APE_PORT':str(self.port),'APE_MAX_VERSIONS':'2','APE_MIN_FREE_BYTES':'0'}
        self.proc=None;self.start();self.addCleanup(self.stop)
    def start(self):
        self.proc=subprocess.Popen([sys.executable,str(HERE/'server.py')],env=self.env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            if self.proc.poll() is not None:break
            try:
                if self.call('status/'+R)[0]==200:return
            except OSError:pass
            time.sleep(.05)
        self.stop();self.fail('HTTP server failed to start')
    def stop(self):
        if self.proc and self.proc.poll() is None:self.proc.terminate();self.proc.wait(5)
    def call(self,route,body=None,ctype='text/plain; charset=utf-8'):
        req=Request(f'http://127.0.0.1:{self.port}/ape/ott/{route}',data=body,headers={'Content-Type':ctype})
        try:
            with urlopen(req,timeout=5) as r:return r.status,r.read(),r.headers
        except HTTPError as e:return e.code,e.read(),e.headers
    def test_native_bytes_versions_and_integrity(self):
        self.assertEqual(self.call('restore/'+R)[0],404)
        one='synthetic fixture: café\n'.encode();two=b'synthetic fixture second\r\n'
        self.assertEqual(self.call('backup/'+W,one)[0],200);self.assertEqual(self.call('restore/'+R)[1],one)
        status=json.loads(self.call('status/'+R)[1]);first=status['latest']['version_id'];self.assertFalse(status['native_restore_tested'])
        self.assertEqual(self.call('backup/'+W,two)[0],200);self.assertEqual(self.call('restore/'+R)[1],two);self.assertEqual(self.call('restore/'+R+'/'+first)[1],one)
        self.assertEqual(self.call('backup/'+W,b'third')[0],507);self.assertEqual(self.call('restore/'+R)[1],two)
        self.stop();self.start();self.assertEqual(self.call('restore/'+R)[1],two)
        latest=json.loads(self.call('status/'+R)[1])['latest']['version_id'];(Path(self.tmp.name)/'versions'/latest/'backup.nav').write_bytes(b'corrupt');self.assertEqual(self.call('restore/'+R)[0],500)
    def test_auth_schema_and_master(self):
        self.assertEqual(self.call('backup/'+R,b'x')[0],404);self.assertEqual(self.call('restore/'+A)[0],404);self.assertEqual(self.call('config/'+R)[1],MASTER.read_bytes());self.assertEqual(self.call('backup/'+W,MASTER.read_bytes())[0],422);self.assertEqual(self.call('backup/'+W,b'x','application/json')[0],415);self.assertEqual(self.call('backup/'+W,b'')[0],400);self.assertEqual(self.call('backup/'+W,b'\xff')[0],400);self.assertIn('no-store',self.call('config/'+R)[2]['Cache-Control'])
    def test_live_api(self):
        s=sample();b=json.dumps(s).encode();route='telemetry/'+A
        self.assertEqual(self.call(route,b,'application/json')[0],200);self.assertEqual(self.call(route,b,'application/json')[0],409);self.assertEqual(self.call('telemetry/'+W,b,'application/json')[0],404)
        state=json.loads(self.call('runtime/'+R+'/'+s['session_id'])[1]);self.assertEqual(state['profile_id'],'P0');self.assertTrue(state['advisory_only']);self.assertFalse(state['native_ott_integration'])
        self.assertEqual(self.call(route,b,'text/plain')[0],415)
    def test_osd_health_is_minimal(self):
        code, body, headers = self.call('osd-health')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body), {'schema':'ape.ott.osd.health/1','ready':True,'playback_verified':False})
        self.assertIn('no-store', headers['Cache-Control'])
        self.assertEqual(self.call('osd-health', b'{}', 'application/json')[0], 404)
        self.assertEqual(self.call('osd-health?x=1')[0], 404)
    def test_ara_feedback_http(self):
        route='ara-feedback'
        payload={'session_id':'00000000-0000-4000-8000-000000000003','seq':1,'phase':'native','profile_id':'P5.5','observations':{'fixture':True,'sample_age_ms':0},'ack':None}
        self.assertEqual(self.call(route,json.dumps(payload).encode(),'application/json')[0],404)
        def post():
            req=Request(f'http://127.0.0.1:{self.port}/ape/ott/{route}',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+'z'*48})
            with urlopen(req,timeout=5) as r:return json.load(r)
        q=post();self.assertEqual(q['action'],'hold_native')
        payload['seq']=2;payload['ack']={'seq':1,'action':'hold_native','result':'observed'}
        self.assertEqual(post()['seq'],2)
        summary=json.loads(self.call('ara-summary/'+R)[1])
        self.assertEqual(summary['counts']['fixture_samples'],2);self.assertEqual(summary['counts']['acks_observed'],1)
        self.assertEqual(summary['counts']['live_samples'],0)
        self.assertEqual(self.call('ara-summary/'+A)[0],404)
    def test_disk_guard(self):
        self.stop();self.env['APE_MIN_FREE_BYTES']=str(10**18);self.start();self.assertEqual(self.call('backup/'+W,b'synthetic')[0],507);self.assertEqual(self.call('restore/'+R)[0],404)

if __name__=='__main__':unittest.main(verbosity=2)
