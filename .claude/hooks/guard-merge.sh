#!/usr/bin/env bash
# PreToolUse hook, matched against the Bash tool.
# Blocks merge and working-file-deletion commands unless the current stage
# (written by each skill's Step 0 into the session's stage marker) is
# finish-cleanup. This is a convention enforced by the hook, not something
# Claude Code tracks natively, so it only holds if every skill's Step 0 runs.
#
# Blocked outside finish-cleanup:
#   - gh pr merge, and the gh api routes that merge or turn on auto-merge
#   - git merge, except the cases below
#   - rm / git rm on anything under plan/ or docs/summaries/
# Always allowed:
#   - bringing main or master into a working branch: git merge [origin/]main
#   - bringing dev into a working branch: git merge [origin/]dev, but never into
#     main or master, because that would be a release
#   - finishing or undoing a merge already under way: --continue, --abort, --quit
#   - the same words as plain text: search patterns, commit messages, heredocs
#
# Tests: bash .claude/hooks/test-guard-merge.sh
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

# Pause switch: while this file exists nothing merges, whatever the stage.
# Delete the file to lift it. Bringing main into a working branch still works.
if [ -f "${CLAUDE_PROJECT_DIR:-.}/.claude/state/hold-merges" ] &&
  printf '%s' "$cmd" | tr '\n' ' ' | grep -qE 'gh(\.exe)? .*pr +merge|finish\.sh"? +prepare|pulls/[^ ]*/(merge|ccr/auto_merge)|/merges|mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch'; then
  echo "Blocked: the owner has put all merges on hold until CI on main is fixed. Don't merge another way or remove the hold. Leave the PR open, set its issue back to status:built (not blocked), and report that it is waiting for the hold to be lifted." >&2
  exit 2
fi

[ "$stage" = "finish-cleanup" ] && exit 0

