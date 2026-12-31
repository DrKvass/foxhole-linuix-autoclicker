#!/usr/bin/env python3
"""Native desktop controls; the windowless AHK worker stays in Foxhole's prefix."""
import configparser
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time
from PySide6.QtCore import QTimer, Qt, QPoint, QSignalBlocker
from PySide6.QtGui import QCursor, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                              QLabel, QDoubleSpinBox, QCheckBox, QPushButton, QComboBox, QMessageBox,
                              QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)

from game_process import find_games
from commands import write_command

PACKAGE = Path(__file__).resolve().parent.parent
STATE = Path.home() / '.local/share/foxhole-clicker'
INPUT_MODES = ['Left click', 'Shift + left click', 'Alt + left click']


def read_preferences(state):
    try:
        data = (state / 'settings.ini').read_bytes()
        text = data.decode('utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
        cfg = configparser.ConfigParser(); cfg.read_string(text)
        return (max(1, min(60000, cfg.getint('Settings', 'Interval', fallback=500))),
                cfg.getboolean('Settings', 'Remember', fallback=False),
                cfg.getboolean('Settings', 'ShiftClick', fallback=False),
                cfg.getboolean('Settings', 'DisplayCPS', fallback=False),
                cfg.getboolean('Settings', 'AltClick', fallback=False))
    except (OSError, UnicodeError, ValueError, configparser.Error):
        return 500, False, False, False, False


class Controller(QWidget):
    def __init__(self, games):
        super().__init__()
        self.setWindowTitle('Foxhole Clicker')
        self.resize(650, 540)
        self.running = False
        self.sessions = {}
        self.session = None
        self.last_game_check = time.monotonic()
        self.connected = False
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Foxhole background clicker'))
        row = QHBoxLayout(); row.addWidget(QLabel('Account:'))
        self.instances = QComboBox(); row.addWidget(self.instances, 1)
        refresh = QPushButton('Refresh'); refresh.clicked.connect(self.refresh_instances)
        row.addWidget(refresh); layout.addLayout(row)
        self.accounts = QTableWidget(0, 5)
        self.accounts.setHorizontalHeaderLabels(['Account', 'Status', 'Target', 'Rate', 'Input'])
        self.accounts.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.accounts.setSelectionMode(QAbstractItemView.SingleSelection)
        self.accounts.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.accounts.verticalHeader().hide()
        self.accounts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.accounts.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.accounts.setMinimumHeight(130)
        layout.addWidget(self.accounts)
        self.overview = QLabel(); self.overview.setWordWrap(True); layout.addWidget(self.overview)
        note = QLabel('Select an account to set its target, rate and input. Start All runs configured accounts together.')
        note.setWordWrap(True); layout.addWidget(note)
        row = QHBoxLayout(); row.addWidget(QLabel('Click rate:'))
        self.interval = QDoubleSpinBox(); self.interval.setKeyboardTracking(False)
        interval, remember, shift, cps, alt = read_preferences(STATE)
        self.interval_ms = interval
        self.cps_mode = QCheckBox('Clicks per second'); self.cps_mode.setChecked(cps)
        self.render_rate()
        row.addWidget(self.interval); row.addWidget(self.cps_mode); layout.addLayout(row)
        rate_note = QLabel('Requested rate; actual speed depends on Proton and the game.')
        rate_note.setWordWrap(True); layout.addWidget(rate_note)
        row = QHBoxLayout(); row.addWidget(QLabel('Input:'))
        self.input_mode = QComboBox(); self.input_mode.addItems(INPUT_MODES)
        self.input_mode.setCurrentIndex(2 if alt else int(shift)); row.addWidget(self.input_mode); layout.addLayout(row)
        self.remember = QCheckBox('Remember last point'); self.remember.setChecked(remember)
        self.reuse = QCheckBox('Use saved coordinates on next target selection')
        self.remember.setToolTip('Save the selected coordinates between launches. Turning this off deletes the saved point.')
        self.reuse.setToolTip('During Set Target, click Foxhole to identify its window, but reuse the saved coordinates instead of the new click position.')
        layout.addWidget(self.remember); layout.addWidget(self.reuse)
        row = QHBoxLayout()
        self.select = QPushButton('Set Target'); self.select.clicked.connect(lambda: self.command('SELECT'))
        self.toggle = QPushButton('Start / Pause'); self.toggle.clicked.connect(lambda: self.command('PAUSE' if self.running else 'RUN'))
        self.stop = QPushButton('Stop'); self.stop.clicked.connect(lambda: self.command('STOP'))
        leave = QPushButton('Exit'); leave.clicked.connect(self.close)
        for button in (self.select, self.toggle, self.stop, leave): row.addWidget(button)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.start_all = QPushButton('Start All'); self.start_all.clicked.connect(self.start_all_accounts)
        self.start_all.setToolTip('Start every connected account with a selected target, using its own rate and input.')
        self.stop_all = QPushButton('Pause All'); self.stop_all.clicked.connect(lambda: self.command_all('STOP'))
        row.addWidget(self.start_all); row.addWidget(self.stop_all); layout.addLayout(row)
        self.batch_status = QLabel(); self.batch_status.setWordWrap(True); layout.addWidget(self.batch_status)
        self.status = QLabel('Starting the invisible Proton worker…'); self.status.setWordWrap(True)
        layout.addWidget(self.status)
        hint = QLabel('Shift+Backspace starts / pauses only the focused Foxhole account.\nAlt+Backspace controls the selected account: select → start → pause.\nThe selection click also reaches the game; Esc cancels selection.')
        hint.setWordWrap(True); layout.addWidget(hint)
        self.shortcut_status = QLabel('Alt+Backspace: checking KDE shortcut…')
        self.shortcut_status.setWordWrap(True); layout.addWidget(self.shortcut_status)
        self.cursor_prompt = QLabel(None, Qt.ToolTip | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.cursor_prompt.setAttribute(Qt.WA_ShowWithoutActivating)
        self.cursor_prompt.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.cursor_prompt.setText('Click a target point • Esc cancels')
        self.cursor_prompt.setStyleSheet('QLabel { background: #20242b; color: #ffffff; border: 1px solid #728096; border-radius: 5px; padding: 8px; }')
        self.cursor_prompt.adjustSize()
        self.prompt_timer = QTimer(self); self.prompt_timer.timeout.connect(self.position_prompt)
        self.prompt_timer.setInterval(40)
        self.hotkey = QShortcut(QKeySequence('Alt+Backspace'), self)
        self.hotkey.setAutoRepeat(False)
        self.hotkey.activated.connect(self.shortcut_action)
        self.global_hotkey = None
        try:
            if 'KDE' not in os.environ.get('XDG_CURRENT_DESKTOP', '').upper():
                raise RuntimeError('Use your desktop’s custom keyboard shortcut settings.')
            from global_hotkey import GlobalHotkey
            self.global_hotkey = GlobalHotkey(self)
            self.global_hotkey.activated.connect(self.shortcut_action)
            self.global_hotkey.register()
            self.hotkey.setEnabled(False)
            self.shortcut_status.setText('Alt+Backspace controls the selected instance across the desktop.')
        except Exception as exc:
            if self.global_hotkey:
                self.global_hotkey.close()
            self.shortcut_status.setText('Desktop hotkey unavailable. Bind Alt+Backspace to helpers/toggle.sh in your desktop’s shortcut settings.')
            print(f'Optional KDE shortcut: {exc}', file=sys.stderr)
        self.set_connected(False)
        self.timer = QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(250)
        self.interval.editingFinished.connect(self.rate_edited)
        self.cps_mode.toggled.connect(self.units_changed)
        self.remember.toggled.connect(self.save_preferences)
        self.reuse.toggled.connect(self.save_preferences)
        self.input_mode.currentIndexChanged.connect(self.save_preferences)
        self.instances.currentIndexChanged.connect(self.switch_session)
        self.accounts.currentCellChanged.connect(self.account_selected)
        self.refresh_instances(games=games)

    def refresh_instances(self, checked=False, games=None):
        retry = games is None
        games = find_games() if games is None else games
        selected = self.session['id'] if self.session else None
        blocker = QSignalBlocker(self.instances)
        self.instances.clear()
        for game in games:
            key = game['id']
            session = self.sessions.get(key)
            if session is None or session['start'] != game['start']:
                session = dict(game, state=STATE / 'sessions' / key, started=0, reuse=False,
                               launcher=None, values={}, ended=False)
                session['state'].mkdir(parents=True, exist_ok=True)
                # Keep the pre-upgrade preferences for the first session only.
                prefs = session['state'] / 'settings.ini'
                if not self.sessions and not prefs.exists() and (STATE / 'settings.ini').exists():
                    prefs.write_bytes((STATE / 'settings.ini').read_bytes())
                self.sessions[key] = session
                session['preferences'] = read_preferences(session['state'])
            elif retry and (session['ended'] or (session['launcher'] is not None
                                                 and session['launcher'].poll() is not None)):
                # The worker may fail while Foxhole stays alive. A manual
                # Refresh must allow another launch for that same game PID.
                session.update(started=0, launcher=None, values={}, ended=False)
            self.instances.addItem(game['label'], key)
            self.instances.setItemData(self.instances.count() - 1, game['prefix'], Qt.ToolTipRole)
            self.launch_session(session)
        table_blocker = QSignalBlocker(self.accounts)
        self.accounts.setRowCount(len(games))
        for row, game in enumerate(games):
            for col in range(self.accounts.columnCount()):
                self.accounts.setItem(row, col, QTableWidgetItem(game['label'] if col == 0 else ''))
            self.accounts.item(row, 0).setToolTip(game['prefix'])
        del table_blocker
        index = self.instances.findData(selected) if selected else 0
        self.instances.setCurrentIndex(max(0, index))
        del blocker
        if self.instances.count():
            self.switch_session(self.instances.currentIndex())
        else:
            self.close()

    def switch_session(self, index):
        if index < 0:
            return
        if self.session:
            self.remember_controls()
            write_command(self.session['state'], 'CANCEL', self.wire_preferences(self.session))
        self.show_prompt(False)
        self.session = self.sessions[self.instances.itemData(index)]
        self.cursor_prompt.setText('Click a point in ' + self.session['label'] + ' • Esc cancels')
        self.cursor_prompt.adjustSize()
        self.running = False
        self.set_connected(False)
        widgets = (self.interval, self.cps_mode, self.remember, self.reuse, self.input_mode)
        blockers = [QSignalBlocker(w) for w in widgets]
        interval, remember, shift, cps, alt = self.session['preferences']
        self.interval_ms = interval
        self.cps_mode.setChecked(cps); self.render_rate()
        self.remember.setChecked(remember); self.reuse.setChecked(self.session['reuse'])
        self.input_mode.setCurrentIndex(2 if alt else int(shift))
        del blockers
        table_blocker = QSignalBlocker(self.accounts)
        self.accounts.selectRow(index)
        del table_blocker
        marker = STATE / '.active-session.tmp'
        marker.write_text(self.session['id'] + '\n')
        os.replace(marker, STATE / 'active-session')
        self.status.setText('Connecting to ' + self.session['label'] + '…')
        self.poll()

    def account_selected(self, row, column, previous_row, previous_column):
        if row >= 0:
            self.instances.setCurrentIndex(row)

    def remember_controls(self):
        if self.session is not None:
            mode = self.input_mode.currentIndex()
            self.session['preferences'] = (self.interval_ms, self.remember.isChecked(), mode == 1,
                                           self.cps_mode.isChecked(), mode == 2)
            self.session['reuse'] = self.reuse.isChecked()

    @staticmethod
    def wire_preferences(session):
        interval, remember, shift, cps, alt = session['preferences']
        return interval, remember, session['reuse'], shift, cps, alt

    def launch_session(self, session):
        launcher = session['launcher']
        if session['started'] and (launcher is None or launcher.poll() is None):
            return
        if session['ended']:
            return
        session['started'] = time.time()
        write_command(session['state'], 'STOP')
        # Reuse a surviving worker after a controller crash, but always pause it.
        status = session['state'] / 'worker-status'
        try:
            if time.time() - status.stat().st_mtime < 2 and 'exited=0' in status.read_text():
                session['started'] = status.stat().st_mtime
                return
        except OSError:
            pass
        with (session['state'] / 'launch.log').open('w') as log:
            session['launcher'] = subprocess.Popen(
                ['bash', str(PACKAGE / 'helpers/launch-worker.sh'), str(session['pid']),
                 session['start'], str(session['state'])], stdout=log, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, start_new_session=True)

    def command_all(self, verb):
        for session in self.sessions.values():
            if session['started']:
                write_command(session['state'], verb)
        if verb == 'STOP':
            self.batch_status.setText('Paused all accounts. Targets retained.')

    def start_all_accounts(self):
        self.remember_controls()
        self.poll()
        started = 0
        skipped = 0
        for index in range(self.instances.count()):
            session = self.sessions[self.instances.itemData(index)]
            values = session['values']
            if (session['ended'] or values.get('exited') != '0' or values.get('target') != '1'
                    or values.get('selecting') == '1'):
                skipped += 1
                continue
            write_command(session['state'], 'RUN', self.wire_preferences(session))
            started += 1
        message = f'Start requested for {started} account(s), each with its own rate and input.'
        if skipped:
            message += f' Skipped {skipped}: connect and set a target first.'
        self.batch_status.setText(message)

    def render_rate(self):
        blocker = QSignalBlocker(self.interval)
        if self.cps_mode.isChecked():
            self.interval.setDecimals(9); self.interval.setRange(1000 / 60000, 1000)
            self.interval.setSuffix(' clicks/s'); self.interval.setSingleStep(1)
            self.interval.setValue(1000 / self.interval_ms)
        else:
            self.interval.setDecimals(0); self.interval.setRange(1, 60000)
            self.interval.setSuffix(' ms'); self.interval.setSingleStep(1)
            self.interval.setValue(self.interval_ms)

    def rate_edited(self):
        value = self.interval.value()
        self.interval_ms = max(1, min(60000, int((1000 / value if self.cps_mode.isChecked() else value) + 0.5)))
        self.render_rate()
        self.save_preferences()

    def units_changed(self):
        # Preserve the canonical interval; switching units must never change speed.
        self.render_rate()
        self.save_preferences()

    def position_prompt(self):
        pos = QCursor.pos() + QPoint(18, 24)
        screen = QApplication.screenAt(QCursor.pos())
        if screen:
            rect = screen.availableGeometry()
            pos.setX(max(rect.left(), min(pos.x(), rect.right() - self.cursor_prompt.width())))
            pos.setY(max(rect.top(), min(pos.y(), rect.bottom() - self.cursor_prompt.height())))
        self.cursor_prompt.move(pos)

    def show_prompt(self, selecting):
        if selecting:
            self.position_prompt()
            self.cursor_prompt.show()
            self.prompt_timer.start()
        else:
            self.prompt_timer.stop()
            self.cursor_prompt.hide()

    def set_connected(self, connected):
        self.connected = connected
        if not connected:
            self.show_prompt(False)
        for button in (self.select, self.toggle): button.setEnabled(connected)

    def shortcut_action(self):
        if self.connected:
            self.command('TOGGLE')

    def command(self, verb):
        try:
            if self.session is None:
                return
            self.remember_controls()
            write_command(self.session['state'], verb, self.wire_preferences(self.session))
            if verb == 'SELECT':
                self.status.setText('Switch to Foxhole now and click the target point.')
            elif verb == 'RUN':
                self.running = True
            elif verb in ('STOP', 'PAUSE'):
                self.running = False
        except OSError as exc:
            self.status.setText(f'Cannot write command: {exc}')

    def save_preferences(self):
        self.remember_controls()
        if self.connected:
            self.command('CONFIG')

    def poll(self):
        connected_count = clicking_count = ready_count = 0
        for session in self.sessions.values():
            if not session['started']:
                continue
            fresh = False
            values = {}
            try:
                path = session['state'] / 'worker-status'
                stamp = path.stat().st_mtime
                values = dict(line.split('=', 1) for line in path.read_text().splitlines() if '=' in line)
                fresh = stamp >= session['started'] and time.time() - stamp < 3
                if stamp >= session['started'] and values.get('exited') == '1':
                    session['ended'] = True
            except (OSError, ValueError):
                pass
            session['values'] = values if fresh else {}
            connected = fresh and not session['ended']
            status = ('worker exited' if session['ended'] else 'connecting' if not fresh else
                      'selecting' if values.get('selecting') == '1' else
                      'clicking' if values.get('running') == '1' else
                      'ready' if values.get('target') == '1' else 'needs target')
            row = self.instances.findData(session['id'])
            if row >= 0:
                connected_count += int(connected)
                clicking_count += int(connected and values.get('running') == '1')
                ready_count += int(connected and values.get('target') == '1' and values.get('selecting') != '1')
                interval, _, shift, cps, alt = session['preferences']
                texts = (status,
                         f'{values.get("x", "?")}, {values.get("y", "?")}' if connected and values.get('target') == '1' else 'Set Target',
                         f'{1000 / interval:g} clicks/s' if cps else f'{interval} ms',
                         INPUT_MODES[2 if alt else int(shift)])
                for column, text in enumerate(texts, 1):
                    self.accounts.item(row, column).setText(text)
                    self.accounts.item(row, column).setToolTip(values.get('message', ''))
            if session is self.session:
                self.set_connected(fresh and not session['ended'])
                self.running = fresh and values.get('running') == '1'
                self.show_prompt(self.connected and values.get('selecting') == '1')
                if self.connected:
                    self.status.setText(values.get('message', 'Worker ready.'))
                elif session['ended']:
                    self.status.setText('Clicker worker exited. Press Refresh to reconnect. Log: ' + str(session['state'] / 'launch.log'))
                elif session['launcher'] is not None and session['launcher'].poll() is not None:
                    self.status.setText('Worker launch failed. Press Refresh to retry. Log: ' + str(session['state'] / 'launch.log'))
                elif time.time() - session['started'] > 15:
                    self.status.setText('Worker unavailable. Refresh to retry. Log: ' + str(session['state'] / 'launch.log'))
        self.overview.setText(f'{self.instances.count()} accounts · {connected_count} connected · {clicking_count} clicking')
        self.start_all.setEnabled(ready_count > 0)
        if time.monotonic() - self.last_game_check > 2:
            self.last_game_check = time.monotonic()
            if not find_games():
                self.close()

    def closeEvent(self, event):
        self.timer.stop()
        self.show_prompt(False)
        if self.global_hotkey:
            self.global_hotkey.close()
        self.command_all('EXIT')
        event.accept()


def main():
    STATE.mkdir(parents=True, exist_ok=True)
    lock = open(STATE / 'controller.lock', 'a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('Foxhole Clicker controller is already open. Use Alt+Tab to find it.')
        return
    app = QApplication(sys.argv)
    app.setApplicationName('Foxhole Clicker')
    games = find_games()
    if not games:
        QMessageBox.information(None, 'Foxhole Clicker', 'Start Foxhole through Steam first, then open the clicker.')
        return
    controller = Controller(games); controller.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
