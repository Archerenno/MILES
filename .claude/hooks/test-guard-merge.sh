#!/usr/bin/env bash
# Tests for guard-merge.sh. Run: bash .claude/hooks/test-guard-merge.sh
# Commands are only passed to the hook as text. None of them are run.

hook="$(cd "$(dirname "$0")" && pwd)/guard-merge.sh"
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
mkdir -p "$tmp/.claude/state"
echo finish-cleanup > "$tmp/.claude/state/current-stage-done"
export CLAUDE_PROJECT_DIR="$tmp"

# Empty repos, each on one branch, so the hook can look up where a merge lands.
repos="$tmp/repos"
for b in feature main master; do
  git init -q "$repos/$b" && git -C "$repos/$b" symbolic-ref HEAD "refs/heads/$b"
done
mkdir "$repos/none"

fails=0 count=0
check() { # check <allow|block> <command> [session] [repo the session is in]
  # Through stdin, because Git Bash rewrites /paths in arguments.
  printf '%s' "$2" | jq -Rs --arg s "${3:-working}" --arg d "$repos/${4:-feature}" '{session_id: $s, cwd: $d, tool_input: {command: .}}' | bash "$hook" 2>/dev/null
  case $? in 0) got=allow ;; 2) got=block ;; *) got=error ;; esac
  count=$((count + 1))
  if [ "$got" != "$1" ]; then
    fails=$((fails + 1))
    printf 'FAIL: expected %s, got %s: %s\n' "$1" "$got" "$2"
  fi
}

# Bringing main into a working branch
check allow 'git merge main'
check allow 'git merge origin/main'
check allow 'git fetch -q && git merge --no-edit origin/main'
check allow 'git merge -m "Bring in main" origin/main 2>&1 | tail -5'
check allow 'git -C ../other-worktree merge origin/main'
check allow 'git merge --abort'
check allow 'git merge --continue'

# Projects whose base is master
check allow 'git merge origin/master'
check allow 'git merge master'
check block 'git merge origin/master feat/x'

# Bringing dev into a working branch, but never into main or master
check allow 'git merge origin/dev'
check allow 'git merge dev'
check allow 'git fetch -q && git merge --no-edit origin/dev 2>&1 | tail -5'
check allow 'git merge origin/dev && npm test'
check allow 'cd ../feature && git merge origin/dev' working main
check allow 'git -C ../feature merge origin/dev' working main
check allow 'bash -c "git merge origin/dev"'
check block 'git merge origin/dev' working main
check block 'git merge dev' working main
check block 'git merge origin/dev' working master
check block 'cd ../main && git merge origin/dev'
check block 'git -C ../main merge origin/dev'
check block 'git merge origin/dev; cd ../main; git merge origin/dev'
check block 'bash -c "cd ../main && git merge dev"'
check block 'git checkout main && git merge dev'
check block 'git switch main; git merge origin/dev'
check block 'git --git-dir=../main/.git merge origin/dev'
check block 'cd "$WT" && git merge origin/dev'
check block 'git merge origin/dev' working none
check block 'git merge origin/develop'
check block 'git merge origin/dev feat/x'
check allow 'git merge dev' done main

# Other merges
check block 'git merge feat/x'
check block 'git merge'
check block 'git merge origin/main feat/x'
check block 'git merge origin/maintenance'
check block 'git merge --continue feat/x'
check block 'git merge "$BRANCH"'
check block 'git checkout main && git merge --no-ff feat/x'
check block 'git -C ../other-worktree merge feat/x'
check block 'git -c user.name=x merge feat/x'
check block 'cd repo; GIT_EDITOR=true git merge feat/x'
check block 'if true; then git merge feat/x; fi'
check block 'bash -c "git merge feat/x"'
check block 'eval "git merge feat/x"'
check block 'echo "$(git merge feat/x)"'
check block 'echo `git merge feat/x`'
check block $'bash <<\'E\'\ngit merge feat/x\nE'
check block $'echo $((1<<2))\ngit merge feat/x'
check block $'cat <<\'E\'\ntext\nE\ngit merge feat/x'
check block $'git \\\n  merge feat/x'
check block 'gh pr merge 12 --squash'
check block 'gh -R a/b pr merge 12'
check block 'gh pr -R a/b merge 12'
check block 'gh api -X PUT repos/a/b/pulls/12/merge'
check block 'gh api --method PUT "repos/$R/pulls/$N/merge" -f merge_method=merge'
check block 'gh api -X PUT /repos/a/b/pulls/12/ccr/auto_merge'
check block 'gh api repos/a/b/merges -f base=main -f head=feat/x'
check block 'gh api graphql -f query="mutation { mergePullRequest(input: {}) { clientMutationId } }"'
check allow 'gh api repos/a/b/pulls/12'
check allow 'gh api repos/a/b/pulls/12/files'
check allow 'gh api repos/a/b/pulls -f title=x -f head=feat/merge -f base=main'
check allow 'gh api repos/a/b/pulls/12/merge' done

# Read-only relatives
check allow 'git merge-base main HEAD'
check allow 'git merge-tree --write-tree origin/main HEAD'
check allow 'gh pr view 12 --json mergeable'
check allow 'git log --merges'

# The words as plain text
check allow 'grep -rnE "guard-merge|git merge|origin/main" .claude'
check allow "grep -rn 'gh pr merge' README.md"
check allow 'git commit -m "Explain git merge and gh pr merge" -- plan/MASTER_PLAN.md'
check allow $'python - <<\'E\'\nprint("confirm or change")\nopen("plan/MASTER_PLAN.md")\nE'
check allow $'git commit -F - -- plan/a.md <<\'E\'\nStop git merge feat/x; rm plan/a.md\nE'
check allow 'echo done # then git merge feat/x'

# Deleting working files
check block 'rm plan/issue-1.md'
check block 'rm -rf "docs/summaries/PR1.md"'
check block 'rm -rf plan'
check block 'rm ./plan/a.md'
check block 'rm "$ROOT/plan/a.md"'
check block '/bin/rm plan/a.md'
check block 'git rm -q plan/a.md docs/summaries/b.md'
check block 'ls && rm plan/a.md'
check block 'find plan/ -name "*.md" -exec rm {} +'
check block 'ls docs/summaries/a.md | xargs rm docs/summaries/b.md'
check allow 'rm private/planning/draft.md'
check allow 'rm /tmp/x.txt; git add plan/MASTER_PLAN.md'
check allow 'ls plan/ docs/summaries/'

# Finish-cleanup may do all of it
check allow 'gh pr merge 12' done
check allow 'git merge feat/x' done
check allow 'git rm plan/a.md' done

echo "$((count - fails)) of $count passed"
[ "$fails" -eq 0 ]
