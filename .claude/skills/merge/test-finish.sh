#!/usr/bin/env bash
# Tests for finish.sh prepare: conflicts, checks and cleanup, in a throwaway repo
# with a fake gh. Usage: bash skills/merge/test-finish.sh
set -uo pipefail
finish="$(cd "$(dirname "$0")" && pwd)/finish.sh"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fails=0
ok() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; echo "$out" | sed 's/^/      /'; fails=$((fails+1)); fi; }
mkdir "$tmp/bin"; cat > "$tmp/bin/gh" <<'E'
#!/bin/bash
case "$*" in *isDraft*) echo true;; *--jq*) jq -r "${@: -1}" "$GH_JSON" | tr -d '\r';; esac
E
export GH_JSON="$tmp/pr.json"
chmod +x "$tmp/bin/gh"
export PATH="$tmp/bin:$PATH" CLAUDE_CODE_SESSION_ID=test; unset CLAUDE_PROJECT_DIR
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com

setup() { # a repo with a feature branch in ./w and the base in ./b
  rm -rf "$tmp/r"; mkdir "$tmp/r"; cd "$tmp/r"
  git init -q --bare -b main o.git; git clone -q o.git b 2>/dev/null; cd b
  git config core.autocrlf false
  mkdir -p docs/summaries plan .claude/state src
  echo "- Check: test ! -e broken" > .claude/workflow.md; echo ".claude/state/" > .gitignore
  printf 'one\nend\n' > docs/TODO.md; echo readme > README.md; echo a > src/a.txt
  git add -A; git commit -qm base; git push -q origin HEAD:main 2>/dev/null
  cd ..; git clone -q o.git w; cd w; git config core.autocrlf false; git checkout -qb feat/x
  mkdir -p plan docs/summaries; echo p > plan/x.md; echo 'Criticality: low' > docs/summaries/PR1_x.md
}
on_base() { (cd "$tmp/r/b" && eval "$1" && git add -A && git commit -qm "$2" && git push -q origin HEAD:main 2>/dev/null); }
commit() { git add -A; git commit -qm "$1"; git push -q -u origin feat/x 2>/dev/null; mkdir -p .claude/state; echo finish-cleanup > .claude/state/current-stage-test; }
prepare() { out=$(bash "$finish" prepare 1 plan/x.md docs/summaries/PR1_x.md main 2>&1); code=$?; }

setup; printf 'one\nmine\nend\n' > docs/TODO.md; commit feature
on_base "printf 'one\ntheirs\nend\n' > docs/TODO.md" base1
prepare; ok "docs-only conflict reports DOCS_CONFLICT" '[ $code = 1 ] && grep -q "DOCS_CONFLICT.*docs/TODO.md" <<<"$out"'
ok "and leaves the merge open to resolve" '[ -f .git/MERGE_HEAD ]'
printf 'one\ntheirs\nmine\nend\n' > docs/TODO.md; git add -A; git commit -q --no-edit
on_base "printf 'one\ntheirs\nagain\nend\n' > docs/TODO.md; echo changed > README.md" base2
prepare; ok "a second docs conflict in a row is still DOCS_CONFLICT" 'grep -q "DOCS_CONFLICT" <<<"$out"'
printf 'one\ntheirs\nagain\nmine\nend\n' > docs/TODO.md; git add -A; git commit -q --no-edit
prepare; ok "then prepare finishes" '[ $code = 0 ] && grep -q READY <<<"$out"'
ok "with the plan and summary deleted and pushed" '[ ! -e plan/x.md ] && [ ! -e docs/summaries/PR1_x.md ] && [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/feat/x)" ]'

# The session can have started in a worktree that is neither this one nor the first.
setup; echo x > src/b.txt; commit feature; git worktree add -q ../s main 2>/dev/null || git worktree add -q -b s ../s
mkdir -p ../s/.claude/state; mv .claude/state/current-stage-test ../s/.claude/state/current-stage-other
prepare; ok "another session's marker doesn't count" '[ $code = 1 ] && grep -q "stage marker" <<<"$out"'
mv ../s/.claude/state/current-stage-other ../s/.claude/state/current-stage-test
prepare; ok "the marker is found in the worktree the session started in" '[ $code = 0 ] && grep -q READY <<<"$out"'

setup; echo mine > src/a.txt; echo mine > README.md; commit feature
on_base "echo theirs > src/a.txt; echo theirs > README.md" base1
prepare; ok "a code conflict reports MERGE_CONFLICT with every file" 'grep -q "MERGE_CONFLICT.*README.md src/a.txt" <<<"$out"'
ok "and undoes the merge" '[ ! -f .git/MERGE_HEAD ] && [ -z "$(git status --porcelain)" ]'

setup; mkdir -p other/docs; echo mine > other/docs/a.md; commit feature
on_base "mkdir -p other/docs; echo theirs > other/docs/a.md" base1
prepare; ok "a docs folder elsewhere is not treated as docs" 'grep -q "STOP: MERGE_CONFLICT" <<<"$out"'

setup; echo x > src/b.txt; commit feature
on_base "echo x > broken" base1
prepare; ok "failing checks after the base merges in stop the run" '[ $code = 1 ] && grep -q "checks failed" <<<"$out"'
ok "and keep the plan and summary for a revision" '[ -e plan/x.md ] && [ -e docs/summaries/PR1_x.md ]'

