#!/usr/bin/env python3
"""Read-only local health check. Never log credentials."""
import argparse, json, re, sys, urllib.request
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--env', default='/etc/ape-crystal-uhd-api.env')
    args=p.parse_args()
    try:
        env=dict(line.split('=',1) for line in Path(args.env).read_text().splitlines() if '=' in line and not line.startswith('#'))
        token=env['APE_READ_TOKEN']
        port=int(env.get('APE_PORT','8875'))
        if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',token) or not 1<=port<=65535:raise ValueError()
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/ape/ott/status/{token}',timeout=5) as r:
            status=json.load(r)
        ok=status['profile_count']==12 and status['free_bytes']>=status['min_free_bytes']
        print(json.dumps({'ok':ok,'profiles':status['profile_count'],'native_backup_received':status['native_backup_received'],'native_restore_tested':status['native_restore_tested']}))
        return 0 if ok else 1
    except Exception:
        print('APE health check failed; inspect service and local environment file.',file=sys.stderr)
        return 1
if __name__=='__main__':sys.exit(main())
