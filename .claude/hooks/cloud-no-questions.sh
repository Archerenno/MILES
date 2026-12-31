#!/usr/bin/env bash
# PreToolUse hook, matched against the AskUserQuestion tool.
# A cloud session started by /autoship-run or /work-backlog has nobody watching it,
# so a question there waits forever. This refuses the question and tells Claude what
# to do instead. Questions on the laptop, and in cloud sessions you started yourself,
# are left alone.
#
# Tests: bash .claude/hooks/test-cloud-no-questions.sh

input=$(cat)
[ "${CLAUDE_CODE_REMOTE:-}" = true ] || exit 0

# The prompt that starts a pipeline session names this file. If the transcript can't
# be read, assume nobody is watching: a refused question costs less than a stuck session.
transcript=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
if [ -r "$transcript" ] && ! grep -q 'skills/autoship-cloud/SKILL\.md' "$transcript"; then exit 0; fi

cat <<'EOF'
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "Nobody is watching this cloud session, so nobody can answer. If there is a safe, reversible choice, make it, record it as an ASSUMED: line and carry on. If only the human can decide, follow 'If only the human can decide' in .claude/skills/autoship-cloud/SKILL.md: put the question in a comment on the issue, set it to status:blocked and stop. Don't ask in your reply instead: nobody reads that either."}}
EOF