# Splits the command the way a shell would (quotes, heredocs, separators) and
# checks each simple command. Prints "allow", or the reason for blocking.
read -r -d '' parser <<'AWK'
function base(w) { gsub(/\\/, "/", w); sub(/.*\//, "", w); sub(/\.exe$/, "", w); return w }
function block(why) { if (reason == "") reason = why }
function guarded_path(w) { gsub(/\\/, "/", w); return w ~ /(^|[^A-Za-z0-9_.-])(plan|docs\/summaries)(\/|$)/ }

function check_rm(w, from, n,   i) {
  for (i = from; i <= n; i++) if (guarded_path(w[i])) block("deleting " w[i])
}

# Where a path leads from dir, following an earlier cd or git -C.
function resolve(dir, p) { return (p ~ /^(\/|~|[A-Za-z]:)/) ? p : dir "/" p }

function check_merge(w, from, n, dir,   i, refs, ref, resume) {
  for (i = from; i <= n; i++) {
    if (w[i] ~ /^--(continue|abort|quit)$/) resume = 1
    else if (w[i] ~ /^(-m|-F|-s|-X|--file|--strategy|--strategy-option|--into-name)$/) i++
    else if (w[i] ~ /^[0-9]*[<>]/) { if (w[i] ~ /[<>]$/) i++ }
    else if (w[i] !~ /^-/) { refs++; ref = w[i] }
  }
  if (resume && !refs) return
  if (refs == 1 && ref ~ /^(origin\/)?(main|master)$/) return
  if (refs == 1 && ref ~ /^(origin\/)?dev$/) {
    # Which branch it lands on matters, so the shell looks that up afterwards.
    if (dir == "" || switched) block("can't tell which branch dev would be merged into")
    else devdirs = devdirs "\n" dir
    return
  }
  block("git merge of anything other than main, master or dev")
}

# gh api can merge without "gh pr merge". Cloud sessions use it for everything.
function check_api(w, from, n,   i) {
  for (i = from; i <= n; i++) {
    if (w[i] ~ /(^|\/)pulls\/[^\/]+\/(merge|ccr\/auto_merge)([\/?]|$)/ || w[i] ~ /(^|\/)repos\/[^\/]+\/[^\/]+\/merges([\/?]|$)/) block("merging through gh api")
    else if (w[i] ~ /mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch/) block("merging through gh api")
  }
}

# One simple command: w[1..n].
function simple(w, n,   i, j, c, dir) {
  i = 1
  while (i <= n && (w[i] ~ /^[A-Za-z_][A-Za-z0-9_]*=/ || w[i] ~ /^(if|then|elif|else|while|until|do|!|{|sudo|command|builtin|exec|time|nohup|env)$/)) i++
  if (i > n) return
  c = base(w[i])
  if (c == "rm") check_rm(w, i + 1, n)
  else if (c ~ /^(cd|pushd|popd)$/) cwd = (i < n) ? resolve(cwd, w[n]) : "~"
  else if (c == "git") {
    dir = cwd
    for (i++; i <= n && w[i] ~ /^-/; i++) {
      if (w[i] ~ /^--(git-dir|work-tree)/) dir = ""
      if (w[i] == "-C" && dir != "") dir = resolve(dir, w[i + 1])
      if (w[i] ~ /^(-C|-c|--git-dir|--work-tree|--namespace)$/) i++
    }
    if (w[i] ~ /^(checkout|switch|symbolic-ref)$/) switched = 1
    if (w[i] == "merge") check_merge(w, i + 1, n, dir)
    else if (w[i] == "rm") check_rm(w, i + 1, n)
  } else if (c == "gh") {
    j = 0
    for (i++; i <= n; i++) {
      if (w[i] ~ /^(-R|--repo)$/) i++
      else if (w[i] !~ /^-/) { j++; if (j == 1 && w[i] == "api") { check_api(w, i + 1, n); return }; if (j == 1 && w[i] != "pr") return; if (j == 2) { if (w[i] == "merge") block("gh pr merge"); return } }
    }
  } else if (c ~ /^(bash|sh|zsh|dash)$/) {
    for (i++; i <= n; i++) if (w[i] ~ /^-[a-z]*c$/) { scan(w[i + 1]); return }
  } else if (c == "eval") {
    j = ""
    for (i++; i <= n; i++) j = j " " w[i]
    scan(j)
  } else if (c == "xargs" || c == "find") {
    for (j = i + 1; j <= n; j++) {
      if (base(w[j]) == "rm") check_rm(w, i + 1, n)
      else if (w[j] ~ /^(git|gh)$/) { scan(join(w, j, n)); return }
    }
  }
}

function join(w, from, n,   i, s) { for (i = from; i <= n; i++) s = s " " w[i]; return s }

# Commands substituted inside double quotes or an unquoted heredoc still run.
function substitutions(s,   p) {
  while ((p = match(s, /\$\(|`/)) > 0) { s = substr(s, p + RLENGTH); scan(s) }
}

function scan(s,   len, i, ch, two, w, n, word, has, q, piece, hd, tag, quoted, strip, body, line, rest, e, found, shell) {
  if (++depth > 12) { block("command nested too deeply to check"); depth--; return }
  len = length(s); n = 0; word = ""; has = 0; hd = 0
  for (i = 1; i <= len + 1; i++) {
    ch = (i > len) ? "\n" : substr(s, i, 1)
    two = substr(s, i, 2)
    if (ch == "\\") {
      if (substr(s, i + 1, 1) != "\n") { word = word substr(s, i + 1, 1); has = 1 }
      i++
    } else if (ch == "\047") {
      piece = substr(s, i + 1); e = index(piece, "\047"); if (!e) e = length(piece) + 1
      word = word substr(piece, 1, e - 1); has = 1; i += e
    } else if (ch == "\"") {
      piece = ""
      for (i++; i <= len && (q = substr(s, i, 1)) != "\""; i++) {
        if (q == "\\") { i++; q = substr(s, i, 1) }
        piece = piece q
      }
      substitutions(piece); word = word piece; has = 1
    } else if (ch == "#" && !has) {
      while (i < len && substr(s, i + 1, 1) != "\n") i++
    } else if (two == "<<" && substr(s, i, 3) != "<<<") {
      i += 2; strip = 0; quoted = 0; tag = ""
      if (substr(s, i, 1) == "-") { strip = 1; i++ }
      while (substr(s, i, 1) ~ /[ \t]/) i++
      while (i <= len && (q = substr(s, i, 1)) !~ /[ \t\n;&|()<>]/) {
        if (q ~ /["\047\\]/) quoted = 1; else tag = tag q
        i++
      }
      i--; hd++; tags[depth, hd] = tag; quotes[depth, hd] = quoted; strips[depth, hd] = strip
    } else if (substr(s, i, 3) == "<<<") {
      if (has) { w[++n] = word; word = ""; has = 0 }
      i += 2
    } else if (ch ~ /[ \t]/) {
      if (has) { w[++n] = word; word = ""; has = 0 }
    } else if (ch ~ /[\n;&|()`]/) {
      if (has) { w[++n] = word; word = ""; has = 0 }
      if (n) simple(w, n)
      shell = (n && base(w[1]) ~ /^(bash|sh|zsh|dash)$/) || (shell && ch != "\n") || (ch == "\n" && shell)
      if (ch == "\n") {
        for (e = 1; e <= hd; e++) {
          body = ""; found = 0; rest = i + 1
          while (rest <= len) {
            piece = substr(s, rest); q = index(piece, "\n"); if (!q) q = length(piece) + 1
            line = substr(piece, 1, q - 1); rest += q
            if (strips[depth, e]) sub(/^\t+/, "", line)
            if (line == tags[depth, e]) { found = 1; break }
            body = body line "\n"
          }
          # An unclosed heredoc may be a misread, so check it as code.
          if (!found || shell) scan(body)
          else if (!quotes[depth, e]) substitutions(body)
          i = rest - 1
        }
        hd = 0; shell = 0
      }
      n = 0
    } else { word = word ch; has = 1 }
  }
  depth--
}

BEGIN { cwd = "." }
{ text = text $0 "\n" }
END { gsub(/\r/, "", text); scan(text); print (reason != "") ? reason : (devdirs != "") ? "dev" devdirs : "allow" }
AWK

# Fail closed: anything other than a clear "allow" is blocked.
verdict=$(printf '%s\n' "$cmd" | LC_ALL=C awk "$parser" 2>&1)
[ "$verdict" = "allow" ] && exit 0

# "dev" plus a list of folders: allowed if none of them is on main or master.
case "$verdict" in
  dev$'\n'*)
    start=$(echo "$input" | jq -r '.cwd // empty' | tr -d '\r')
    target_ok() {
      local branch
      branch=$(cd "${start:-.}" 2>/dev/null && cd -- "$1" 2>/dev/null && git symbolic-ref --quiet --short HEAD 2>/dev/null) || return 1
      [ -n "$branch" ] && [ "$branch" != main ] && [ "$branch" != master ]
    }
    ok=yes
    while IFS= read -r dir; do target_ok "$dir" || ok=no; done <<<"${verdict#dev$'\n'}"
    [ "$ok" = yes ] && exit 0
    verdict="git merge of dev into main, master or an unknown branch"
    ;;
esac

echo "Blocked (${verdict:-could not check the command}): only allowed during the finish-cleanup stage (current stage for this session: $stage). Merging the base (main, master or dev) into a working branch is allowed, e.g. git merge origin/main." >&2
exit 2
