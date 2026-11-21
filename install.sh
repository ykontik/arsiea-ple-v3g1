#!/bin/bash
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Build step (runs as root, with internet, inside the linux/amd64 builder
# container -- kit/README.md "Build"): installs a pinned exact version of
# the Claude Code CLI from npm, a Python venv for serve.py/task_mcp.py, and
# (draft1 review B1/M7) fails the BUILD, loudly and early, if the pinned CLI
# no longer has a flag this harness relies on -- instead of finding out on
# the first task attempt, which would fail every task the same way.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Claude Code CLI (npm @anthropic-ai/claude-code) -----------------------
#
# Pinned to the version this entry's companion harness-design doc
# (from-imac/HARNESS_CC_DESIGN.md) says the iMac physical stand already runs
# (2.1.323), not the slightly newer 2.1.325 this repository's own dev
# sandbox happened to have installed locally when flags below were checked
# against `claude --help` -- see README.md's "Flags and environment
# variables" for exactly what was checked against which version, and the
# flag-presence check a few lines down for what re-verifies it on THIS
# pinned version, at build time, before any task ever runs.
CLAUDE_CODE_VERSION="2.1.323"

# npm installs @anthropic-ai/claude-code's `claude` binary as a single
# self-contained, platform-specific compiled executable (confirmed locally:
# it runs with no Node on PATH at all). npm's own install mechanism picks
# the linux-x64 build automatically because this script itself runs inside
# the linux/amd64 builder container (kit/README.md "What runs where"); Node
# 22 is needed only right here, for `npm install` itself.
export PATH="/opt/harness/node/bin:$PATH"

# draft1 review m9: a bare `npm install` with no lockfile lets npm resolve
# @anthropic-ai/claude-code's own dependency tree freshly every build, which
# is not what "pinned" should mean for a dev-vs-Stage-2 reproducibility
# story. If this directory ships its own package.json + package-lock.json
# (generate one ON THE STAND, once, with network access, and commit it:
# `npm init -y && npm install --package-lock-only
# @anthropic-ai/claude-code@2.1.323` from an empty scratch dir, then copy
# both files next to this script), `npm ci` is used instead, which refuses
# to proceed if the lockfile and package.json disagree. THIS ENTRY DOES NOT
# SHIP SUCH A LOCKFILE YET (no network access when this was written) --
# until one is added, the fallback below still pins the exact version via
# the registry's own metadata (and the version check right after it fails
# loudly if that pin was not honored), but does not pin the full transitive
# dependency tree the way a lockfile would.
# Always lands at this same path either way, so serve.py's own CLAUDE_BIN
# default (/opt/harness/claude-code/bin/claude) never has to know which
# branch below ran.
CLAUDE_BIN=/opt/harness/claude-code/bin/claude
mkdir -p /opt/harness/claude-code
if [[ -f "$HERE/package.json" && -f "$HERE/package-lock.json" ]]; then
  echo "install.sh: package-lock.json found; installing with npm ci" >&2
  cp "$HERE/package.json" "$HERE/package-lock.json" /opt/harness/claude-code/
  npm ci --prefix /opt/harness/claude-code --no-fund --no-audit --loglevel=error
  # npm ci's own bin lands at node_modules/.bin/claude, not bin/claude (that
  # layout is npm's `--global` convention, used in the else branch below);
  # normalize to the one path serve.py's CLAUDE_BIN default looks for. NOT
  # verified end-to-end (no lockfile ships with this entry yet -- see the
  # comment above this if/else) -- check this symlink actually resolves
  # once a real lockfile is added, before relying on it.
  mkdir -p /opt/harness/claude-code/bin
  ln -sf ../node_modules/.bin/claude "$CLAUDE_BIN"
else
  echo "install.sh: WARNING: no package-lock.json next to this script;" \
       "installing @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} without" \
       "one (see the comment above this line in install.sh for how to add" \
       "it on the stand)." >&2
  npm install --global --no-fund --no-audit --loglevel=error \
      --prefix /opt/harness/claude-code \
      "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"
fi

test -x "$CLAUDE_BIN" || { echo "install.sh: $CLAUDE_BIN was not installed" >&2; exit 1; }

# Fails loudly if npm resolved a different version than the one pinned above.
installed_version=$("$CLAUDE_BIN" --version 2>&1 || true)
case "$installed_version" in
  "${CLAUDE_CODE_VERSION} "*) ;;
  *)
    echo "install.sh: expected claude --version to start with" \
         "'${CLAUDE_CODE_VERSION} ', got '${installed_version}'" >&2
    exit 1
    ;;
esac

# draft1 review B1/M7: serve.py's run_argv passes --system-prompt-snapshot
# off and --append-system-prompt (inline, not
# -file -- see README.md for why), none of which this sandbox could run
# `claude` against the real gateway to confirm end-to-end. What IS checked,
# right here, every build, against the actual pinned binary: that `claude
# --help` still lists every flag name serve.py's run_argv/claude_env relies
# on. An unrecognized flag aborts `claude` before its first turn on EVERY
# task (docs/rules.md's "not started" -> 3 retries -> 0), so this is the one
# guard that turns that into a loud build failure instead.
help_text=$("$CLAUDE_BIN" --help 2>&1)
required_flags=(
  "-p, --print"
  "--output-format <format>"
  "--verbose"
  "--model <model>"
  "--mcp-config <configs"
  "--strict-mcp-config"
  "--setting-sources <sources>"
  "--disable-slash-commands"
  "--tools <tools"
  "--allowedTools"
  "--disallowedTools"
  "--system-prompt-snapshot <on|off>"
  "--append-system-prompt <prompt>"
  "--session-id <uuid>"
  "-r, --resume"
)
missing=()
for flag in "${required_flags[@]}"; do
  if ! grep -qF -- "$flag" <<<"$help_text"; then
    missing+=("$flag")
  fi
done
if (( ${#missing[@]} > 0 )); then
  echo "install.sh: claude ${installed_version% *} no longer shows the" \
       "flag(s) this harness relies on; update serve.py's run_argv/README.md" \
       "before shipping. Missing:" >&2
  printf '  %s\n' "${missing[@]}" >&2
  exit 1
fi
echo "install.sh: confirmed claude ${installed_version% *} --help shows every flag serve.py uses"

# --- Python venv for serve.py / task_mcp.py / pfu.py ------------------------
# uv venv (not python3 -m venv, which would symlink outside /opt/harness --
# kit/README.md "Build"). pfu.py and the stage schemas use only the standard
# library; the one third-party dependency (websockets, for taskbridge.py) is
# requirements.txt's own single pinned line.
uv venv --python 3.12 /opt/harness/venv
uv pip install --python /opt/harness/venv/bin/python -r "$HERE/requirements.txt"

echo "install.sh: claude ${installed_version% *} ready at $CLAUDE_BIN"
