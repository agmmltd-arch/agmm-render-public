#!/usr/bin/env bash
# quiet_private_checkout.sh COMMIT DEST PATH...   (env DEPLOY_KEY: the read-only deploy key)
# Checks out PATHs of agmm-video-render at COMMIT into DEST without printing anything about the commit: actions/checkout prints
# "HEAD is now at <sha> <subject>", and a private commit subject must never reach a public log.
set -euo pipefail
C=$1; D=$2; shift 2
K="$RUNNER_TEMP/.dk"; umask 077; printf '%s\n' "$DEPLOY_KEY" > "$K"
export GIT_SSH_COMMAND="ssh -i $K -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR"
mkdir -p "$D"; cd "$D"
git init -q; git remote add origin git@github.com:agmmltd-arch/agmm-video-render.git
git config core.sparseCheckout true; mkdir -p .git/info; printf '/%s\n' "$@" > .git/info/sparse-checkout
git fetch -q --depth 1 --filter=blob:none origin "$C"
git -c advice.detachedHead=false checkout -q FETCH_HEAD >/dev/null 2>&1
rm -f "$K"
[ "$(git rev-parse HEAD)" = "$C" ] && echo "private checkout ok ($(git ls-files | wc -l) files)"
