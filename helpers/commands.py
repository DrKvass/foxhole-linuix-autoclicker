"""Atomic, independent command mailboxes for each Proton session."""
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid

ROOT = Path.home() / '.local/share/foxhole-clicker'


def write_command(state, verb, preferences=None):
    state.mkdir(parents=True, exist_ok=True)
    lines = [verb, str(uuid.uuid4())]
    if preferences is not None:
        lines.extend(str(int(value)) for value in preferences)
    fd, name = tempfile.mkstemp(prefix='.command.', dir=state)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write('\n'.join(lines) + '\n')
        os.replace(name, state / 'state')
    finally:
        if os.path.exists(name):
            os.unlink(name)


def selected_state(root=ROOT):
    try:
        key = (root / 'active-session').read_text().strip()
        if re.fullmatch('[0-9a-f]{20}', key):
            return root / 'sessions' / key
    except OSError:
        pass
    return root  # Also lets exit.sh shut down a pre-upgrade worker.


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('RUN', 'STOP', 'PAUSE', 'EXIT', 'TOGGLE') or sys.argv[2:] not in ([], ['--all']):
        sys.exit('Usage: control.sh RUN|STOP|PAUSE|EXIT|TOGGLE [--all]')
    verb = sys.argv[1]
    if verb == 'EXIT' or sys.argv[2:] == ['--all']:
        states = [ROOT] + list((ROOT / 'sessions').glob('*'))
    else:
        states = [selected_state()]
    for state in states:
        if state == ROOT or (state.is_dir() and re.fullmatch('[0-9a-f]{20}', state.name)):
            write_command(state, verb)


if __name__ == '__main__':
    main()
