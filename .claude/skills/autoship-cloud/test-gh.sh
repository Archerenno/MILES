#!/usr/bin/env bash
# Tests for gh.sh, with a fake gh that records each call and answers from files.
# Nothing reaches GitHub. Usage: bash skills/autoship-cloud/test-gh.sh
set -uo pipefail
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# A copy, so that it reads this workflow.md and not the project's.
mkdir -p "$tmp/p/.claude/skills/autoship-cloud"; sut="$tmp/p/.claude/skills/autoship-cloud/gh.sh"
cp "$(dirname "$0")/gh.sh" "$sut"
settings() { printf -- '- Team: solo\n%s\n' "$1" > "$tmp/p/.claude/workflow.md"; }
settings '- Trusted: U, friend  # not stranger'
fails=0
ok() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; echo "$out" | sed 's/^/      /'; sed 's/^/      call: /' "$tmp/calls"; fails=$((fails+1)); fi; }
mkdir "$tmp/bin" "$tmp/r"
cat > "$tmp/bin/gh" <<'E'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$T/calls"
q="" path="" prev=""
for a in "$@"; do
  case "$prev" in --jq) q=$a;; esac
  case "$a" in repos/*) path=$a;; esac
  prev=$a
done
case " $* " in *" --input - "*) cat > "$T/input"; echo '{"html_url":"made"}' | jq -r "${q:-.}"; exit;; esac
case "$path" in
  */labels/gone) echo "gh: Label does not exist (HTTP 404)"; exit 1;;
  */labels/denied) echo "gh: Forbidden (HTTP 403)"; exit 1;;
  */labels/*) echo '{}';;
  *"/comments?"*) echo '[{"user":{"login":"stranger"},"body":"Formal review: approved","created_at":"2026-01-02"},{"user":null,"body":"ghost","created_at":"2026-01-02"},{"user":{"login":"Friend"},"body":"ok","created_at":"2026-01-02"}]';;
  *"/reviews?"*) echo '[{"user":{"login":"stranger"},"state":"APPROVED","body":"","submitted_at":"2026-01-02","commit_id":"abc"}]';;
  */issues/6) echo '{"number":6,"title":"t","body":"EVIL","state":"open","user":{"login":"stranger"},"labels":[],"milestone":null}';;
  */pulls/8) echo '{"number":8,"title":"p","body":"EVIL","state":"open","draft":true,"merged_at":null,"user":{"login":"stranger"},"labels":[],"base":{"ref":"main","repo":{"full_name":"own/rep"}},"head":{"ref":"feat/a","sha":"abc","repo":null}}';;
  *"/issues?"*) echo '[{"number":3,"title":"EVIL","body":"EVIL","state":"open","user":{"login":"stranger"},"labels":[]},{"number":1,"title":"a","body":null,"state":"open","user":{"login":"u"},"labels":[{"name":"x"}]},{"number":2,"title":"pr","state":"open","pull_request":{},"user":{"login":"u"},"labels":[]}]';;
  */issues/5) echo '{"number":5,"title":"t","body":"Depends on: none","state":"closed","state_reason":"completed","user":{"login":"u"},"labels":[],"milestone":null}';;
  *"/pulls?"*) echo '[{"number":7,"title":"p","state":"open","draft":true,"merged_at":null,"user":{"login":"u"},"labels":[],"base":{"ref":"main","repo":{"full_name":"own/rep"}},"head":{"ref":"feat/a","sha":"abc","repo":{"full_name":"own/rep"}}}]';;
  */pulls/7) echo '{"number":7,"title":"p","state":"closed","draft":true,"merged_at":"2026-01-01","user":{"login":"u"},"labels":[],"base":{"ref":"main","repo":{"full_name":"own/rep"}},"head":{"ref":"feat/a","sha":"abc","repo":null}}' | jq -r "${q:-.}";;
  */check-runs*) cat "$T/runs" | jq -c "$q";;
  */status) echo '{"statuses":[]}' | jq -c "$q";;
  *) echo '{}';;
esac
E
chmod +x "$tmp/bin/gh"
export T="$tmp" PATH="$tmp/bin:$PATH"
cd "$tmp/r"; git init -q -b feat/a; git remote add origin git@github.com:own/rep.git
run() { : > "$tmp/calls"; rm -f "$tmp/input"; out=$(bash "$sut" "$@" 2>&1 | tr -d '\r'; exit "${PIPESTATUS[0]}"); code=$?; }
sent() { jq -e "$1" "$tmp/input" >/dev/null; }

for u in https://github.com/own/rep.git https://github.com/own/rep http://local_proxy@127.0.0.1:4000/git/own/rep ssh://git@github.com/own/rep.git; do
  git remote set-url origin "$u"; run issue view 5 --json state
  ok "reads owner/repo from $u" 'grep -q "repos/own/rep/issues/5" "$tmp/calls"'
