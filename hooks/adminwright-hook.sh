#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 TarikAI
#
# Launcher for adminwright's Claude Code plugin hooks (hooks/hooks.json).
#
# hooks.json sources it into the hook's own shell, so no second shell starts:
#
#   adminwright_root="<plugin root>"; adminwright_event=<event>; . "<plugin root>/hooks/adminwright-hook.sh"
#
# It also runs as a script: sh adminwright-hook.sh <event>. The events are
# pre-tool-use, post-tool-use, subagent-start and subagent-stop.
#
# Claude Code pipes the hook's JSON input to stdin. This runs on every Write, Edit,
# NotebookEdit and Agent call in every session with the plugin enabled, so it
# stays cheap: it starts Python only when the input holds the key "agent_type"
# (or "subagent_type" after an Agent call) and, anywhere after it, the text
# "adminwright:adminwright-. That is true for every adminwright role agent and, rarely,
# for another agent whose written content quotes that text; the Python side then
# decides exactly and allows the call.
#
# It never blocks on its own failure: every path exits 0, and with no usable Python
# it exits 0 and prints nothing. ADMINWRIGHT_HOOKS=off turns it off.
#
# POSIX sh only: Claude Code runs shell-form hooks with sh -c on macOS and Linux
# (dash on Debian and Ubuntu) and with Git Bash on Windows, and macOS bash is 3.2.

case "${ADMINWRIGHT_HOOKS:-}" in
  [Oo][Ff][Ff]) exit 0 ;;
esac

event=${adminwright_event:-${1:-}}
case "$event" in
  pre-tool-use | subagent-start | subagent-stop) field=agent_type ;;
  post-tool-use) field=subagent_type ;;
  *) exit 0 ;;
esac

# `cat`, not `read` (one byte per system call: seconds on a 1 MB Write) or
# `$(</dev/stdin)` (Git Bash cannot open /dev/stdin when the parent is a native
# Windows process, which Claude Code is).
input=$(cat) 2>/dev/null || exit 0

# The fast path. A glob, not a regex: bash's regex costs ~0.5 s on a 1 MB payload.
case "$input" in
  *"\"$field\""*'"adminwright:adminwright-'*) ;;
  *) exit 0 ;;
esac

root=${adminwright_root:-}
if [ -z "$root" ]; then
  case "$0" in
    */*) root=${0%/*}/.. ;;
    *) root=.. ;;
  esac
fi
script="$root/scripts/admin_console_manifest.py"
[ -f "$script" ] || exit 0

# Windows: `python3` is often the Microsoft Store stub, which costs a process start
# and exits 49, so try it last there.
case "${OS:-}" in
  Windows_NT) candidates="python py python3" ;;
  *) candidates="python3 python" ;;
esac

for candidate in $candidates; do
  command -v "$candidate" >/dev/null 2>&1 || continue
  if [ "$candidate" = py ]; then
    output=$(printf '%s\n' "$input" | "$candidate" -3 "$script" hook "$event" 2>/dev/null)
  else
    output=$(printf '%s\n' "$input" | "$candidate" "$script" hook "$event" 2>/dev/null)
  fi
  status=$?
  # `hook` always exits 0, so anything else is an interpreter that cannot run
  # the script (the Store stub, Python 2): try the next one.
  if [ "$status" -eq 0 ]; then
    [ -n "$output" ] && printf '%s\n' "$output"
    exit 0
  fi
done
exit 0
