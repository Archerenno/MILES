#!/usr/bin/env bash
# Keeps the PR label review:ready honest, so the human can see at a glance what to look at.
#   ready-label.sh on  <pr> <summary> <base>   label it, if its summary and rating cover the code
#   ready-label.sh off <pr>                    take the label off: the code is about to change
# Run it from the PR's worktree with everything pushed. If the rating doesn't cover the code, "on"
# takes the label off, says why and exits 1.
# Uses only gh's REST calls, so it also works in cloud sessions.
# Tests: bash skills/merge/test-ready-label.sh
set -euo pipefail
label=review:ready
usage() { echo "usage: ready-label.sh on <pr> <summary> <base> | off <pr>" >&2; exit 2; }
[[ "${2:-}" =~ ^[0-9]+$ ]] || usage
pr=$2
url=$(git remote get-url origin); url=${url%/}; url=${url%.git}
repo=$(sed -E 's#^.*[/:]([^/:]+/[^/]+)$#\1#' <<<"$url")

off() {
  local out
  out=$(gh api -X DELETE "repos/$repo/issues/$pr/labels/$label" 2>&1) && return 0
  case "$out" in *"Label does not exist"*) ;; *) echo "couldn't take $label off PR #$pr: $out" >&2; return 1;; esac
}
die() { off || true; echo "NOT READY: $*" >&2; exit 1; }

case "$1" in
off) [ $# = 2 ] || usage; off; echo "PR #$pr is not labelled $label";;
on)
  [ $# = 4 ] || usage
  . "$(dirname "$0")/rating.sh"
  git fetch -q origin || die "can't fetch origin"
  git cat-file -e "HEAD:$3" 2>/dev/null || die "no summary at $3"
  head=$(gh api "repos/$repo/pulls/$pr" --jq .head.sha) || die "can't read PR #$pr"
  [ "$head" = "$(git rev-parse HEAD)" ] || die "HEAD isn't the PR's latest commit ($head): push or pull first"
  rating_current "$3" "$4"
  # Fails when the label is already there, which is fine. Adding it below is what counts.
  gh api "repos/$repo/labels" -f name="$label" -f color=0E8A16 \
    -f description="Summary and rating cover the latest code: ready for a human to review" >/dev/null 2>&1 || true
  gh api "repos/$repo/issues/$pr/labels" -f "labels[]=$label" >/dev/null || { echo "couldn't label PR #$pr" >&2; exit 1; }
  echo "PR #$pr is labelled $label (rated $level)";;
*) usage;;
esac
