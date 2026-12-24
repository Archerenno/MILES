#!/usr/bin/env bash
# Gets a Claude Code cloud session ready to build MILES. Runs when a session starts
# (see settings.json) and does nothing on your own computer.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0

# The tests of local time expect New Zealand time, as in CI. The machine is on UTC.
echo 'export TZ=Pacific/Auckland' >> "$CLAUDE_ENV_FILE"

# The preinstalled uv only knows a beta of Python 3.15, which can't load every
# locked package. astral.sh is blocked there, so the newer uv comes from PyPI.
if ! uv python find 3.15.1 >/dev/null 2>&1; then
  {
    python3 -m venv "$HOME/.uv-new" &&
      "$HOME/.uv-new/bin/pip" install -q 'uv==0.13.5' &&
      mkdir -p "$HOME/.local/bin" &&
      ln -sf "$HOME/.uv-new/bin/uv" "$HOME/.uv-new/bin/uvx" "$HOME/.local/bin/" &&
      "$HOME/.uv-new/bin/uv" python install 3.15.1
  } >&2 || echo "cloud-setup.sh could not install Python 3.15.1, so this session may have a beta of 3.15."
fi
exit 0
