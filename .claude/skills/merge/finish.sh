#!/usr/bin/env bash
# Mechanical steps of Finish & Cleanup, so the agent doesn't spend turns on them.
#   finish.sh prepare  <pr> <plan> <summary> <base>   before the merge
#   finish.sh teardown <pr> <branch> <base> <worktree> after the merge
# The merge itself is NOT here: the agent runs `gh pr merge` directly, so the
# guard-merge hook still checks it. Run from the project's main checkout, or
# from the feature worktree for prepare.
set -euo pipefail
die() { echo "STOP: $*" >&2; exit 1; }
# The marker is in the folder the session started in, which may not be this one.
# It can be any worktree of this repo. The session id in the name keeps other sessions' markers out.
staged=no
while IFS= read -r d; do
  if [ "$(cat "$d/.claude/state/current-stage-${CLAUDE_CODE_SESSION_ID:-shared}" 2>/dev/null)" = "finish-cleanup" ]; then staged=yes; fi
done < <(echo "${CLAUDE_PROJECT_DIR:-.}"; echo .; git worktree list --porcelain | sed -n 's/^worktree //p')
[ "$staged" = yes ] || die "stage marker is not finish-cleanup: do Step 0 first"

. "$(dirname "$0")/rating.sh"

# Stops a merge that the rating doesn't cover: code changed after it was given, or it is high or
# critical without its approval.
trusted='(.authorAssociation | IN("OWNER","MEMBER","COLLABORATOR"))'
check_rating() { # <pr> <summary> <base>
  local pr=$1 summary=$2 base=$3 at level since n
  rating_current "$summary" "$base"
  case "$level" in low|med) return 0;; esac
  since=$(git log -1 --format=%ct -G'([Cc]riticality|Rated):' "$at" -- "$summary")
  if [ "$level" = high ]; then
    n=$(gh pr view "$pr" --json comments --jq "[.comments[] | select((.body | startswith(\"Formal review: approved\")) and $trusted and (.createdAt | fromdateiso8601) > $since)] | length") || die "can't read PR #$pr"
    [ "$n" -gt 0 ] || die "NOT_APPROVED: rated high, with no 'Formal review: approved' comment since the rating"
  else
    n=$(gh pr view "$pr" --json author,reviews --jq ".author.login as \$me | [.reviews[] | select(.state == \"APPROVED\" and .author.login != \$me and $trusted and (.submittedAt | fromdateiso8601) > $since)] | length") || die "can't read PR #$pr"
    [ "$n" -gt 0 ] || die "NOT_APPROVED: rated critical, with no approval from another developer since the rating"
  fi
}

case "${1:-}" in
prepare)
  pr=$2 plan=$3 summary=$4 base=$5
  [ -z "$(git status --porcelain)" ] || die "worktree has uncommitted changes"
  case "$plan" in plan/epics/*|*..*) die "refusing to delete $plan";; plan/*.md) ;; *) die "unexpected plan path $plan";; esac
  case "$summary" in *..*) die "unexpected summary path $summary";; docs/summaries/*.md) ;; *) die "unexpected summary path $summary";; esac
  done_msg="docs: remove the working files for PR #$pr"
  git fetch -q origin
  if ! git merge --no-edit "origin/$base"; then
    files=$(git -c core.quotepath=off diff --name-only --diff-filter=U)
    [ -n "$files" ] || die "merging $base failed without a conflict: see git's message above"
    if [ -z "$(grep -vE '^(docs/|README\.md$)' <<<"$files" || true)" ]; then
      die "DOCS_CONFLICT with $base in: $(tr '\n' ' ' <<<"$files")- resolve these yourself, commit, then run prepare again"
    fi
    git merge --abort
    die "MERGE_CONFLICT with $base in: $(tr '\n' ' ' <<<"$files")- merge undone"
  fi
  check_rating "$pr" "$summary" "$base"
  # Checks run before the working files go, so a failure leaves the plan for a revision.
  check=$(sed -n 's/^- Check:[[:space:]]*\([^#]*\).*/\1/p' .claude/workflow.md 2>/dev/null | head -1 | sed 's/[[:space:]]*$//')
  if [ -n "$check" ]; then
    log=$(mktemp); if bash -c "$check" >"$log" 2>&1; then echo "checks passed: $check"; else tail -40 "$log"; die "checks failed: $check"; fi
  fi
  if [ -f "$summary" ]; then
    git rm -q -- "$summary"; if [ -f "$plan" ]; then git rm -q -- "$plan"; fi
    git commit -qm "$done_msg"
  elif [ -n "$(git log --fixed-strings --grep="$done_msg" --format=%h "origin/$base..HEAD")" ]; then
    echo "working files already removed by an earlier run: continuing"
  else die "no summary at $summary"; fi
  [ -n "$check" ] || die "working files removed and committed, but no '- Check:' command in .claude/workflow.md: run the project's tests and lint yourself, then push"
  git push -q
  draft=$(gh pr view "$pr" --json isDraft --jq .isDraft) || die "can't read PR #$pr"
  if [ "$draft" = "true" ]; then gh pr ready "$pr"; fi
  echo "READY: now run  gh pr merge $pr --merge --match-head-commit $(git rev-parse HEAD)";;
teardown)
  pr=$2 branch=$3 base=$4 worktree=$5
  [ "$(gh pr view "$pr" --json state --jq .state)" = "MERGED" ] || die "PR #$pr is not MERGED"
  git fetch -q origin
  tip=$(git rev-parse "$branch")
  git merge-base --is-ancestor "$tip" "origin/$base" || die "$branch is not contained in origin/$base"
  if [ -d "$worktree" ] && [ "$(cd "$worktree" && pwd -P)" != "$(pwd -P)" ]; then git worktree remove "$worktree" || echo "NOTE: remove it by hand: git worktree remove $worktree"; fi
  git branch -d "$branch" || echo "NOTE: local branch $branch not deleted"
  git push -q origin --delete "$branch" 2>/dev/null || echo "NOTE: remote branch $branch already gone"
  echo "DONE: merged and cleaned up";;
*) die "usage: finish.sh prepare|teardown ...";;
esac
