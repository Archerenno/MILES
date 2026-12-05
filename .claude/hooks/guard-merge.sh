#!/usr/bin/env bash
# PreToolUse hook, matched against the Bash tool.
# Blocks merge and working-file-deletion commands unless the current stage
# (written by each skill's Step 0 into .claude/state/current-stage) is
# finish-cleanup. This is a convention enforced by the hook, not something
# Claude Code tracks natively, so it only holds if every skill's Step 0 runs.

input=$(cat)
cmd=$(echo "$input" | jq -r '.tool_input.command // empty')

stage_file="${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage"
stage=$(cat "$stage_file" 2>/dev/null || echo "unknown")

is_guarded=false
case "$cmd" in
  *"git merge"*|*"gh pr merge"*|*"rm "*"plan/"*|*"rm "*"docs/summaries/"*)
    is_guarded=true
    ;;
esac

if [ "$is_guarded" = true ] && [ "$stage" != "finish-cleanup" ]; then
  echo "Blocked: '$cmd' is only allowed during the finish-cleanup stage (current stage: $stage)." >&2
  exit 2
fi

exit 0