#!/usr/bin/env python3
"""Local-only health check; no secrets printed. Exit nonzero on storage or service failure."""
import json, sys, urllib.request, re
from pathlib import Path

def main():
    try:
        env=dict(line.split('=',1) for line in Path('/etc/ape-ott-api.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
        token=env['APE_READ_TOKEN']; assert re.fullmatch(r'[A-Za-z0-9_-]{32,128}',token)
        with urllib.request.urlopen('http://127.0.0.1:8765/ape/ott/status/'+token,timeout=5) as r:
            state=json.load(r)
        ok=state['profile_count']==12 and state['free_bytes']>=state['min_free_bytes']
        print(json.dumps({'ok':ok,'profiles':state['profile_count'],'free_bytes':state['free_bytes'],'native_backup_received':state['native_backup_received'],'native_restore_tested':state['native_restore_tested']}))
        return 0 if ok else 1
    except Exception:
        print('APE OTT health check failed; inspect local service status without printing tokens',file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
