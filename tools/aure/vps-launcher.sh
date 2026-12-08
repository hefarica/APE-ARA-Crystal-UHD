#!/usr/bin/env bash
# Installed root-only entrypoint. No arbitrary command, branch, repo or path from the caller.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
repo=https://github.com/hefarica/APE-ARA-Crystal-UHD.git
state=/var/lib/ape-aure-ci
queue=/var/lib/ape-ott-api/aure-queue
[[ "$(id -u)" = 0 ]]
install -d -m 0700 "$state" "$state/releases"
exec 9>/run/lock/ape-aure-ci.lock
flock -w 90 9
expected=""
if [[ -n "${SSH_ORIGINAL_COMMAND:-}" ]]; then
  [[ "$SSH_ORIGINAL_COMMAND" =~ ^reconcile-aure\ ([a-f0-9]{40})$ ]] || exit 64
  expected="${BASH_REMATCH[1]}"
elif [[ "${1:-}" != --timer ]]; then
  exit 64
fi
fetch=0
[[ -n "$expected" || ! -L "$state/current" ]] && fetch=1
[[ ! -L "$queue" && -f "$queue/pending" ]] && fetch=1
if [[ -L "$state/current" && -f "$state/fetched-at" ]]; then
  last="$(cat "$state/fetched-at")"
  [[ "$last" =~ ^[0-9]+$ ]] && (( $(date +%s)-last >= 300 )) && fetch=1
fi
if (( fetch )); then
  if [[ ! -d "$state/repo.git" ]]; then git init --bare -q "$state/repo.git"; fi
  git -c core.hooksPath=/dev/null --git-dir="$state/repo.git" fetch --depth=1 --no-tags "$repo" refs/heads/main
  commit="$(git --git-dir="$state/repo.git" rev-parse FETCH_HEAD)"
  [[ -z "$expected" || "$commit" = "$expected" ]] || { echo "requested commit no longer main"; exit 65; }
  dest="$state/releases/$commit"
  if [[ ! -d "$dest" ]]; then
    stage="$(mktemp -d "$state/releases/.stage.XXXXXXXX")"
    trap 'rm -rf -- "$stage"' EXIT
    git --git-dir="$state/repo.git" archive "$commit" | tar -xf - -C "$stage"
    test -f "$stage/tools/aure/reconcile_vps.py"
    mv "$stage" "$dest"; trap - EXIT
  fi
  ln -sfn "releases/$commit" "$state/.current-new"; mv -Tf "$state/.current-new" "$state/current"
  date +%s > "$state/fetched-at"
else
  commit="$(basename "$(readlink -f "$state/current")")"
fi
[[ "$commit" =~ ^[a-f0-9]{40}$ ]]
bundle="$state/releases/$commit"
test -d "$bundle"
PYTHONDONTWRITEBYTECODE=1 python3 "$bundle/tools/aure/reconcile_vps.py" "$bundle" "$commit" --apply
# Coalesce fixed markers. No device payload is ever passed to a privileged shell.
if [[ ! -L "$queue" && -d "$queue" ]]; then rm -f -- "$queue/pending"; fi