setup; mkdir -p docs/manual-tests; echo x > docs/manual-tests/x.md; commit feature
on_base "mkdir -p docs/manual-tests; echo y > docs/manual-tests/y.md" base1
prepare; ok "two features adding manual tests don't conflict" '[ $code = 0 ] && [ -e docs/manual-tests/x.md ] && [ -e docs/manual-tests/y.md ]'

# The rating has to cover what is merged.
s=docs/summaries/PR1_x.md
rate() { printf 'Criticality: %s\nRated: %s\n' "$1" "$(git rev-parse HEAD)" > $s; commit "rate $1"; }
stops() { why=$2; ok "$1" '[ $code = 1 ] && grep -qE "STOP: $why" <<<"$out" && [ -e $s ]'; }
gh_says() { printf '{"author":{"login":"me"},"comments":[%s],"reviews":[%s]}' "$1" "$2" > "$GH_JSON"; }
approval() { printf '{"body":"Formal review: approved","authorAssociation":"%s","createdAt":"%s"}' "$1" "$2"; }
review() { printf '{"state":"APPROVED","author":{"login":"%s"},"authorAssociation":"MEMBER","submittedAt":"%s"}' "$1" "$2"; }
gh_says "" ""

setup; echo x > src/b.txt; commit feature; rate med; echo y > src/b.txt; commit fix
prepare; stops "code changed after the rating" "RERATE: changed after it was rated med: src/b.txt"
rate med; prepare; ok "rated again at the same level, it goes through" '[ $code = 0 ] && grep -q "READY.*--match-head-commit $(git rev-parse HEAD)" <<<"$out"'

setup; echo x > src/b.txt; commit feature; echo y > src/b.txt; commit fix
prepare; stops "an older summary without a Rated line is covered too" "RERATE.*src/b.txt"

setup; echo mine > src/a.txt; commit feature; rate low
on_base "echo theirs > src/a.txt" base1
git fetch -q; git merge -q origin/main >/dev/null 2>&1; echo both > src/a.txt; git add -A; git commit -q --no-edit
prepare; stops "a conflict fix nobody reviewed" "CONFLICT_UNREVIEWED.*src/a.txt"
fix=$(git rev-parse HEAD); echo "Conflict fix reviewed: $fix" >> $s; commit reviewed; echo y > src/b.txt; commit change
prepare; stops "a reviewed conflict fix doesn't cover a later change" "RERATE.*src/b.txt"
git reset -q --hard HEAD~1; git push -qf origin feat/x 2>/dev/null
on_base "echo again > src/a.txt" base2
git fetch -q; git merge -q origin/main >/dev/null 2>&1; echo all > src/a.txt; git add -A; git commit -q --no-edit
prepare; stops "nor a second conflict fix" "CONFLICT_UNREVIEWED.*src/a.txt"
echo "Conflict fix reviewed: $(git rev-parse HEAD)" >> $s; commit reviewed
prepare; ok "once reviewed, a conflict fix needs no new rating" '[ $code = 0 ]'

setup; on_base "seq 9 > src/n.txt" base0; rm -r plan docs/summaries; git fetch -q; git reset -q --hard origin/main
mkdir -p plan docs/summaries; echo p > plan/x.md; sed -i 's/^1$/mine/' src/n.txt; commit feature; rate low
on_base "sed -i 's/^9\$/theirs/' src/n.txt; echo z > src/z.txt" base1
prepare; ok "the base merging cleanly into the same file is no change" '[ $code = 0 ] && grep -q mine src/n.txt && grep -q theirs src/n.txt'

setup; echo x > src/b.txt; commit feature; rate low; echo more >> docs/TODO.md; echo more >> README.md; commit docs
prepare; ok "docs may change after the rating" '[ $code = 0 ]'
echo y > src/b.txt; commit "fix after the summary was removed"
prepare; ok "a change after an earlier run removed the summary still stops" '[ $code = 1 ] && grep -q "STOP: RERATE.*src/b.txt" <<<"$out"'

setup; echo x > src/b.txt; echo none > $s; commit feature
prepare; stops "a summary without a rating" "RERATE"

setup; echo x > src/b.txt; commit feature; rate high
prepare; stops "high without an approval" "NOT_APPROVED"
gh_says "$(approval OWNER 2001-01-01T00:00:00Z)" ""; prepare; stops "high approved before it was last rated" "NOT_APPROVED"
gh_says "$(approval NONE 2099-01-01T00:00:00Z)" ""; prepare; stops "high approved by a stranger" "NOT_APPROVED"
gh_says "$(approval OWNER 2099-01-01T00:00:00Z)" ""; prepare; ok "high with an approval goes through" '[ $code = 0 ]'

setup; echo x > src/b.txt; commit feature; rate med; echo "Criticality: high" >> $s; commit raise; gh_says "" ""
prepare; stops "with two ratings, the higher one counts" "NOT_APPROVED"

setup; echo x > src/b.txt; commit feature; rate critical
gh_says "$(approval OWNER 2099-01-01T00:00:00Z)" "$(review me 2099-01-01T00:00:00Z)"; prepare; stops "critical approved only by its author" "NOT_APPROVED"
gh_says "" "$(review other 2099-01-01T00:00:00Z)"; prepare; ok "critical approved by somebody else goes through" '[ $code = 0 ]'

cd /; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
