#!/usr/bin/env python3
"""OTT native backup bridge. No payload transformation or playback interception."""
import os, json, hashlib, hmac, re, secrets, shutil, tempfile, threading, time
from pathlib import Path
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from runtime import Runtime
from native_source import plan as native_visual_plan
from ara_feedback import Feedback
from codec_hardware import plan_variants
from release_bridge import handle as unified_release
from omega_renderer import Controller as OmegaController
from aure_api import API as AureAPI
from ott_session import MediaSessionState
import brain_advice as advice_pub
from urllib.parse import quote,urlsplit

os.umask(0o077)
ROOT = Path(os.environ.get('APE_STORE', '/var/lib/ape-ott-api')).resolve()
MASTER = Path(os.environ.get('APE_MASTER', str(Path(__file__).with_name('APE-Fusion-Premium-OTT-API.json'))))
RAW = MASTER.read_bytes()
DOC = json.loads(RAW)
INTEGRATION = DOC['_meta']['ott_navigator_api']
if set(DOC['profiles']) != {'P0','P1','P2','P3','P4','P5','P0.5','P1.5','P2.5','P3.5','P4.5','P5.5'}: raise SystemExit('Wrong profile family')
expected = DOC['_meta']['integrity']['self_sha256']
DOC['_meta']['integrity']['self_sha256'] = ''
if hashlib.sha256(json.dumps(DOC,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest() != expected:
    raise SystemExit('Master integrity check failed')
DOC['_meta']['integrity']['self_sha256'] = expected
POLICY = INTEGRATION['storage']
MAX = int(os.environ.get('APE_MAX_BYTES', POLICY['max_backup_bytes']))
COUNT = int(os.environ.get('APE_MAX_VERSIONS', POLICY['max_versions']))
FREE = int(os.environ.get('APE_MIN_FREE_BYTES', POLICY['min_free_bytes']))
W, R, A = (os.environ.get(k,'') for k in ('APE_WRITE_TOKEN','APE_READ_TOKEN','APE_AGENT_TOKEN'))
if len({W,R,A}) != 3 or not all(re.fullmatch(r'[A-Za-z0-9_-]{32,128}',t) for t in (W,R,A)):
    raise SystemExit('Three distinct URL-safe tokens of at least 32 characters required')
if not 1<=MAX<=16777216 or not 1<=COUNT<=1000 or FREE<0: raise SystemExit('Invalid storage limits')
ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
VERS = ROOT/'versions'; VERS.mkdir(exist_ok=True,mode=0o700)
POINTER=ROOT/'latest'
GOVERNOR=Runtime(INTEGRATION['runtime_contract']['profile_index'],INTEGRATION['live_governor'])
LIVE_LOCK=threading.Lock()
ARA_TOKEN_FILE=Path(os.environ.get('APE_ARA_TOKEN_FILE','/etc/ape-ott-ara-device.token'))
try:ARA_TOKEN=ARA_TOKEN_FILE.read_text().strip()
except FileNotFoundError:ARA_TOKEN=''
if ARA_TOKEN and (not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',ARA_TOKEN) or ARA_TOKEN in (W,R,A)):raise SystemExit('Invalid dedicated ARA token')
ARA_LOCK=threading.Lock()
ARA=Feedback(INTEGRATION['runtime_contract']['profile_index'],ROOT/'ara-feedback-summary.json')
# Independent opt-in credential. Existing OTT/ARA tokens cannot authorize this renderer.
OMEGA_TOKEN_FILE=Path(os.environ.get('APE_OMEGA_TOKEN_FILE','/etc/ape-ott-omega-device.token'))
OMEGA_TOKEN=os.environ.get('APE_OMEGA_TOKEN','')
if not OMEGA_TOKEN:
    try:OMEGA_TOKEN=OMEGA_TOKEN_FILE.read_text().strip()
    except FileNotFoundError:OMEGA_TOKEN=''
if OMEGA_TOKEN and (not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',OMEGA_TOKEN) or OMEGA_TOKEN in (W,R,A,ARA_TOKEN)):
    raise SystemExit('Invalid or reused OMEGA credential')
OMEGA_LOCK=threading.Lock()
OMEGA=OmegaController(allow_live=os.environ.get('APE_OMEGA_ALLOW_LIVE')=='1')
AURE_TOKEN_FILE=Path(os.environ.get('APE_AURE_TOKEN_FILE','/etc/ape-ott-aure-device.token'))
AURE_TOKEN=os.environ.get('APE_AURE_TOKEN','')
if not AURE_TOKEN:
    try:AURE_TOKEN=AURE_TOKEN_FILE.read_text().strip()
    except FileNotFoundError:AURE_TOKEN=''
if AURE_TOKEN and (not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',AURE_TOKEN) or AURE_TOKEN in (W,R,A,ARA_TOKEN,OMEGA_TOKEN)):
    raise SystemExit('Invalid or reused AURE credential')
AURE=AureAPI(ROOT,AURE_TOKEN,os.environ.get('APE_AURE_KEYS_FILE','/etc/ape-ott-aure-keys.json'))
# MediaSession observation bridge: OTT playback -> catalogue channel -> account.
# Deliberately separate from ARA so the numeric telemetry schema never changes.
OTT=MediaSessionState(ROOT,os.environ.get('APE_CATALOG_DIR','/var/www/lists'))
# Device-scoped brain advice publication (read-only for this service). The brain
# service writes one app-level file per installation device; this API only serves
# the requesting device's own file and never an aggregate.
ADVICE=Path(os.environ.get('APE_BRAIN_ADVICE_DIR',str(ROOT/'brain-advice')))
# Channel master bridge (root service, localhost only). The public read-only
# routes never expose provider URLs or credentials.
BRIDGE_PORT=int(os.environ.get('APE_BRIDGE_PORT','8792'))
BRIDGE_LOCAL=Path(os.environ.get('APE_BRIDGE_LOCAL_TOKEN','/etc/ape-channel-bridge.local.token'))


WRITE_LOCK=threading.Lock()
ID=re.compile(r'[0-9]{8}T[0-9]{12}Z-[a-f0-9]{12}\Z')

def jbytes(x):return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def fsync_dir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def write_sync(path,body):
    with path.open('xb') as f:
        f.write(body); f.flush(); os.fsync(f.fileno())
def records():
    return sorted((p.name for p in VERS.iterdir() if p.is_dir() and ID.fullmatch(p.name)),reverse=True)
def latest():
    try:v=POINTER.read_text().strip()
    except FileNotFoundError:return None
    if not ID.fullmatch(v) or not (VERS/v/'backup.nav').is_file():raise OSError('Invalid latest pointer')
    return v

def meta(v):return json.loads((VERS/v/'metadata.json').read_bytes())

class Handler(BaseHTTPRequestHandler):
    server_version='APE-OTT-API/2.0'; sys_version=''
    def log_message(self,*args):pass  # token paths and credentials never logged
    def setup(self):super().setup(); self.connection.settimeout(25)
    def reply(self,code,body=b'',ctype='text/plain; charset=utf-8'):
        self.send_response(code); self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store, private')
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Connection','close'); self.end_headers()
        if body:self.wfile.write(body)
    def json(self,code,payload):self.reply(code,jbytes(payload),'application/json; charset=utf-8')
    def parts(self):
        try:u=urlsplit(self.path)
        except ValueError:return []
        if u.query or not u.path.startswith('/ape/ott/'):return []
        return u.path[len('/ape/ott/'):].split('/')
    def auth(self,p,expected):return len(p)>=2 and hmac.compare_digest(p[1].encode(),expected.encode())
    def do_POST(self):
        if self.path=='/ape/ott/aure-pair':return AURE.pair(self)
        if self.path in ('/ape/ott/aure-reconcile','/ape/ott/aure-heartbeat'):
            return AURE.post(self,self.path.rsplit('/',1)[1])
        if self.path=='/ape/ott/omega-renderer':
            try:device_scope=AURE.device_scope(self,OMEGA_TOKEN)
            except PermissionError:return self.reply(404,b'Not found')
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=8192:return self.reply(413,b'Observation size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete observation')
                sample=json.loads(body)
                with OMEGA_LOCK:
                    AURE.identity.claim('omega',sample['session'],device_scope)
                    result=OMEGA.handle(sample)
                AURE.registry.record('omega',sample['session'],result,sample['observation'],device_scope)
                if device_scope:result['device_binding']={'device_id':device_scope,'session':sample['session'],'method':'installation_credential'}
                print('OMEGA_RECEIPT '+json.dumps({k:result[k] for k in
                    ('session','seq','profile','action','previous_ack_accepted','previous_ack_result','fixture','runtime_scope')},
                    separators=(',',':')),flush=True)
                return self.json(200,result)
            except PermissionError:return self.reply(403,b'Session scope')
            except (OSError,RuntimeError):return self.reply(503,b'Binding unavailable')
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError):return self.reply(400,b'Invalid observation')
        if self.path=='/ape/ott/ara-feedback':
            try:device_scope=AURE.device_scope(self,ARA_TOKEN)
            except PermissionError:return self.reply(404,b'Not found')
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=8192:return self.reply(413,b'Observation size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete observation')
                sample=json.loads(body)
                scot=self.headers.get('X-APE-SCOT-Session','')
                if scot and (not device_scope or not re.fullmatch(r'[a-f0-9]{32}',scot) or not isinstance(sample.get('observations'),dict) or sample['observations'].get('fixture') is not False or type(sample['observations'].get('scot_state')) is not int or not 1<=sample['observations']['scot_state']<=6):return self.reply(400,b'Invalid SCOT binding')
                with ARA_LOCK:
                    AURE.identity.claim('ara',sample['session_id'],device_scope)
                    if scot:AURE.identity.claim('scot',scot,device_scope)
                    result=ARA.ingest(sample)
                AURE.registry.record('ara',sample['session_id'],result,sample['observations'],device_scope,scot or None)
                if device_scope:result['device_binding']={'device_id':device_scope,'session':sample['session_id'],'scot_session':scot or None,'method':'installation_credential'}
                return self.json(200,result)
            except PermissionError:return self.reply(403,b'Session scope')
            except RuntimeError:return self.reply(409,b'Stale observation')
            except (ValueError,TypeError,RecursionError,TimeoutError):return self.reply(400,b'Invalid observation')
            except OSError:return self.reply(503,b'Telemetry persistence unavailable')
        if self.path=='/ape/ott/ott-session':
            scope=AURE.scope(self)
            if not scope:return self.reply(404,b'Not found')
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=8192:return self.reply(413,b'Observation size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete observation')
                sample=json.loads(body)
                if scope!='owner' and (not isinstance(sample.get('device_id'),str) or sample['device_id']!=scope or self.headers.get('X-APE-Device-ID')!=scope):
                    return self.reply(403,b'Device scope')
                result=OTT.ingest(sample)
                view=result['state']
                print('OTT_RECEIPT '+json.dumps({'device':view['last_device'][:8],'seq':sample.get('seq'),'event':sample.get('event'),'playback':result['playback'],'channel':(view.get('active_channel') or {}).get('name'),'account':(view.get('active_provider') or {}).get('id'),'buffer_ms':(view.get('publication') or {}).get('buffer_ms'),'fresh':(view.get('publication') or {}).get('measurement_fresh')},separators=(',',':')),flush=True)
                return self.json(200,result)
            except RuntimeError:return self.reply(409,b'Stale observation')
            except (ValueError,TypeError,KeyError,RecursionError):return self.reply(400,b'Invalid observation')
            except OSError:return self.reply(503,b'State persistence unavailable')
        p=self.parts()
        if len(p)==2 and p[0]=='codec-plan' and self.auth(p,A):
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=16384:return self.reply(413,b'Codec plan size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete request')
                return self.json(200,plan_variants(json.loads(body)))
            except (ValueError,TypeError,KeyError,RecursionError,TimeoutError):return self.reply(400,b'Invalid codec inventory')
        if len(p)==2 and p[0]=='visual-plan' and self.auth(p,A):
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=8192:return self.reply(413,b'Visual plan size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete request')
                sample=json.loads(body)
                result=native_visual_plan(sample,INTEGRATION['runtime_contract']['profile_index'])
                return self.json(200,result)
            except (ValueError,TypeError,KeyError,RecursionError,TimeoutError):return self.reply(400,b'Invalid visual measurements')
        if len(p)==2 and p[0]=='telemetry' and self.auth(p,A):
            if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required')
            try:n=int(self.headers.get('Content-Length',''))
            except ValueError:return self.reply(411,b'Content-Length required')
            if not 0<n<=8192:return self.reply(413,b'Telemetry size limit')
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':return self.reply(415,b'Expected JSON')
            try:
                body=self.rfile.read(n)
                if len(body)!=n:return self.reply(400,b'Incomplete telemetry')
                sample=json.loads(body)
                with LIVE_LOCK: result=GOVERNOR.ingest(sample)
                AURE.registry.record('runtime',sample['session_id'],result,{})
                return self.json(200,result)
            except RuntimeError:return self.reply(409,b'Stale sample')
            except (ValueError,TypeError,RecursionError,TimeoutError):return self.reply(400,b'Invalid telemetry')
        if len(p)!=2 or p[0]!='backup' or not self.auth(p,W):return self.reply(404,b'Not found')
        if not WRITE_LOCK.acquire(blocking=False):return self.reply(503,b'Backup write busy')
        try:self.save_backup(p)
        finally:WRITE_LOCK.release()
    def save_backup(self,p):
        if self.headers.get('Transfer-Encoding'):return self.reply(400,b'Content-Length required via buffered proxy')
        try:n=int(self.headers.get('Content-Length',''))
        except ValueError:return self.reply(411,b'Content-Length required')
        if n<=0:return self.reply(400,b'Empty backup')
        if n>MAX:return self.reply(413,b'Backup exceeds configured limit')
        ct=self.headers.get('Content-Type','').split(';',1)[0].strip().lower()
        if ct!='text/plain':return self.reply(415,b'Expected native backup as text/plain')
        stage=None; pointer_tmp=None; version=None; published=False
        try:
            if len(records())>=COUNT or shutil.disk_usage(ROOT).free<FREE+n+65536:return self.reply(507,b'Backup storage threshold reached; no data deleted')
            body=self.rfile.read(n)
            if len(body)!=n:return self.reply(400,b'Incomplete backup')
            try:body.decode('utf-8'); utf8=True
            except UnicodeDecodeError:utf8=False
            if not utf8:return self.reply(400,b'Expected UTF-8 native backup')
            # Guard against accidental upload of the APE master; do not parse other native backups.
            if body==RAW:return self.reply(422,b'APE master JSON is not an OTT native backup')
            if len(body)<=4*1024*1024 and body.lstrip().startswith(b'{'):
                try:
                    candidate=json.loads(body)
                    if isinstance(candidate,dict) and isinstance(candidate.get('_meta'),dict) and 'profiles' in candidate:return self.reply(422,b'APE profile JSON is not an OTT native backup')
                except (ValueError,RecursionError):pass
            now=datetime.now(timezone.utc); v=now.strftime('%Y%m%dT%H%M%S%fZ')+'-'+secrets.token_hex(6)
            info={'schema':'ape.ott.backup.record/1','version_id':v,'received_at_utc':now.isoformat(),'size_bytes':n,'sha256':hashlib.sha256(body).hexdigest(),'payload_format':'opaque_native_backup','content_type':ct,'utf8_valid':True,'native_schema_verified':False}
            stage=Path(tempfile.mkdtemp(prefix='.pending-',dir=VERS))
            write_sync(stage/'backup.nav',body); write_sync(stage/'metadata.json',jbytes(info)); fsync_dir(stage)
            version=VERS/v; os.replace(stage,version); stage=None; fsync_dir(VERS)
            pointer_tmp=ROOT/('.latest-'+secrets.token_hex(8)); write_sync(pointer_tmp,(v+'\n').encode()); os.replace(pointer_tmp,POINTER); pointer_tmp=None; published=True; fsync_dir(ROOT)
        except (TimeoutError,EOFError):return self.reply(400,b'Incomplete backup')
        except OSError:return self.reply(507,b'Storage error; previous backups retained')
        finally:
            if stage is not None:shutil.rmtree(stage,ignore_errors=True)
            if pointer_tmp is not None:pointer_tmp.unlink(missing_ok=True)
            # A committed but unpublished version remains recoverable; never delete it automatically.
        AURE.legacy('backup')
        self.reply(200,b'OK')
    def do_GET(self):
        # Public, minimal readiness only: no account, backup, profile or session data.
        # It proves an HTTPS request reached APE, not that OTT uses APE playback.
        if self.path == '/ape/ott/osd-health':
            return self.json(200,{'schema':'ape.ott.osd.health/1','ready':True,'playback_verified':False})
        # Channel master routes carry query strings (p=, ids=, profiles=), so they
        # are resolved before parts(), which deliberately rejects queries.
        master_url=urlsplit(self.path)
        if master_url.path.startswith('/ape/ott/master/'):
            return self.master(master_url)
        p=self.parts()
        if p==['brain','advice']:
            return self.brain_advice()
        if p in (['brain','state'],['brain','budget']):
            return self.brain(p[1])
        if p==['aure-grain-config']:
            scope=AURE.scope(self)
            if not scope or scope=='owner' or self.headers.get('X-APE-Device-ID')!=scope or not ARA_TOKEN:return self.reply(404,b'Not found')
            # Fixed local read-only bridge. Never return the shared legacy credential.
            import http.client
            c=http.client.HTTPConnection('127.0.0.1',8778,timeout=3)
            try:
                c.request('GET','/ape/ott/grain/config',headers={'Authorization':'Bearer '+ARA_TOKEN,'Accept':'application/json'})
                res=c.getresponse();raw=res.read(65537)
                if res.status!=200 or len(raw)>65536:return self.reply(503,b'GRAIN unavailable')
                doc=json.loads(raw)
                if doc.get('schema')!='ape.grain.profiles/1' or doc.get('profile_count')!=12 or set(doc.get('profiles',{}))!=set(DOC['profiles']):return self.reply(503,b'GRAIN invalid')
                return self.json(200,doc)
            except (OSError,ValueError,TypeError,http.client.HTTPException):return self.reply(503,b'GRAIN unavailable')
            finally:c.close()
        if AURE.get(self,p):return
        if unified_release(self,p,ROOT,ARA_TOKEN):return
        if len(p) not in (2,3) or not self.auth(p,R):return self.reply(404,b'Not found')
        try:
            if len(p)==2 and p[0]=='config':
                AURE.legacy('config')
                return self.reply(200,RAW,'application/json; charset=utf-8')
            if len(p)==2 and p[0]=='visual-config':
                from neural_registry import visual_config
                return self.json(200,visual_config(hashlib.sha256(RAW).hexdigest(),INTEGRATION['runtime_contract']['profile_index']))
            if len(p)==2 and p[0]=='profiles':return self.json(200,{'schema':'ape.ott.profile.index/1','consumer':'APE only','profiles':INTEGRATION['runtime_contract']['profile_index']})
            if len(p)==2 and p[0]=='ara-summary':
                with ARA_LOCK:return self.json(200,ARA.summary())
            if len(p)==2 and p[0]=='status':
                v=latest();return self.json(200,{'schema':'ape.ott.status/1','master_sha256':hashlib.sha256(RAW).hexdigest(),'profile_count':len(DOC['profiles']),'native_backup_received':v is not None,'native_restore_tested':False,'latest':meta(v) if v else None,'versions':records(),'free_bytes':shutil.disk_usage(ROOT).free,'min_free_bytes':FREE,'ott':OTT.view()})
            if len(p)==2 and p[0]=='ott-state':return self.json(200,OTT.view())
            if len(p)==3 and p[0]=='runtime':
                with LIVE_LOCK: result=GOVERNOR.get(p[2])
                return self.json(200,result) if result else self.reply(404,b'No fresh telemetry')
            if p[0]!='restore':return self.reply(404,b'Not found')
            v=p[2] if len(p)==3 else latest()
            if v is None or not ID.fullmatch(v) or not (VERS/v/'backup.nav').is_file():return self.reply(404,b'No native backup available')
            body=(VERS/v/'backup.nav').read_bytes(); info=meta(v)
            if len(body)!=info['size_bytes'] or not hmac.compare_digest(hashlib.sha256(body).hexdigest(),info['sha256']):return self.reply(500,b'Integrity failure; restore refused')
            AURE.legacy('restore')
            return self.reply(200,body,'text/plain; charset=utf-8')
        except (OSError,ValueError,KeyError):return self.reply(500,b'Storage or integrity failure')
    def master(self,u):
        # Operator-only read-only bridge proxy. The bridge token never leaves loopback.
        auth=self.headers.get('Authorization','')
        if not auth.startswith('Bearer ') or not hmac.compare_digest(auth[7:],R):return self.reply(404,b'Not found')
        segs=[x for x in u.path[len('/ape/ott/master/'):].split('/') if x]
        if not segs or len(segs)>3:return self.reply(404,b'Not found')
        try:token=BRIDGE_LOCAL.read_text().strip()
        except OSError:return self.reply(503,b'Bridge unavailable')
        import http.client
        c=http.client.HTTPConnection('127.0.0.1',BRIDGE_PORT,timeout=20)
        try:
            path='/'+'/'.join(quote(x,safe='') for x in segs)
            c.request('GET',path+('?'+u.query if u.query else ''),headers={'X-APE-Bridge-Token':token,'Accept':'application/json'})
            res=c.getresponse();body=res.read(262145)
            if len(body)>262144:return self.reply(503,b'Bridge response too large')
            return self.reply(res.status,body,res.getheader('Content-Type','application/json; charset=utf-8'))
        except (OSError,http.client.HTTPException):return self.reply(503,b'Bridge unavailable')
        finally:c.close()
    def brain(self,kind):
        # Operator-only read of the deterministic brain state. Read-only by design.
        auth=self.headers.get('Authorization','')
        if not auth.startswith('Bearer ') or not hmac.compare_digest(auth[7:],R):return self.reply(404,b'Not found')
        try:doc=json.loads((ROOT/'brain-state.json').read_text(encoding='utf-8'))
        except FileNotFoundError:return self.reply(404,b'No brain state')
        except (OSError,ValueError):return self.reply(503,b'Brain state unavailable')
        if kind=='budget':return self.json(200,doc.get('budget') or {'schema':'ape.brain.budget/1'})
        return self.json(200,doc)
    def brain_advice(self):
        # Device-scoped, read-only directive. The installation credential is the
        # only authorization; the owner token keeps the operator view (brain/state)
        # and is refused here, exactly like aure-grain-config. Never returns facts,
        # tokens, URLs, accounts or another device's advice.
        scope=AURE.scope(self)
        if not scope or scope=='owner' or not advice_pub.DEVICE.fullmatch(scope) or self.headers.get('X-APE-Device-ID')!=scope:
            return self.reply(404,b'Not found')
        now=time.time()
        try:state,doc=advice_pub.load(ADVICE,scope,now=now)
        except (OSError,ValueError,TypeError):return self.reply(503,b'Advice unavailable')
        if state!=advice_pub.FRESH:
            return self.json(404,advice_pub.nodata(advice_pub.REASON_STALE if state==advice_pub.STALE else advice_pub.REASON_ABSENT))
        try:payload=advice_pub.receipt(doc,now=now)
        except (ValueError,TypeError):return self.reply(503,b'Advice unavailable')
        return self.json(200,payload)

class BoundedServer(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=16
    slots=threading.BoundedSemaphore(4)
    def handle_error(self,request,address):
        # Never log secret paths, request bodies or traceback with request data.
        pass
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request); return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

if __name__=='__main__':
    # Bound concurrent requests; native backups serialized independently of telemetry.
    port=int(os.environ.get('APE_PORT','8765'))
    BoundedServer(('127.0.0.1',port),Handler).serve_forever()
