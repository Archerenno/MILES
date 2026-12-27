#!/usr/bin/env bash
# Tests for ready-label.sh, with a fake gh that keeps the PR's labels in a file.
# Nothing reaches GitHub. Usage: bash skills/merge/test-ready-label.sh
set -uo pipefail
sut="$(cd "$(dirname "$0")" && pwd)/ready-label.sh"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export T="$tmp" PATH="$tmp/bin:$PATH"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com
fails=0
ok() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; echo "$out" | sed 's/^/      /'; fails=$((fails+1)); fi; }
mkdir "$tmp/bin"
cat > "$tmp/bin/gh" <<'E'
#!/usr/bin/env bash
case "$*" in
  *"-X DELETE repos/own/rep/issues/7/labels/review:ready"*)
    if [ -e "$T/denied" ]; then echo "gh: Forbidden (HTTP 403)"; exit 1; fi
    if [ -e "$T/on" ]; then rm "$T/on"; else echo "gh: Label does not exist (HTTP 404)"; exit 1; fi;;
  *"-X DELETE repos/own/rep/issues/7/labels/criticality:"*)
    a=$*; l=${a##*:}; if [ -e "$T/c-$l" ]; then rm "$T/c-$l"; else echo "gh: Label does not exist (HTTP 404)"; exit 1; fi;;
  *"repos/own/rep/issues/7/labels -f labels[]=criticality:"*) a=$*; touch "$T/c-${a##*:}";;
  *"repos/own/rep/pulls/7 --jq .head.sha"*) git --git-dir="$T/own/rep.git" rev-parse feat/x;;
  *"repos/own/rep/issues/7/labels -f labels[]=review:ready"*) touch "$T/on";;
  *"repos/own/rep/labels "*) echo "gh: Validation Failed (HTTP 422)"; exit 1;;
  *) echo "unexpected: gh $*" >&2; exit 1;;
esac
E
chmod +x "$tmp/bin/gh"
s=docs/summaries/PR7_x.md
mkdir -p "$tmp/own"; git init -q --bare -b main "$tmp/own/rep.git"
git clone -q "$tmp/own/rep.git" "$tmp/w" 2>/dev/null; cd "$tmp/w"
git config core.autocrlf false; git checkout -q -b main 2>/dev/null
mkdir -p src docs/summaries; echo a > src/a.txt; echo a > docs/a.md; git add -A; git commit -qm base; git push -q origin main 2>/dev/null
git checkout -qb feat/x
commit() { git add -A; git commit -qm "$1"; git push -q -u origin feat/x 2>/dev/null; }
rate() { printf 'Criticality: %s\nRated: %s\n' "$1" "$(git rev-parse HEAD)" > $s; commit rate; }
on() { out=$(bash "$sut" on 7 $s main 2>&1); code=$?; }
off() { out=$(bash "$sut" off 7 2>&1); code=$?; }
labelled() { [ -e "$tmp/on" ]; }
rated() { [ "$(cd "$tmp"; echo c-*)" = "c-$1" ]; } # that criticality label, and no other

echo b > src/a.txt; commit feature
on; ok "no summary: not labelled" '[ $code = 1 ] && ! labelled && grep -q "NOT READY: no summary" <<<"$out"'
rate high; on; ok "rated at the latest code: labelled, high included" '[ $code = 0 ] && labelled'
echo more >> docs/a.md; commit docs; on; ok "docs may change after the rating" '[ $code = 0 ] && labelled'
echo c > src/a.txt; commit fix; on
ok "code changed after the rating: the label comes off" '[ $code = 1 ] && ! labelled && grep -q "RERATE.*src/a.txt" <<<"$out"'
rate high; on; ok "rated again: labelled again" '[ $code = 0 ] && labelled'
for l in low med; do rate $l; on; ok "now rated $l: the label comes off, without an error" '[ $code = 0 ] && ! labelled'; ok "and it is labelled $l alone" "rated $l"; done
rate critical; on; ok "critical is labelled" '[ $code = 0 ] && labelled && rated critical'
rate high; on
echo d >> docs/a.md; git commit -qam unpushed; on
ok "unpushed commits: not labelled" '[ $code = 1 ] && ! labelled && grep -q "latest commit" <<<"$out"'
git push -q 2>/dev/null; on; ok "labelled once pushed" '[ $code = 0 ] && labelled'
git checkout -q main; echo theirs > src/a.txt; git commit -qam theirs; git push -q origin main 2>/dev/null
git checkout -q feat/x; on
ok "conflicts with the base: the label comes off" '[ $code = 1 ] && ! labelled && rated high && grep -q "CONFLICTS with main in: src/a.txt" <<<"$out"'
git merge -q main >/dev/null 2>&1; echo both > src/a.txt; commit merge; on
ok "a conflict fix nobody reviewed: the label comes off" '[ $code = 1 ] && ! labelled && grep -q CONFLICT_UNREVIEWED <<<"$out"'
echo "Conflict fix reviewed: $(git rev-parse HEAD)" >> $s; commit reviewed; on
ok "labelled once it is reviewed" '[ $code = 0 ] && labelled'
out=$(bash "$sut" rate 7 $s main 2>&1); code=$?
ok "rate sets the rating, and takes the label off until Verify has run" '[ $code = 0 ] && ! labelled && rated high'
on; off; ok "off takes it off, and leaves the rating" '[ $code = 0 ] && ! labelled && rated high'
off; ok "off twice is fine" '[ $code = 0 ]'
touch "$tmp/on" "$tmp/denied"; off; ok "off says so when it fails" '[ $code != 0 ] && grep -q Forbidden <<<"$out"'
rm "$tmp/denied"; out=$(bash "$sut" on 7 2>&1); code=$?; ok "missing arguments: usage" '[ $code = 2 ] && grep -q usage <<<"$out"'

cd /; [ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
