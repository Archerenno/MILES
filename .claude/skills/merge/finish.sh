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

case "${1:-}" in
prepare)
  pr=$2 plan=$3 summary=$4 base=$5
  [ -z "$(git status --porcelain)" ] || die "worktree has uncommitted changes"
  case "$plan" in plan/epics/*|*..*) die "refusing to delete $plan";; plan/*.md) ;; *) die "unexpected plan path $plan";; esac
  case "$summary" in *..*) die "unexpected summary path $summary";; docs/summaries/*.md) ;; *) die "unexpected summary path $summary";; esac
  done_msg="docs: remove the working files for PR #$pr"
  git fetch -q origin
  git merge --no-edit "origin/$base" || die "MERGE_CONFLICT with $base in: $(git diff --name-only --diff-filter=U | tr '\n' ' ')"
  if [ -f "$summary" ]; then
    git rm -q -- "$summary"; if [ -f "$plan" ]; then git rm -q -- "$plan"; fi
    git commit -qm "$done_msg"
  elif [ -n "$(git log --fixed-strings --grep="$done_msg" --format=%h "origin/$base..HEAD")" ]; then
    echo "working files already removed by an earlier run: continuing"
  else die "no summary at $summary"; fi
  check=$(sed -n 's/^- Check:[[:space:]]*\([^#]*\).*/\1/p' .claude/workflow.md 2>/dev/null | head -1 | sed 's/[[:space:]]*$//')
  [ -n "$check" ] || die "working files removed and committed, but no '- Check:' command in .claude/workflow.md: run the project's tests and lint yourself, then push"
  log=$(mktemp); if bash -c "$check" >"$log" 2>&1; then echo "checks passed: $check"; else tail -40 "$log"; die "checks failed: $check"; fi
  git push -q
  draft=$(gh pr view "$pr" --json isDraft --jq .isDraft) || die "can't read PR #$pr"
  if [ "$draft" = "true" ]; then gh pr ready "$pr"; fi
  echo "READY: now run  gh pr merge $pr --merge";;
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
