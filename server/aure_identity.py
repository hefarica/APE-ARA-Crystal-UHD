"""AURE installation-scoped identity; one-time enrollment and immutable session binding."""
import hashlib,hmac,json,os,re,secrets,time,threading
from pathlib import Path
from collections import OrderedDict
from contextlib import contextmanager
try:import fcntl
except ImportError:fcntl=None
@contextmanager
def disk_lock(root):
    # Shared by the service and the local administrative enrollment command.
    path=Path(root)/"aure-enrollment.lock"
    with path.open("a+b") as f:
        if fcntl:fcntl.flock(f.fileno(),fcntl.LOCK_EX)
        try:yield
        finally:
            if fcntl:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
from aure_monitor import read_json,atomic
from aure_core import sha
HEX=re.compile("[a-f0-9]{32}\\Z")
SESSION=re.compile("[a-f0-9-]{32,36}\\Z")
TOKEN=re.compile("[A-Za-z0-9_-]{32,128}\\Z")
LOCK=threading.RLock()
class Identity:
    def __init__(self,root,clock=time.time):
        self.root=Path(root);self.clock=clock;self.keys=self.root/"aure-installations.json";self.tickets=self.root/"aure-enrollment-tickets.json";self.bindings=self.root/"aure-session-bindings.json";self.rate=[]
    def lookup(self,token):
        if not isinstance(token,str) or not TOKEN.fullmatch(token):return None
        with LOCK:
            data=read_json(self.keys,{})
            v=data.get(sha(token.encode())) if isinstance(data,dict) else None
            if isinstance(v,str) and HEX.fullmatch(v):return v
        return None
    def issue(self,device_id,ttl=600):
        if not isinstance(device_id,str) or not HEX.fullmatch(device_id) or type(ttl) is not int or not 30<=ttl<=900:raise ValueError("enrollment request")
        with LOCK,disk_lock(self.root):
            now=self.clock();ts=read_json(self.tickets,{})
            if not isinstance(ts,dict):raise ValueError("ticket store")
            ts={k:v for k,v in ts.items() if isinstance(v,dict) and isinstance(v.get("expires"),(int,float)) and v["expires"]>now and v.get("device_id")!=device_id}
            if len(ts)>=128:raise RuntimeError("ticket capacity")
            ticket=secrets.token_urlsafe(36);ts[sha(ticket.encode())]={"device_id":device_id,"expires":now+ttl};atomic(self.tickets,ts)
            return ticket
    def pair(self,ticket):
        now=self.clock()
        if not isinstance(ticket,str) or not TOKEN.fullmatch(ticket):raise ValueError("ticket")
        with LOCK,disk_lock(self.root):
            self.rate=[x for x in self.rate if now-x<60]
            if len(self.rate)>=30:raise RuntimeError("rate limit")
            self.rate.append(now)
            ts=read_json(self.tickets,{})
            if not isinstance(ts,dict):raise ValueError("ticket store")
            key=sha(ticket.encode());v=ts.get(key)
            if not isinstance(v,dict) or not isinstance(v.get("expires"),(float,int)) or v["expires"]<=now or not isinstance(v.get("device_id"),str) or not HEX.fullmatch(v["device_id"]):raise PermissionError("invalid or expired ticket")
            did=v["device_id"];ts.pop(key)
            # Consume before returning a credential. A failed pairing can be reissued by the owner.
            atomic(self.tickets,ts)
            keys=read_json(self.keys,{})
            if not isinstance(keys,dict):raise ValueError("key store")
            if len(keys)>=128 and did not in keys.values():raise RuntimeError("installation limit")
            keys={k:x for k,x in keys.items() if x!=did}
            token=secrets.token_urlsafe(36);keys[sha(token.encode())]=did;atomic(self.keys,keys)
            return {"schema":"ape.aure.enrollment/1","device_id":did,"token":token}
    def claim(self,kind,sid,scope):
        if kind not in ("ara","omega","scot") or not isinstance(sid,str) or not SESSION.fullmatch(sid):raise ValueError("session")
        if scope is not None and (not isinstance(scope,str) or not HEX.fullmatch(scope)):raise PermissionError("installation scope")
        k=kind+":"+sid;now=self.clock()
        with LOCK:
            d=read_json(self.bindings,{})
            if not isinstance(d,dict):raise RuntimeError("binding store")
            # Retain bound sessions across API restart; maximum 2048, expiry after 24h.
            d={a:b for a,b in d.items() if isinstance(b,dict) and isinstance(b.get("seen"),(int,float)) and now-b["seen"]<86400}
            old=d.get(k)
            if old is not None and old.get("device_id")!=scope:raise PermissionError("session already bound")
            if old is not None:
                if now-old["seen"]<300:return
            if len(d)>=2048 and k not in d:raise RuntimeError("session binding capacity")
            d[k]={"device_id":scope,"seen":now}
            atomic(self.bindings,d)
    def bound(self,kind,sid):
        d=read_json(self.bindings,{})
        v=d.get(kind+":"+sid,{}) if isinstance(d,dict) else {}
        return v.get("device_id") if isinstance(v,dict) else None
