"""Connection regression tests; never launch Wine or send game input."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'helpers'))
from display_bridge import DisplayBridge


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.host = self.root / 'host'
        self.host.mkdir()
        self.game = self.root / 'game'
        target = self.game / 'tmp/.X11-unix'
        target.mkdir(parents=True)
        self.target = target / 'X3'
        self.server = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.server.close)
        self.server.bind(str(self.target))
        self.server.listen(1)

    def test_isolated_display_connects_and_cleans_up_on_error(self):
        with self.assertRaisesRegex(ValueError, 'worker failed'):
            with DisplayBridge(':3.0', self.game, self.host) as bridge:
                self.assertEqual(bridge.display, ':1000.0')
                alias = bridge.path
                client = socket.socket(socket.AF_UNIX)
                self.addCleanup(client.close)
                client.connect(str(alias))
                peer, _ = self.server.accept()
                self.addCleanup(peer.close)
                client.sendall(b'X11')
                self.assertEqual(peer.recv(3), b'X11')
                raise ValueError('worker failed')
        self.assertFalse(alias.is_symlink())

    def test_existing_host_display_needs_no_alias(self):
        (self.host / 'X3').symlink_to(self.target)
        with DisplayBridge(':3', self.game, self.host) as bridge:
            self.assertEqual(bridge.display, ':3')
            self.assertIsNone(bridge.path)
        self.assertTrue((self.host / 'X3').exists())

    def test_never_replaces_existing_or_stale_display(self):
        occupied = self.host / 'X1000'
        occupied.symlink_to(self.root / 'missing')
        with DisplayBridge('unix/:3', self.game, self.host) as bridge:
            self.assertEqual(bridge.display, ':1001')
        self.assertTrue(occupied.is_symlink())

    def test_cleanup_leaves_replacement_alone(self):
        with DisplayBridge(':3', self.game, self.host) as bridge:
            bridge.path.unlink()
            bridge.path.write_text('replacement')
        self.assertEqual(bridge.path.read_text(), 'replacement')

    def test_unavailable_socket_has_actionable_error(self):
        with self.assertRaisesRegex(RuntimeError, 'socket is unavailable'):
            DisplayBridge(':4', self.game, self.host)


os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import controller
from PySide6.QtWidgets import QApplication


class RetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.game = dict(id='a' * 20, pid=123, start='456', label='Test', prefix='/test/pfx')
        for p in (patch.object(controller, 'STATE', self.state),
                  patch.object(controller, 'find_games', return_value=[self.game]),
                  patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': ''})):
            p.start(); self.addCleanup(p.stop)
        self.popen = patch.object(controller.subprocess, 'Popen').start()
        self.addCleanup(patch.stopall)
        self.popen.return_value.poll.return_value = None
        self.window = controller.Controller([self.game])
        self.addCleanup(self.window.close)

    def test_refresh_retries_failed_launch_for_same_game(self):
        self.popen.return_value.poll.return_value = 2
        self.window.poll()
        self.assertFalse(self.window.connected)
        self.assertIn('launch failed', self.window.status.text())
        self.window.refresh_instances()
        self.assertEqual(self.popen.call_count, 2)
        self.assertFalse(self.window.session['ended'])

    def test_worker_exit_keeps_controller_available_for_retry(self):
        session = self.window.session
        session['started'] = time.time() - 1
        status = session['state'] / 'worker-status'
        status.write_text('exited=1\nrunning=0\nselecting=0\nmessage=Worker exited.\n')
        with patch.object(self.window, 'close') as close:
            self.window.poll()
            close.assert_not_called()
        self.assertTrue(session['ended'])
        self.assertIn('Press Refresh', self.window.status.text())
        self.window.refresh_instances()
        self.assertEqual(self.popen.call_count, 2)
        self.assertFalse(self.window.session['ended'])


class MultiAccountTests(RetryTests):
    def add_accounts(self):
        games = [self.game, dict(self.game, id='b' * 20, pid=789, label='box2', prefix='/box2/pfx')]
        self.window.refresh_instances(games=games)
        return list(self.window.sessions.values())

    def heartbeat(self, session, target=True, running=False, selecting=False):
        session['started'] = time.time() - 1
        (session['state'] / 'worker-status').write_text(
            f'exited=0\nrunning={int(running)}\nselecting={int(selecting)}\n'
            f'target={int(target)}\nx=100\ny=200\nmessage=Test worker\n')

    def test_all_accounts_connect_without_switching(self):
        sessions = self.add_accounts()
        self.assertEqual(self.popen.call_count, 2)
        self.assertTrue(all(s['started'] for s in sessions))
        self.assertEqual(self.window.accounts.rowCount(), 2)

    def test_start_all_preserves_each_accounts_rate_and_input(self):
        first, second = self.add_accounts()
        self.heartbeat(first); self.heartbeat(second)
        self.window.poll()
        self.window.interval_ms = 250
        self.window.input_mode.setCurrentIndex(1)
        self.window.save_preferences()
        self.window.instances.setCurrentIndex(1)
        self.window.interval_ms = 750
        self.window.input_mode.setCurrentIndex(2)
        self.window.save_preferences()
        self.window.start_all_accounts()
        a = (first['state'] / 'state').read_text().splitlines()
        b = (second['state'] / 'state').read_text().splitlines()
        self.assertEqual(a[0], 'RUN'); self.assertEqual(b[0], 'RUN')
        self.assertEqual((a[2], a[5], a[7]), ('250', '1', '0'))
        self.assertEqual((b[2], b[5], b[7]), ('750', '0', '1'))
        self.window.instances.setCurrentIndex(0)
        self.assertEqual(self.window.interval_ms, 250)
        self.assertEqual(self.window.input_mode.currentIndex(), 1)
        # Switching cancels selection, but never stops another running account.
        self.assertEqual((second['state'] / 'state').read_text().splitlines()[0], 'CANCEL')
        self.window.command_all('STOP')
        for session in (first, second):
            self.assertEqual((session['state'] / 'state').read_text().splitlines()[0], 'STOP')

    def test_start_all_skips_unset_and_selecting_accounts(self):
        first, second = self.add_accounts()
        for target, selecting in ((False, False), (True, True)):
            self.heartbeat(first)
            self.heartbeat(second, target=target, selecting=selecting)
            (second['state'] / 'state').write_text('STOP\n')
            self.window.start_all_accounts()
            self.assertEqual((first['state'] / 'state').read_text().splitlines()[0], 'RUN')
            self.assertEqual((second['state'] / 'state').read_text(), 'STOP\n')
            self.assertIn('Skipped 1', self.window.batch_status.text())

    def test_table_selection_follows_account_without_stopping_others(self):
        first, second = self.add_accounts()
        self.heartbeat(first, running=True); self.heartbeat(second)
        self.window.poll()
        self.window.accounts.selectRow(1)
        self.assertIs(self.window.session, second)
        self.assertIn('1 clicking', self.window.overview.text())
        self.assertEqual(self.window.accounts.item(0, 1).text(), 'clicking')
        self.assertEqual((first['state'] / 'state').read_text().splitlines()[0], 'CANCEL')


if __name__ == '__main__':
    unittest.main()
