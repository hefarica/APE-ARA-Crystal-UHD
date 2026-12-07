"""Authenticated release API: immutable APK and ZIP, no changes to native backups."""
import hmac, html, json, re, threading
from pathlib import Path

PACKAGE="com.ape.crystalagent"
SIGNER="1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2"
TICKET=re.compile(r"[A-Za-z0-9_-]{40,100}")
SHA=re.compile(r"[a-f0-9]{64}")
ROUTES={"unified","unified-manifest","unified-apk","unified-zip"}
DOWNLOADS=threading.BoundedSemaphore(1)

def load_release(store):
    root=Path(store)/"unified-release"
    ident=(root/"current").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,9}-[a-f0-9]{12}",ident):raise ValueError("pointer")
    d=root/ident
    m=json.loads((d/"manifest.json").read_bytes())
    if m.get("schema")!="ape.unified.release/1" or m.get("package_name")!=PACKAGE or m.get("signer_sha256")!=SIGNER:raise ValueError("identity")
    v=m.get("version_code")
    if type(v) is not int or not 0<v<=2100000000 or not ident.startswith(str(v)+"-"):raise ValueError("version")
    if not isinstance(m.get("version_name"),str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,80}",m["version_name"]):raise ValueError("name")
    for prefix,limit,name in (("apk",100*1024*1024,"APE Unified.apk"),("zip",500*1024*1024,"APE Unified Software.zip")):
        size=m.get(prefix+"_bytes");digest=m.get(prefix+"_sha256");p=d/name
        if type(size) is not int or not 0<size<=limit or not isinstance(digest,str) or not SHA.fullmatch(digest):raise ValueError("artifact")
        if not p.is_file() or p.is_symlink() or p.stat().st_size!=size:raise ValueError("artifact unavailable")
    return d,m

def authorized(h,parts,store,ara_token):
    if len(parts)==1 and parts[0] in {"unified-manifest","unified-apk"}:
        return bool(ara_token) and hmac.compare_digest(h.headers.get("Authorization","").encode(),("Bearer "+ara_token).encode())
    if len(parts)!=2 or not TICKET.fullmatch(parts[1]):return False
    try:
        ticket=(Path(store)/"unified-release"/"delivery.ticket").read_text(encoding="ascii").strip()
        return bool(TICKET.fullmatch(ticket)) and hmac.compare_digest(ticket.encode(),parts[1].encode())
    except OSError:return False

def headers(h,ctype,size,filename=None):
    h.send_response(200)
    h.send_header("Content-Type",ctype)
    h.send_header("Content-Length",str(size))
    if filename:h.send_header("Content-Disposition",'attachment; filename="'+filename+'"')
    h.send_header("Cache-Control","no-store, private")
    h.send_header("Referrer-Policy","no-referrer")
    h.send_header("X-Content-Type-Options","nosniff")
    h.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    h.send_header("Connection","close")
    h.end_headers()

def stream(h,p,m,prefix,ctype):
    if not DOWNLOADS.acquire(blocking=False):return h.reply(503,b"Download busy")
    try:
        with p.open("rb") as f:
            headers(h,ctype,m[prefix+"_bytes"],p.name)
            while True:
                chunk=f.read(256*1024)
                if not chunk:break
                h.wfile.write(chunk)
    except (OSError,TimeoutError):h.close_connection=True
    finally:DOWNLOADS.release()

def handle(h,parts,store,ara_token):
    if not parts or parts[0] not in ROUTES:return False
    if not authorized(h,parts,store,ara_token):
        h.reply(404,b"Not found");return True
    try:d,m=load_release(store)
    except (OSError,ValueError,KeyError,TypeError):
        h.reply(503,b"Unified release unavailable");return True
    route=parts[0]
    if route=="unified-manifest":h.json(200,m)
    elif route=="unified-apk":stream(h,d/"APE Unified.apk",m,"apk","application/vnd.android.package-archive")
    elif route=="unified-zip":stream(h,d/"APE Unified Software.zip",m,"zip","application/zip")
    else:
        t=html.escape(parts[1],quote=True);v=html.escape(m["version_name"])
        body=f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>APE Unified</title><style>body{{font:18px system-ui;max-width:720px;margin:3rem auto;padding:1rem;background:#101923;color:#f3f6fa}}a{{display:block;color:#8de4f1;margin:1rem 0}}</style><h1>APE Unified</h1><p>Versión {v} · ARA, OTTShim, Crystal y SCOT.</p><a href="/ape/ott/unified-apk/{t}">Descargar APK</a><a href="/ape/ott/unified-zip/{t}">Descargar ZIP</a><p>Primera instalación: abre la APK y autoriza Android. Si APE Unified ya está instalado, abre APE para comprobar su versión; no repitas la descarga si está actualizado.</p><p>Conserva las URLs privadas existentes de backup/restauración de OTT. El backup nativo no instala aplicaciones. Crystal sobre vídeo de OTT requiere un actuador verificado.</p><p>Enlace privado de entrega; no lo compartas.</p></html>""".encode("utf-8")
        headers(h,"text/html; charset=utf-8",len(body));h.wfile.write(body)
    return True