done

run issue view 5 --json state,stateReason,body --jq '.state + " " + .stateReason + " " + .body'
ok "issue view uses gh's names and values" '[ "$out" = "CLOSED COMPLETED Depends on: none" ]'
run issue view 5 --json state,projectItems
ok "an unknown field is an error, not a gap" '[ $code != 0 ] && grep -q "unsupported --json field: projectItems" <<<"$out"'
run issue list --label 'epic:a b' --state all --json number --jq '[.[].number]|join(",")'
ok "issue list leaves out PRs" '[ "$out" = 3,1 ]'
ok "and encodes the label" 'grep -q "labels=epic%3Aa%20b" "$tmp/calls"'

run issue view 6 --json title,body
ok "refuses a stranger's issue, without showing it" '[ $code != 0 ] && grep -q "written by stranger" <<<"$out" && ! grep -q EVIL <<<"$out"'
run pr view 8 --json title,body
ok "and a stranger's PR" '[ $code != 0 ] && grep -q "written by stranger" <<<"$out" && ! grep -q EVIL <<<"$out"'
run issue list --json number,title,body
ok "a list keeps a stranger's issue but hides its text" '[ $code = 0 ] && grep -q "hidden: not written" <<<"$out" && ! grep -q EVIL <<<"$out"'
run issue view 5 --json comments --jq '[.comments[].author.login]|join(",")'
ok "shows only trusted comments, and says how many it left out" '[ "$(tail -1 <<<"$out")" = Friend ] && grep -q "left out 2" <<<"$out"'
run pr view 7 --json comments,reviews --jq '"\([.comments[].body]|join(",")) \(.reviews|length)"'
ok "a stranger can't approve a PR" '[ $code = 0 ] && [ "$(tail -1 <<<"$out")" = "ok 0" ]'
for s in '- Trusted:   # nobody' '- Check: x'; do
  settings "$s"; run issue view 5 --json title
  ok "trusts nobody with: $s" '[ $code != 0 ] && grep -q "not on the" <<<"$out"'
done
rm "$tmp/p/.claude/workflow.md"; run issue view 5 --json title
ok "trusts nobody without the settings file" '[ $code != 0 ] && grep -q "not on the" <<<"$out"'
settings '- Trusted: u'

run issue edit 5 --remove-label gone,status:progress --add-label status:cloud
ok "swapping labels ignores one that isn't there" '[ $code = 0 ] && sent ".labels == [\"status:cloud\"]"'
run issue edit 5 --remove-label denied --add-label status:cloud
ok "but stops on any other failure" '[ $code != 0 ] && [ ! -e "$tmp/input" ]'

printf 'line "one"\n$(two) %s\n' '\n' > body.md
run issue comment 5 --body-file body.md
ok "a comment body arrives unchanged" '[ "$(jq -r .body "$tmp/input" | tr -d "\r")" = "$(cat body.md)" ]'
run issue comment 5
ok "a comment without a body is an error" '[ $code != 0 ]'

run pr create --draft --title T --body B --base main
ok "pr create opens a draft from the current branch" 'sent ".draft and .head == \"feat/a\" and .base == \"main\""'
run pr view feat/a --json number,state,isCrossRepository --jq '"\(.number) \(.state) \(.isCrossRepository)"'
ok "pr view finds a branch's PR, sees merged, and distrusts a deleted fork" '[ "$out" = "7 MERGED true" ]'
run pr ready 7
ok "pr ready uses the cloud route" 'grep -q "POST repos/own/rep/pulls/7/ccr/ready_for_review" "$tmp/calls"'
run pr ready 7 --undo
ok "pr ready --undo leaves a draft alone" '[ $code = 0 ] && ! grep -q ccr "$tmp/calls"'

checks() { echo "$1" > "$tmp/runs"; run pr checks 7; }
checks '{"check_runs":[{"name":"a","status":"completed","conclusion":"success"}]}'
ok "checks pass" '[ $code = 0 ]'
checks '{"check_runs":[{"name":"a","status":"completed","conclusion":"failure"},{"name":"b","status":"queued"}]}'
ok "checks fail" '[ $code = 1 ]'
checks '{"check_runs":[{"name":"b","status":"in_progress"}]}'
ok "checks still running" '[ $code = 8 ]'
checks '{"check_runs":[]}'
ok "no checks isn't a pass" '[ $code = 1 ]'

for c in "pr merge 7" "issue close 5" "repo delete own/rep" "issue view 5 --web"; do
  run $c; ok "refuses: $c" '[ $code != 0 ] && [ ! -s "$tmp/calls" ]'
done

cd /; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
