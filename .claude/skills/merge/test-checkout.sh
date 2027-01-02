#!/usr/bin/env bash
# Tests for checkout.sh, with real git in a temporary folder. Usage: bash skills/merge/test-checkout.sh
set -uo pipefail
script=$(cd "$(dirname "$0")" && pwd)/checkout.sh
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
fails=0 b=feat/issue-1-x
ok() { if [ "$2" = yes ]; then echo "ok    $1"; else fails=$((fails+1)); echo "FAIL  $1"; cat "$tmp/out"; fi; }
is() { "$@" >/dev/null 2>&1 && echo yes || echo no; }
save() { mkdir -p "$(dirname "$1/$2")"; echo "$3" >"$1/$2"; git -C "$1" add -A; git -C "$1" commit -qm "$3"; }
setup() { # main = the laptop, cloud = another clone
  rm -rf "$tmp/r"; mkdir "$tmp/r"; cd "$tmp/r" || exit 1
  git init -q --bare -b main o.git; git clone -q o.git main 2>/dev/null; git -C main checkout -q -b main 2>/dev/null; save main a.txt one; git -C main push -q origin main
  git clone -q o.git cloud; git -C cloud checkout -q -b $b; save cloud docs/s.md summary; git -C cloud push -q origin $b
  cd main || exit 1
}
run() { bash "$script" $b main ../wt >"$tmp/out" 2>"$tmp/err"; code=$?; cat "$tmp/err" >>"$tmp/out"; }
cloud() { save ../cloud code.txt fix; git -C ../cloud push -q origin $b; }
same() { [ "$(git -C "$1" rev-parse HEAD)" = "$(git -C ../cloud rev-parse HEAD)" ]; }

setup; run; ok "makes a worktree" "$(is same ../wt)"
run; ok "uses one that is already right" "$([ $code = 0 ] && is same ../wt)"
cloud; run; ok "replaces one the cloud has moved past" "$([ $code = 0 ] && is same ../wt)"
ok "and leaves no spare branch when nothing was unpushed" "$([ -z "$(git branch --list 'old/*')" ] && echo yes)"

setup; run; save ../wt docs/s.md removed; tip=$(git -C ../wt rev-parse HEAD); cloud; run
ok "puts a failed merge attempt aside" "$([ $code = 0 ] && is same ../wt)"
ok "and keeps its commits" "$([ "$(git for-each-ref --format='%(objectname)' refs/heads/old)" = "$tip" ] && echo yes)"

setup; run; save . b.txt two; git push -q origin main; git -C ../wt merge -q --no-edit origin/main; cloud; run
ok "a merge of the base doesn't count as work" "$([ $code = 0 ] && is same ../wt)"

setup; run; save ../wt mine.txt mine; tip=$(git -C ../wt rev-parse HEAD); cloud; run
ok "stops for unpushed code" "$([ $code = 1 ] && grep -q "isn't on GitHub" "$tmp/out" && [ "$(git -C ../wt rev-parse HEAD)" = "$tip" ] && echo yes)"

setup; run; echo x >../wt/a.txt; cloud; run
ok "stops for uncommitted changes" "$([ $code = 1 ] && grep -q uncommitted "$tmp/out" && [ "$(cat ../wt/a.txt)" = x ] && echo yes)"

setup; git fetch -q; git worktree add -q ../elsewhere -b $b origin/$b; cloud; run
ok "finds a worktree in another place" "$([ $code = 0 ] && [ ! -d ../elsewhere ] && is same ../wt)"

setup; git fetch -q; git checkout -q $b; cloud; run
ok "never removes the main checkout" "$([ $code = 1 ] && [ -f a.txt ] && [ "$(git branch --show-current)" = $b ] && echo yes)"

cd /; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
