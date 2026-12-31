"""Run worker message tests in live prefixes, using only a synthetic test window.

Usage: python3 tests/run_worker_smoke.py /path/to/AutoHotkey.exe
No clicks or keys are sent to Foxhole. Real gameplay behavior is not tested.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / 'helpers'))
from game_process import find_games
from commands import write_command


def main():
    runtime = Path(sys.argv[1]).resolve()
    games = find_games()
    if not games:
        sys.exit('Start Foxhole first.')
    with tempfile.TemporaryDirectory(prefix='clicker-worker-smoke-') as name:
        package = Path(name) / 'package'
        shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns('.git', '.venv', '__pycache__', 'AutoHotkey.exe'))
        (package / 'AutoHotkey.exe').symlink_to(runtime)
        worker = package / 'FoxholeClicker.ahk'
        source = worker.read_text()
        focus = source.split('ToggleFocused() {', 1)[1].split('\nBeginSelection()', 1)[0]
        for original in ('GameAlive', 'TargetValid', 'WinActive', 'StartClicking', 'PauseClicking'):
            focus = focus.replace(original + '(', 'Probe' + original + '(')
        source = source.replace('SetTimer, Heartbeat, 500', 'SetTimer, Heartbeat, 500\nGosub, WorkerSelfTest')
        worker.write_text(source + '\n' + (PACKAGE / 'tests/worker_selftest.ahk').read_text() + '\nProbeToggleFocused() {' + focus)
        for game in games:
            state = Path(name) / game['id']
            write_command(state, 'STOP')
            result = subprocess.run(['bash', str(package / 'helpers/launch-worker.sh'),
                                     str(game['pid']), game['start'], str(state)],
                                    capture_output=True, text=True, timeout=25)
            report = state / 'selftest-report'
            text = report.read_text() if report.exists() else 'No self-test report'
            print(game['label'] + ': ' + text.strip(), flush=True)
            if not text.startswith('PASS:'):
                print(result.stdout + result.stderr)
                sys.exit(1)


if __name__ == '__main__':
    main()
