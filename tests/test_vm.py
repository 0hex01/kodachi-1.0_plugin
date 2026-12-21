import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('vm', ROOT / '9vm-kodachi.py')
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)


class LaunchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / vm.AGREEMENT).write_text('Test terms')
        self.enterContext(patch.multiple(vm, ROOT=self.root, DATA=self.root / 'data',
                                         PLUGINS=self.root / 'plugins'))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_live_defaults_precede_first_serial_prompt(self):
        (self.root / vm.AGREEMENT).write_text('Terms\nLogin: demo\nPassword: sample\n')
        prompt = b'kodachi login: '
        for split in range(1, len(prompt)):
            source = unittest.mock.Mock()
            source.read1.side_effect = [b'boot\r\n' + prompt[:split], prompt[split:], prompt, b'']
            output = io.BytesIO()
            vm.forward_console(source, output, vm.guest_login_hint())
            self.assertEqual(output.getvalue(), b'boot\r\nKodachi live VM defaults\r\n'
                             b'Login: demo\r\nPassword: sample\r\n' + prompt * 2)

    def test_authentication_failure_stops_before_install_or_launch(self):
        with patch.object(vm, 'authenticate', side_effect=RuntimeError), patch.object(vm, 'consent') as ask:
            for mode in ('install', 'gui', 'headless'):
                with self.assertRaises(RuntimeError):
                    vm.main(mode)
            ask.assert_not_called()
            self.assertFalse(vm.PLUGINS.exists())

    def test_passwordless_sudo_is_rejected(self):
        with patch.object(vm.os, 'geteuid', return_value=1000), patch.object(subprocess, 'run') as run:
            run.return_value.returncode = 0
            with self.assertRaisesRegex(RuntimeError, 'Passwordless'):
                vm.authenticate()
            run.assert_called_once()

    def test_consent_and_iso_shared_between_modes(self):
        with patch.object(vm, 'authenticate') as auth, patch.object(vm, 'agreement_dialog', side_effect=[False, True, False]) as ask, patch.object(vm, 'launch', return_value=0) as launch:
            self.assertEqual(vm.main('headless'), 1)
            self.assertFalse((vm.DATA / 'accepted.sha256').exists())
            launch.assert_not_called()
            self.assertEqual(vm.main('gui'), 0)
            self.assertIn('https://kodachi.cloud/downloads/download.php?f=xfce-iso', self.output.getvalue())
            self.assertIn(str(vm.DATA / 'iso'), self.output.getvalue())
            iso = vm.DATA / 'iso/Kodachi Live.ISO'
            iso.touch()
            self.output.truncate(0)
            for mode in ('headless', 'gui'):
                self.assertEqual(vm.main(mode), 0)
                launch.assert_called_with(iso, mode == 'gui')
            self.assertNotIn('downloads', self.output.getvalue())
            self.assertEqual(ask.call_count, 2)
            (self.root / vm.AGREEMENT).write_text('Changed test terms')
            self.assertEqual(vm.main('gui'), 1)
            self.assertEqual(auth.call_count, 5)
            self.assertEqual(launch.call_count, 2)

    def test_guest_controls_are_available_in_both_modes(self):
        for gui in (False, True):
            seed = self.root / str(gui)
            seed.mkdir()
            vm.seed_guest(seed, 'control', gui)
            self.assertEqual((seed / 'persistence.conf').read_text(), '/ union\n')
            commands = seed / 'rw/usr/local/bin'
            self.assertIn('exec /usr/local/bin/9save', (commands / '9vmsave').read_text())
            for name in ('9vm', '9vm-gui', '9vmopen', '9vmdelete', '9vmpause', '9pause', 'vmpause', '9vm-pause',
                         '9save', '9open', '9delete', '9private', '9clear'):
                self.assertTrue((commands / name).samefile(commands / 'terminal9-control'))
            self.assertEqual((seed / 'rw/etc/lightdm/lightdm.conf.d/90-terminal9.conf').exists(), gui)

    def test_native_pane_requests(self):
        with patch.dict(vm.os.environ, TERMINAL9_PANE_SOCKET='/test/ui'), \
             patch.object(vm.socket, 'socket') as connection:
            pane = connection.return_value.__enter__.return_value
            pane.recv.return_value = b'VM starting'
            for gui, code in ((False, b'K'), (True, b'J')):
                self.assertEqual(vm.launch(self.root / 'live.iso', gui), 0)
                pane.sendall.assert_called_with(code)
            pane.recv.return_value = b'No change'
            with self.assertRaisesRegex(RuntimeError, 'Install Terminal9'):
                vm.launch(self.root / 'live.iso', False)

    def test_encrypted_drive_and_resume_in_both_modes(self):
        with patch.object(vm, 'boot_files', return_value='boot=live'):
            for gui in (True, False):
                cmd = vm.workspace_command(self.root / 'test.iso', self.root, gui, 'tcg',
                                           'disk.qcow2', 'test-key-file', 'defer')
                self.assertIn('encrypt.key-secret=t9key', cmd[cmd.index('-drive') + 1])
                self.assertEqual(cmd[cmd.index('-object') + 1], 'secret,id=t9key,file=test-key-file')
                self.assertEqual(cmd[cmd.index('-incoming') + 1], 'defer')
                self.assertEqual('-no-reboot' in cmd, not gui)

    def test_modes(self):
        with patch.object(vm, 'boot_files', return_value='boot=live ipv6.disable=1'):
            for gui in (True, False):
                cmd = vm.command(self.root / 'test.iso', self.root, gui)
                self.assertEqual(cmd[cmd.index('-display') + 1], 'gtk' if gui else 'none')
                self.assertIn('serial-getty@ttyS0.service', cmd[-1])
                self.assertEqual('multi-user.target' in cmd[-1], not gui)
                self.assertIn('ipv6.disable=1', cmd[-1])
                self.assertNotIn('sudo', cmd)
