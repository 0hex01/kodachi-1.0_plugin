"""Terminal9 Kodachi live VM launcher, version 1.0."""
import fcntl
import hashlib
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import socket

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('XDG_DATA_HOME') or Path.home() / '.local/share') / 'terminal9/9vm-kodachi'
PLUGINS = Path(os.getenv('XDG_CONFIG_HOME') or Path.home() / '.config') / 'terminal9/plugins'
AGREEMENT = '9vm-kodachi-agreement.txt'
QEMU = '/usr/bin/qemu-system-x86_64'


def authenticate(*, plugin_install=False):
    if os.geteuid() == 0:
        raise RuntimeError('Run as your desktop user. Terminal9 will ask for sudo authentication.')
    # Probe the same command, ignoring cached tickets. Kodachi permits sudo true.
    cmd = ['/usr/bin/sudo', '-k', '--', '/usr/bin/id', '-u']
    probe = subprocess.run([cmd[0], '-n', *cmd[1:]], capture_output=True)
    if probe.returncode == 0:
        raise RuntimeError('Passwordless sudo cannot verify the plugin password.')
    # The host plugin command just ran sudo -v on this terminal. Allow its
    # validation for installation only. Every VM launch still ignores tickets.
    if plugin_install:
        cmd.remove('-k')
    if subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode:
        raise RuntimeError('Authentication cancelled or unsuccessful.')


def ensure_qemu(gui):
    probes = [('qemu-system-x86', Path(QEMU).is_file()),
              ('qemu-utils', shutil.which('qemu-img') is not None)]
    if gui:
        probes.append(('qemu-system-gui',
                       any(Path('/usr/lib').glob('*/qemu/ui-gtk.so'))))
    missing = [pkg for pkg, ok in probes if not ok]
    if not missing:
        return
    print('Installing QEMU: ' + ' '.join(missing))
    # authenticate() left a fresh sudo ticket, so apt runs unattended here.
    cmd = ['/usr/bin/sudo', 'apt', 'install', '-y', *missing]
    if subprocess.run(cmd).returncode:
        raise RuntimeError('QEMU installation failed. Run: sudo apt install ' + ' '.join(missing))
    if not Path(QEMU).is_file() or not shutil.which('qemu-img'):
        raise RuntimeError('QEMU is still unavailable after apt install.')


def install():
    PLUGINS.mkdir(mode=0o700, parents=True, exist_ok=True)
    if PLUGINS.is_symlink():
        raise RuntimeError('Refusing a symlink plugin directory.')
    files = ['9vm-kodachi.so', AGREEMENT, '9vm-kodachi.py', '9vm-kodachi.bash']
    manifest = '9vm-kodachi.bash.manifest'
    with tempfile.TemporaryDirectory(dir=PLUGINS) as tmp:
        stage = Path(tmp)
        for name in files:
            shutil.copyfile(ROOT / name, stage / name)
        (stage / manifest).write_text('terminal9-plugin-cleanup-v1\n# version 1.0\n' +
                                      ''.join(f'file {name}\n' for name in files[:-1]))
        for name in [manifest, *files]:
            os.replace(stage / name, PLUGINS / name)



def agreement_dialog():
    terminal = os.getenv('TERMINAL9_BIN') or shutil.which('terminal9')
    if not terminal or not (ROOT / '9vm-kodachi.so').is_file():
        raise RuntimeError('Terminal9 and the native plugin are required. Run make first.')
    env = dict(os.environ, TERMINAL9_NATIVE_PLUGIN_DIR=str(ROOT),
               TERMINAL9_WINDOW_PLUGIN='9vm-kodachi', TERMINAL9_WINDOW_TARGET=str(ROOT / AGREEMENT))
    # The host forks. Its window retains stdout until closed, including on Disagree.
    with subprocess.Popen([terminal], env=env, stdout=subprocess.PIPE) as host:
        if not select.select([host.stdout], [], [], 20)[0]:
            raise RuntimeError('Terminal9 did not open the agreement window.')
        if host.stdout.readline() != b'9vm-kodachi:ready\n':
            raise RuntimeError('Could not display the agreement in Terminal9.')
        return host.stdout.readline() == b'9vm-kodachi:agree\n'


