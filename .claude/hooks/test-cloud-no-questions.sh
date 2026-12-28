#!/usr/bin/env bash
# Tests for cloud-no-questions.sh. Run: bash .claude/hooks/test-cloud-no-questions.sh

hook="$(cd "$(dirname "$0")" && pwd)/cloud-no-questions.sh"
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
echo '{"message":"Read .claude/skills/autoship-cloud/SKILL.md and follow it. ARGUMENTS: 12 --resume"}' > "$tmp/pipeline"
echo '{"message":"Help me with a bug"}' > "$tmp/other"

fails=0 count=0
check() { # check <ask|deny> <CLAUDE_CODE_REMOTE> <transcript> <name>
  out=$(jq -n --arg t "$3" '{tool_name: "AskUserQuestion", transcript_path: $t}' | CLAUDE_CODE_REMOTE="$2" bash "$hook") || out=error
  if [ -z "$out" ]; then got=ask; else got=$(jq -r '.hookSpecificOutput.permissionDecision' <<<"$out" 2>/dev/null | tr -d '\r'); fi
  count=$((count + 1))
  if [ "$got" != "$1" ]; then fails=$((fails + 1)); echo "FAIL: $4: expected $1, got ${got:-invalid JSON}"; fi
}
check deny true "$tmp/pipeline" "a pipeline session in the cloud"
check ask "" "$tmp/pipeline" "the pipeline on the laptop"
check ask true "$tmp/other" "a cloud session the human started"
check deny true "$tmp/missing" "a transcript that can't be read"

echo "$((count - fails)) of $count passed"
[ "$fails" -eq 0 ]
