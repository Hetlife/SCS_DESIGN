#!/bin/sh
# Writes one push to the session-log branch. GitHub runs it; see notes/README.md.
set -eu
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
for try in 1 2 3 4 5; do
  folder=$(mktemp -d)/log
  if git fetch --quiet --depth 1 origin session-log; then
    git worktree add --quiet --detach "$folder" FETCH_HEAD
  else
    git worktree add --quiet --detach "$folder"
    git -C "$folder" checkout --quiet --orphan "session-log-$try"
    git -C "$folder" rm -rfq .
  fi
  python3 tools/session_log.py "$1" "$folder"
  git -C "$folder" add -A
  git -C "$folder" diff --cached --quiet && exit 0
  git -C "$folder" commit --quiet --no-verify -m "Log a push"
  # Two pushes at the same moment: the second one reads the log again and retries
  git -C "$folder" push --quiet origin HEAD:refs/heads/session-log && exit 0
  sleep $((try * 3))
done
exit 1
