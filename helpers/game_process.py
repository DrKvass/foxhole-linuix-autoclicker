#!/usr/bin/env python3
"""Discover one Foxhole session per Proton prefix owned by the current user."""
import configparser
import hashlib
import os
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parent.parent


def configured_name():
    cfg = configparser.ConfigParser()
    cfg.read(PACKAGE / 'config.ini')
    return cfg.get('Target', 'ProcessName', fallback='War-Win64-Shipping.exe')


def process_environment(proc):
    return dict(os.fsdecode(s).split('=', 1) for s in (proc / 'environ').read_bytes().split(b'\0') if b'=' in s)


def find_games(name=None, proc_root=Path('/proc')):
    name = (name or configured_name()).casefold()
    sessions = {}
    for proc in sorted(proc_root.iterdir(), key=lambda p: int(p.name) if p.name.isdigit() else -1):
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            argv = (proc / 'cmdline').read_bytes().split(b'\0')
            actual = os.fsdecode(argv[0]).replace('\\', '/').rsplit('/', 1)[-1].casefold()
            if actual != name:
                continue
            env = process_environment(proc)
            prefix = env.get('WINEPREFIX', '').rstrip('/')
            if not prefix.startswith('/') or not (prefix.endswith('/steamapps/compatdata/505460/pfx') or env.get('SteamAppId') == '505460'):
                continue
            prefix = os.path.realpath(prefix)
            # The Windows process ID differs from the Linux PID. Keep the latter
            # solely for selecting and validating the launch environment.
            start = (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]
            home = Path(env.get('HOME', str(Path.home())))
            label = 'Steam' if home == Path.home() else home.name
            session_id = hashlib.sha256(os.fsencode(prefix)).hexdigest()[:20]
            sessions.setdefault(prefix, dict(id=session_id, pid=int(proc.name), start=start,
                prefix=prefix, label=f'{label} · display {env.get("DISPLAY", "?")}', env=env))
        except (OSError, ValueError, IndexError):
            continue
    return list(sessions.values())


def find_game(name=None, proc_root=Path('/proc')):
    games = find_games(name, proc_root)
    return games[0]['pid'] if games else None


if __name__ == '__main__':
    if find_game() is None:
        sys.exit('Foxhole is not running. Start the game through Steam first.')
