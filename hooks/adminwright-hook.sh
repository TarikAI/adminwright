#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 TarikAI
#
# Launcher for adminwright's Claude Code plugin hooks (hooks/hooks.json).
#
#   adminwright-hook.sh <pre-tool-use|post-tool-use|subagent-start|subagent-stop>
#
# Claude Code pipes the hook's JSON input to stdin. This script runs on every
# Write, Edit, NotebookEdit and Agent call in every session with the plugin
# enabled, so it stays cheap: unless the input names an adminwright role agent it
# exits before any interpreter starts. Otherwise it hands the input to
# `admin_console_manifest.py hook <event>`, which decides and prints the verdict.
#
# It never blocks on its own failure: every path exits 0, and with no usable
# Python it exits 0 and prints nothing. ADMINWRIGHT_HOOKS=off turns it off.
# Kept to bash 3.2 (macOS) syntax.

case "${ADMINWRIGHT_HOOKS:-}" in
  [Oo][Ff][Ff]) exit 0 ;;
esac

event=${1:-}
case "$event" in
  pre-tool-use | subagent-start | subagent-stop) field=agent_type ;;
  post-tool-use) field=subagent_type ;;
  *) exit 0 ;;
esac

# `cat`, not bash's `read` (one byte per system call: seconds on a 1 MB Write) or
# `$(</dev/stdin)` (Git Bash cannot open /dev/stdin when the parent is a native
# Windows process, which Claude Code is).
input=$(cat) 2>/dev/null || exit 0

# The fast path. A glob, not a regex: bash's regex costs ~0.5 s on a 1 MB payload.
# The JSON escapes quotes inside a written file's content (\"agent_type\"), so the
# key only matches as a real key; the Python side checks the value exactly.
case "$input" in
  *"\"$field\""*'"adminwright:adminwright-'*) ;;
  *) exit 0 ;;
esac

here=${BASH_SOURCE[0]:-$0}
case "$here" in
  */* | *\\*) here=${here%[/\\]*} ;;
  *) here=. ;;
esac
script="$here/../scripts/admin_console_manifest.py"
[ -f "$script" ] || exit 0

# Windows: `python3` is often the Microsoft Store stub, which costs a process start
# and exits 49, so try it last there.
case "${OS:-}" in
  Windows_NT) candidates="python py python3" ;;
  *) candidates="python3 python" ;;
esac

for candidate in $candidates; do
  command -v "$candidate" >/dev/null 2>&1 || continue
  if [ "$candidate" = py ]; then set -- -3; else set --; fi
  output=$("$candidate" "$@" "$script" hook "$event" 2>/dev/null <<<"$input")
  status=$?
  # `hook` always exits 0, so anything else is an interpreter that cannot run
  # the script (the Store stub, Python 2): try the next one.
  if [ "$status" -eq 0 ]; then
    [ -n "$output" ] && printf '%s\n' "$output"
    exit 0
  fi
done
exit 0
