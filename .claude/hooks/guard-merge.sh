#!/usr/bin/env bash
# PreToolUse hook, matched against the Bash tool.
# Blocks merge and working-file-deletion commands unless the current stage
# (written by each skill's Step 0 into the session's stage marker) is
# finish-cleanup. This is a convention enforced by the hook, not something
# Claude Code tracks natively, so it only holds if every skill's Step 0 runs.
#
# The marker is per session: .claude/state/current-stage-<session id>.
# Skills write it using $CLAUDE_CODE_SESSION_ID (shared by a session and its
# subagents), and this hook reads the session_id from its input, so several
# /autoship sessions can run at once in the same checkout without
# overwriting each other's stage.

input=$(cat)

if ! command -v jq >/dev/null 2>&1; then
  # Fail closed: without jq we can't parse the command, so block anything
  # that looks guarded instead of silently letting it through.
  case "$input" in
    *"git merge"*|*"gh pr merge"*|*"rm "*"plan/"*|*"rm "*"docs/summaries/"*)
      echo "Blocked: guard-merge needs jq to verify this command (winget install jqlang.jq)." >&2
      exit 2
      ;;
  esac
  exit 0
fi

cmd=$(echo "$input" | jq -r '.tool_input.command // empty')
session_id=$(echo "$input" | jq -r '.session_id // empty')

stage_file="${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage-${session_id:-shared}"
stage=$(cat "$stage_file" 2>/dev/null || echo "unknown")

is_guarded=false
case "$cmd" in
  *"git merge"*|*"gh pr merge"*|*"rm "*"plan/"*|*"rm "*"docs/summaries/"*)
    is_guarded=true
    ;;
esac

if [ "$is_guarded" = true ] && [ "$stage" != "finish-cleanup" ]; then
  echo "Blocked: '$cmd' is only allowed during the finish-cleanup stage (current stage for this session: $stage)." >&2
  exit 2
fi

exit 0
