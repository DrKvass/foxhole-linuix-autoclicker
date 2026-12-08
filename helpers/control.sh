#!/usr/bin/env bash
set -euo pipefail
umask 077
helpers=$(dirname -- "$(readlink -f -- "$0")")
exec bash "$helpers/python.sh" "$helpers/commands.py" "$@"
