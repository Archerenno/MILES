#!/usr/bin/env bash
# Puts a feature branch in a worktree exactly as it is on GitHub, and prints its path last.
#   checkout.sh <branch> <base> <new worktree path>
# An earlier merge attempt, or a build on this computer, may have left a worktree that the
# cloud has since moved past. That one is put aside: its commits stay on a local branch under
# old/. It stops, changing nothing, if there is work in it that isn't on GitHub.
# Tests: bash skills/merge/test-checkout.sh
set -euo pipefail
die() { echo "STOP: $*" >&2; exit 1; }
[ $# -eq 3 ] || die "usage: checkout.sh <branch> <base> <new worktree path>"
branch=$1 base=$2 new=$3
case "$branch" in feat/*) ;; *) die "not a feature branch: $branch";; esac
git fetch -q origin
want=$(git rev-parse -q --verify "refs/remotes/origin/$branch") || die "origin has no $branch"

if have=$(git rev-parse -q --verify "refs/heads/$branch"); then
  # Wherever it is checked out, which may not be the usual place.
  tree=$(git worktree list --porcelain | awk -v b="branch refs/heads/$branch" '/^worktree /{p=substr($0, 10)} $0==b{print p}')
  if [ -n "$tree" ] && [ ! -d "$tree" ]; then git worktree prune; tree=""; fi
  if [ -n "$tree" ] && [ -n "$(git -C "$tree" status --porcelain)" ]; then die "$tree has uncommitted changes"; fi
  if [ "$have" = "$want" ]; then
    if [ -z "$tree" ]; then git worktree add -q "$new" "$branch" >&2; tree=$new; fi
    echo "$tree"; exit 0
  fi
  # A merge attempt leaves only commits that merge the base or touch the docs. Anything else is somebody's work.
  while read -r c; do
    [ -n "$c" ] || continue
    if git diff-tree --root --no-commit-id --name-only -r "$c" | grep -qvE '^(docs/|plan/|README\.md$)'; then die "local $branch has work that isn't on GitHub: $(git log -1 --format='%h %s' "$c")"; fi
  done <<<"$(git rev-list --no-merges "$have" "^$want" "^refs/remotes/origin/$base")"
  # git worktree remove refuses for the main checkout, which is right: never take that away.
  if [ -n "$tree" ]; then git worktree remove "$tree" >&2 || die "could not remove $tree"; fi
  if git merge-base --is-ancestor "$have" "$want"; then git branch -qD "$branch" >&2
  else
    old="old/${branch#feat/}-$(git rev-parse --short "$have")"
    git branch -M "$branch" "$old"
    echo "NOTE: an earlier local attempt was put aside as $old" >&2
  fi
fi
[ ! -e "$new" ] || die "$new is in the way"
git worktree add -q "$new" -b "$branch" "origin/$branch" >&2
echo "$new"
