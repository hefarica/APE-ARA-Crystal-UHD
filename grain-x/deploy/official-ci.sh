#!/usr/bin/env bash
# Dedicated CI key forced command; no shell, SCP or arbitrary repository.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cmd="$SSH_ORIGINAL_COMMAND"
if [[ "$cmd" =~ ^deploy-grain\ ([a-f0-9]{40})$ ]]; then
  sha="${BASH_REMATCH[1]}"
else
  echo 'Only deploy-grain <official-main SHA> is allowed' >&2
  exit 64
fi
exec 9>/run/lock/ape-grain-official-ci.lock
flock -n 9
repo=https://github.com/hefarica/APE-ARA-Crystal-UHD.git
stage="$(mktemp -d /var/tmp/ape-grain-official.XXXXXXXX)"
trap 'rm -rf -- "$stage"' EXIT
git -c core.hooksPath=/dev/null -C "$stage" init -q
git -c core.hooksPath=/dev/null -C "$stage" fetch --no-tags --depth=1 "$repo" refs/heads/main
actual="$(git -C "$stage" rev-parse FETCH_HEAD)"
[[ "$actual" = "$sha" ]] || { echo 'Requested commit is not official main';exit 65; }
mkdir "$stage/release"
git -C "$stage" archive "$sha" grain-x | tar -x -C "$stage/release" --strip-components=1
printf '%s\n' "$sha" > "$stage/release/COMMIT"
printf '%s\n' 'hefarica/APE-ARA-Crystal-UHD' > "$stage/release/SOURCE_REPO"
(cd "$stage/release" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
bash "$stage/release/deploy/install.sh" "$stage/release" "$sha"
