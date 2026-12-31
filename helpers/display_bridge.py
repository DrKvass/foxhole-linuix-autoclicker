"""Expose a container's X11 socket to a worker on the host desktop."""
from pathlib import Path
import re


class DisplayBridge:
    def __init__(self, display, game_root, socket_dir=Path('/tmp/.X11-unix')):
        self.display = display
        self.path = None
        match = re.fullmatch(r'(?:unix/)?:(\d+)(\.\d+)?', display)
        if not match:
            return  # Remote displays already carry their own transport address.
        target = game_root / 'tmp/.X11-unix' / ('X' + match[1])
        host = socket_dir / ('X' + match[1])
        try:
            if target.samefile(host):
                return
        except FileNotFoundError:
            pass
        if not target.is_socket():
            raise RuntimeError('The selected game’s X11 socket is unavailable. Restart the game and retry.')
        # A symlink preserves direct Unix transport, including X11 descriptor
        # passing. The /proc/<pid>/root path retains the game's access checks.
        # Never replace an existing display, socket, or stale symlink.
        for number in range(1000, 2000):
            path = socket_dir / f'X{number}'
            try:
                path.symlink_to(target)
            except FileExistsError:
                continue
            self.path = path
            self.identity = path.lstat()
            self.display = f':{number}' + (match[2] or '')
            break
        else:
            raise RuntimeError('No free local X11 display for the clicker socket alias.')

    def close(self):
        if self.path is not None:
            try:
                stamp = self.path.lstat()
                if (stamp.st_dev, stamp.st_ino) == (self.identity.st_dev, self.identity.st_ino):
                    self.path.unlink()
            except FileNotFoundError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
