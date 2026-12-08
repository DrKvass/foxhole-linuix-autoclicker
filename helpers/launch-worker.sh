#!/usr/bin/env bash
set -euo pipefail
umask 077
package=$(dirname -- "$(dirname -- "$(readlink -f -- "$0")")")
if [[ $# != 3 ]]; then
    echo 'Usage: launch-worker.sh GAME_PID START_TIME STATE_DIRECTORY' >&2
    exit 2
fi
state_dir=$3
mkdir -p -- "$state_dir"
command -v protontricks-launch >/dev/null || { echo 'Install protontricks first.' >&2; exit 1; }
[[ -f "$package/AutoHotkey.exe" ]] || { echo 'AutoHotkey.exe v1 is required beside FoxholeClicker.ahk.' >&2; exit 1; }
win_state="Z:${state_dir//\//\\}"
win_script="Z:${package//\//\\}\\FoxholeClicker.ahk"
exec bash "$package/helpers/python.sh" "$package/helpers/game-display.py" "$1" "$2" protontricks-launch --no-bwrap --appid 505460 "$package/AutoHotkey.exe" /ErrorStdOut "$win_script" "$win_state" native
