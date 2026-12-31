#!/usr/bin/env python3
"""Launch against an explicitly selected live game's Steam and X11 session."""
import os
from pathlib import Path
import sys
import subprocess
from display_bridge import DisplayBridge
from game_process import find_games, process_environment


def game_environment(game, proc_root=Path('/proc')):
    source = game['env']
    result = {}
    for key in ('HOME', 'DISPLAY', 'STEAM_COMPAT_CLIENT_INSTALL_PATH'):
        if source.get(key):
            result[key] = source[key]
    steam = source.get('STEAM_COMPAT_CLIENT_INSTALL_PATH')
    if not steam or not Path(steam).is_dir():
        raise RuntimeError('Cannot locate the selected game’s Steam installation.')
    result['STEAM_DIR'] = steam
    result['STEAM_COMPAT_DATA_PATH'] = str(Path(game['prefix']).parent)
    result['WINEPREFIX'] = game['prefix']
    # Authentication must come from the server for this exact prefix. An
    # unrelated Gamescope server may use the same container-side filename.
    for proc in proc_root.iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid() or (proc / 'comm').read_text().strip() not in ('wineserver', 'wineserver64'):
                continue
            env = process_environment(proc)
            if os.path.realpath(env.get('WINEPREFIX', '')) != game['prefix']:
                continue
            if not env.get('DISPLAY'):
                raise RuntimeError('The selected game has no X11 display.')
            result['DISPLAY'] = env['DISPLAY']
            for key in ('WINEESYNC', 'WINEFSYNC'):
                if key in env:
                    result[key] = env[key]
            auth = env.get('XAUTHORITY')
            if auth:
                for candidate in (proc / 'root' / auth.lstrip('/'), Path(auth)):
                    if candidate.is_file() and os.access(candidate, os.R_OK):
                        result['XAUTHORITY'] = str(candidate)
                        break
                else:
                    raise RuntimeError('Cannot read the selected game’s display authentication. Restart it and retry.')
            return result
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    raise RuntimeError('The selected game’s Wine server has closed. Refresh the instance list.')


def main():
    if len(sys.argv) < 5:
        sys.exit('Usage: game-display.py GAME_PID START_TIME COMMAND [ARG ...]')
    game = next((g for g in find_games() if str(g['pid']) == sys.argv[1] and g['start'] == sys.argv[2]), None)
    if game is None:
        sys.exit('The selected Foxhole instance has closed. Refresh the instance list.')
    env = os.environ.copy()
    # Do not inherit overrides belonging to some other Steam session.
    for key in ('PROTON_VERSION', 'WINEPREFIX', 'XAUTHORITY', 'STEAM_DIR', 'STEAM_COMPAT_DATA_PATH', 'WINEESYNC', 'WINEFSYNC'):
        env.pop(key, None)
    try:
        env.update(game_environment(game))
    except RuntimeError as exc:
        sys.exit(str(exc))
    try:
        with DisplayBridge(env['DISPLAY'], Path('/proc') / str(game['pid']) / 'root') as bridge:
            env['DISPLAY'] = bridge.display
            print(f'Using {game["label"]}; worker display {bridge.display}; prefix {game["prefix"]}', flush=True)
            # Keep the socket alias alive until Protontricks and its worker exit.
            return subprocess.call(sys.argv[3:], env=env)
    except (OSError, RuntimeError) as exc:
        sys.exit(f'Cannot connect the clicker: {exc}')


if __name__ == '__main__':
    sys.exit(main())
