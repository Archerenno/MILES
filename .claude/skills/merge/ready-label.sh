#!/usr/bin/env bash
# Sets the PR's labels, so the human can see at a glance what each PR is and what to look at.
#   criticality:<level>  the summary's rating, on every rated PR
#   review:ready         high or critical, and nothing left to do but the human's review
#   ready-label.sh on   <pr> <summary> <base>   set both, if they apply
#   ready-label.sh rate <pr> <summary> <base>   set only the rating: Verify hasn't run yet
#   ready-label.sh off  <pr>                    take review:ready off: the code is about to change
# Run it from the PR's worktree with everything pushed. If the rating doesn't cover the code, or the
# PR conflicts with its base, "on" takes review:ready off, says why and exits 1. Low and med PRs never
# get it, because they merge without the human.
# Uses only gh's REST calls, so it also works in cloud sessions.
# Tests: bash skills/merge/test-ready-label.sh
set -euo pipefail
label=review:ready
usage() { echo "usage: ready-label.sh on|rate <pr> <summary> <base> | off <pr>" >&2; exit 2; }
[[ "${2:-}" =~ ^[0-9]+$ ]] || usage
pr=$2
url=$(git remote get-url origin); url=${url%/}; url=${url%.git}
repo=$(sed -E 's#^.*[/:]([^/:]+/[^/]+)$#\1#' <<<"$url")

remove() { # <label>
  local out
  out=$(gh api -X DELETE "repos/$repo/issues/$pr/labels/$1" 2>&1) && return 0
  case "$out" in *"Label does not exist"*) ;; *) echo "couldn't take $1 off PR #$pr: $out" >&2; return 1;; esac
}
add() { # <label> <color> <description>
  # Creating it fails when it already exists, which is fine. Adding it to the PR is what counts.
  gh api "repos/$repo/labels" -f name="$1" -f color="$2" -f description="$3" >/dev/null 2>&1 || true
  gh api "repos/$repo/issues/$pr/labels" -f "labels[]=$1" >/dev/null || { echo "couldn't label PR #$pr $1" >&2; return 1; }
}
off() { remove "$label"; }
die() { off || true; echo "NOT READY: $*" >&2; exit 1; }

case "$1" in
off) [ $# = 2 ] || usage; off; echo "PR #$pr is not labelled $label";;
on|rate)
  [ $# = 4 ] || usage
  . "$(dirname "$0")/rating.sh"
  git fetch -q origin || die "can't fetch origin"
  git cat-file -e "HEAD:$3" 2>/dev/null || die "no summary at $3"
  head=$(gh api "repos/$repo/pulls/$pr" --jq .head.sha) || die "can't read PR #$pr"
  [ "$head" = "$(git rev-parse HEAD)" ] || die "HEAD isn't the PR's latest commit ($head): push or pull first"
  rating_current "$3" "$4"
  for l in low med high critical; do if [ "$l" != "$level" ]; then remove "criticality:$l"; fi; done
  case "$level" in low) color=C2E0C6;; med) color=FBCA04;; high) color=D93F0B;; *) color=B60205;; esac
  add "criticality:$level" $color "The rating in the PR's summary"
  case "$level" in low|med) off; echo "PR #$pr is rated $level, so it gets no $label label"; exit 0;; esac
  if ! files=$(git merge-tree --write-tree --name-only --no-messages HEAD "origin/$4"); then
    die "CONFLICTS with $4 in: $(tail -n +2 <<<"$files" | tr '\n' ' ')"
  fi
  if [ "$1" = rate ]; then off; echo "PR #$pr is rated $level. It gets $label once Verify has run"; exit 0; fi
  add "$label" 0E8A16 "Rated high, and the summary and rating cover the latest code: ready for your review"
  echo "PR #$pr is labelled $label (rated $level)";;
*) usage;;
esac