def consent():
    digest = hashlib.sha256((ROOT / AGREEMENT).read_bytes()).hexdigest()
    record = DATA / 'accepted.sha256'
    with (DATA / 'agreement.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if record.is_file() and record.read_text() == digest:
            return True
        if not agreement_dialog():
            return False
        with tempfile.TemporaryDirectory(dir=DATA) as tmp:
            marker = Path(tmp) / 'accepted'
            marker.write_text(digest)
            marker.replace(record)
        return True


def iso_images(folder):
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.iso')


def show_iso_instructions(folder):
    print(f"""
Kodachi OS by Warith Al Maawali — XFCE live ISO required

1. Visit the official Kodachi downloads page
   https://kodachi.cloud/downloads/
2. Download the Kodachi XFCE ISO
   https://kodachi.cloud/downloads/download.php?f=xfce-iso
3. In your file manager, press Ctrl+L, paste the folder path below and press Enter.
   Copy one downloaded .iso into that folder. Then run 9vm-kodachi or 9vm-kodachi gui.

ISO DESTINATION FOLDER
   {folder}/
""")


def select_iso(folder):
    images = iso_images(folder)
    if not images:
        show_iso_instructions(folder)
        return None
    if len(images) > 1:
        raise RuntimeError(f'Keep one Kodachi XFCE .iso in {folder} to select the guest version.')
    return images[0]


def boot_files(iso, work):
    archiver = shutil.which('7z') or shutil.which('7zz')
    if not archiver:
        raise RuntimeError('Install the Debian 7zip package to read Kodachi live media.')
    extract = [archiver, 'x', '-so', '-tiso', str(iso)]
    grub = subprocess.check_output([*extract, 'boot/grub/grub.cfg'], text=True)
    live = re.search(r'menuentry "Kodachi Live [^\n]+\n.*?^\s*linux\s+/live/vmlinuz-([\w.+-]+)\s+([^\n]+)',
                     grub, re.M | re.S)
    if not live:
        raise RuntimeError(f'{iso.name} does not contain a supported Kodachi Live boot entry.')
    version, args = live.groups()
    if '$kbase' in args:
        base = re.search(r'^\s*set kbase="([^"\n]+)"', grub, re.M)
        if not base:
            raise RuntimeError('Missing Kodachi live boot settings.')
        args = args.replace('$kbase', base[1])
    args = args.replace('${kbl}', '').replace('${findiso}', '').removesuffix('---').strip()
    if 'boot=live' not in args.split() or '$' in args:
        raise RuntimeError('Unsupported Kodachi live boot settings.')
    for name in ('vmlinuz', 'initrd.img'):
        with (work / name).open('wb') as output:
            subprocess.run([*extract, f'live/{name}-{version}'], stdout=output, check=True)
            if not output.tell():
                raise RuntimeError(f'Missing {name} in {iso.name}.')
    return args


def command(iso, work, gui, accel=None):
    args = boot_files(iso, work)
    kvm = os.access('/dev/kvm', os.R_OK | os.W_OK)
    if accel:
        kvm = accel == 'kvm'
    cmd = [QEMU, '-name', 'Kodachi OS', '-machine', 'q35', '-accel', 'kvm' if kvm else 'tcg',
           '-cpu', 'host' if kvm else 'max', '-smp', '2', '-m', '4096',
           '-cdrom', str(iso), '-kernel', str(work / 'vmlinuz'), '-initrd', str(work / 'initrd.img'),
           '-nic', 'user,model=virtio-net-pci', '-monitor', 'none']
    args += ' systemd.wants=serial-getty@ttyS0.service'
    cmd += ['-serial', 'mon:stdio']
    if gui:
        cmd += ['-display', 'gtk', '-device', 'usb-ehci', '-device', 'usb-tablet']
    else:
        args += ' systemd.unit=multi-user.target'
        cmd += ['-display', 'none', '-no-reboot']
    return [*cmd, '-append', args]


def guest_login_hint():
    # Use the public live-image defaults from the agreement the user accepted.
    text = (ROOT / AGREEMENT).read_text(encoding='utf-8')
    match = re.search(r'^Login: [^\r\n]+\nPassword: [^\r\n]+\s*\Z', text, re.M)
    if not match:
        return b''
    defaults = match[0].strip().replace('\n', '\r\n')
    return f'Kodachi live VM defaults\r\n{defaults}\r\n'.encode()


def forward_console(source, output, hint):
    # The serial port may deliver the first prompt across multiple reads.
    prompt = b'kodachi login:'
    pending = b''
    while chunk := source.read1(65536):
        data = pending + chunk
        if hint and prompt in data:
            data = data.replace(prompt, hint + prompt, 1)
            hint = b''
        pending = b''
        if hint:
            start = data.rfind(b'k', -len(prompt))
            if start >= 0 and prompt.startswith(data[start:]):
                pending = data[start:]
                data = data[:start]
        output.write(data)
        output.flush()
    if pending:
        output.write(pending)
        output.flush()


def seed_guest(seed, control, gui):
    """Populate Debian live-boot's writable layer without editing the ISO."""
    (seed / 'persistence.conf').write_text('/ union\n')
    root = seed / 'rw'

    def write(name, content, mode=0o644):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(mode)

    write('usr/local/bin/terminal9-control', control, 0o755)
    for name in ('9save', '9open', '9delete', '9vmopen', '9vmdelete', '9vmpause',
                 '9pause', 'vmpause', '9vm-pause', '9vm', '9vm-gui', '9private', '9clear'):
        (root / 'usr/local/bin' / name).symlink_to('terminal9-control')
    write('usr/local/bin/9vmsave', '#!/bin/sh\nexec /usr/local/bin/9save "$@"\n', 0o755)
    write('usr/local/bin/9help', '''#!/bin/sh
cat <<'HELP'
9save / 9vmsave        Name and keep this encrypted Kodachi workspace
9pause / 9vmpause      Save memory and return to Terminal9
                       Also available as vmpause and 9vm-pause
9open / 9vmopen        Open a saved VM or resume a paused VM
9delete / 9vmdelete    Delete a saved VM after confirmation
9vm / 9vm-gui          Check whether this pane already runs a VM
9private on|off|status Control host pane privacy
9clear                 Clear the host pane
exit / logout          Power off and return to Terminal9
HELP
''', 0o755)
    write('etc/udev/rules.d/99-terminal9-control.rules',
          'SUBSYSTEM=="virtio-ports", ATTR{name}=="org.terminal9.control", OWNER="kodachi", MODE="0600"\n')
    # Only the guest's interactive shell requests shutdown. Scripts and
    # subshells keep their normal exit semantics.
    write('usr/local/lib/terminal9/shell.bash', '''
if [[ $- == *i* && $USER == kodachi ]]; then
    exit() {
        if (( BASH_SUBSHELL == 0 )) && [[ $BASHPID == $$ ]]; then
            touch "/run/user/$UID/terminal9-poweroff" || return 1
        fi
        builtin exit "$@"
    }
    logout() { exit "$@"; }
fi
''')
    write('usr/local/lib/terminal9/setup', '''#!/bin/sh
set -eu
line='. /usr/local/lib/terminal9/shell.bash'
grep -qxF "$line" /etc/bash.bashrc || printf '\\n%s\\n' "$line" >> /etc/bash.bashrc
''', 0o755)
    units = 'etc/systemd/system/'
    write(units + 'terminal9-setup.service', '''[Unit]
Before=serial-getty@ttyS0.service display-manager.service
[Service]
Type=oneshot
ExecStart=/usr/local/lib/terminal9/setup
''')
    write(units + 'terminal9-poweroff.path', '''[Path]
PathExists=/run/user/1000/terminal9-poweroff
''')
    write(units + 'terminal9-poweroff.service', '''[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/systemctl --no-block poweroff
''')
    wants = root / units / 'multi-user.target.wants'
    wants.mkdir(parents=True, exist_ok=True)
    for unit in ('terminal9-setup.service', 'terminal9-poweroff.path'):
        (wants / unit).symlink_to('../' + unit)
    write(units + 'serial-getty@ttyS0.service.d/terminal9.conf', '''[Service]
ExecStopPost=/usr/bin/systemctl --no-block poweroff
''')
    if gui:
        write('etc/lightdm/lightdm.conf.d/90-terminal9.conf', '''[Seat:*]
session-cleanup-script=/usr/bin/systemctl --no-block poweroff
''')
    for folder, _, _ in os.walk(root):
        os.chmod(folder, 0o755)


def prepare_workspace(workspace, key_file, control, gui):
    # The VM manager has already authenticated via unlock_vm_key, including
    # when reopening a saved workspace directly with 9vmopen.
    if not shutil.which('fakeroot') or not Path('/usr/sbin/mkfs.ext4').is_file():
        raise RuntimeError('Install fakeroot and e2fsprogs for Kodachi VM workspaces.')
    folder = DATA / 'iso'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not consent():
        return None
    iso = select_iso(folder)
    if not iso:
        return None
    disk = workspace / 'terminal9-vm-encrypted.qcow2'
    marker = workspace / 'kodachi-iso.sha256'
    with iso.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    if disk.is_symlink():
        raise RuntimeError('Refusing a linked Kodachi disk.')
    if disk.exists():
        if marker.read_text() != digest:
            raise RuntimeError('Restore the original Kodachi ISO before reopening this VM.')
        return iso
    with tempfile.TemporaryDirectory(dir=workspace) as tmp:
        seed = Path(tmp) / 'seed'
        seed.mkdir()
        seed_guest(seed, control, gui)
        encrypted = Path(tmp) / 'disk.qcow2'
        # Seed a sparse filesystem in memory. Only the encrypted image is
        # written to the workspace, even if creation is interrupted.
        with os.fdopen(os.memfd_create('kodachi-seed'), 'w+b') as raw:
            raw.truncate(24 << 30)
            fd = raw.fileno()
            source = f'/proc/self/fd/{fd}'
            subprocess.run(['fakeroot', '/usr/sbin/mkfs.ext4', '-q', '-F', '-L', 'persistence',
                            '-d', seed, source], pass_fds=(fd,), check=True)
            subprocess.run(['qemu-img', 'convert', '--object', f'secret,id=t9key,file={key_file}',
                            '-f', 'raw', '-O', 'qcow2', '-o', 'encrypt.format=luks,encrypt.key-secret=t9key',
                            source, encrypted], pass_fds=(fd,), check=True)
        encrypted.chmod(0o600)
        marker.write_text(digest)
        encrypted.replace(disk)
    return iso


def workspace_command(iso, work, gui, accel, disk, key_file, incoming):
    cmd = command(iso, work, gui, accel)
    cmd[-1] += ' persistence persistence-storage=filesystem'
    cmd += ['-object', f'secret,id=t9key,file={key_file}', '-drive',
            f'file={disk},if=virtio,format=qcow2,cache=none,encrypt.key-secret=t9key']
    if incoming:
        cmd += ['-incoming', incoming]
    return cmd


def start_console(cmd, workspace, suspended):
    hint = b'' if suspended or not sys.stdout.isatty() else guest_login_hint()
    guest = subprocess.Popen(cmd, cwd=workspace, start_new_session=True,
                             stdout=subprocess.PIPE if hint else None)
    if hint:
        threading.Thread(target=forward_console, args=(guest.stdout, sys.stdout.buffer, hint),
                         daemon=True).start()
    return guest


def launch(iso, gui):
    endpoint = os.getenv('TERMINAL9_PANE_SOCKET')
    if not endpoint:
        raise RuntimeError('Run this command in a regular Terminal9 pane.')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as pane:
        pane.connect(endpoint)
        pane.sendall(b'J' if gui else b'K')
        reply = pane.recv(256).decode(errors='replace')
    if not reply or reply == 'No change' or 'unknown' in reply.lower():
        raise RuntimeError('Install Terminal9 3.1 and reopen Terminal9 for Kodachi VM support.')
    print(reply)
    return 0


def main(mode):
    os.umask(0o077)
    authenticate(plugin_install=mode == 'plugin-install')
    folder = DATA / 'iso'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if mode in ('install', 'plugin-install'):
        install()
        if mode == 'install':
            print('Open a new Terminal9 pane to use 9vm-kodachi.')
        if not iso_images(folder):
            show_iso_instructions(folder)
        return 0
    if not consent():
        print('Kodachi launch cancelled.')
        return 1
    ensure_qemu(mode == 'gui')
    iso = select_iso(folder)
    return launch(iso, mode == 'gui') if iso else 0


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('install', 'plugin-install', 'headless', 'gui'):
        sys.exit('Usage: 9vm-kodachi [gui]')
    try:
        sys.exit(main(sys.argv[1]))
    except (OSError, RuntimeError, subprocess.CalledProcessError, UnicodeError) as exc:
        sys.exit(f'9vm-kodachi: {exc}')
    except KeyboardInterrupt:
        sys.exit(130)
