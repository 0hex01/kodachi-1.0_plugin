# 9vm-kodachi 1.0

Terminal9 native ABI v1 plugin for Kodachi XFCE live media on amd64. Kodachi OS is created and maintained by Warith Al Maawali. [Official website](https://kodachi.cloud/) · [License](https://kodachi.cloud/docs/license.html)

[Plugin website](https://terminal9.neocities.org/kodachi.html)

Special thanks to **Warith Al Maawali** for creating Kodachi OS and for granting permission to offer it as a Terminal9 plugin. Visit [https://kodachi.cloud](https://kodachi.cloud/).

## Install

### From the tarball

Download and extract the install bundle, then in any Terminal9 pane run
`plugin` with the path to the extracted loader:

```bash
wget https://github.com/0hex01/kodachi-1.0_plugin/raw/main/9vm-kodachi-1.0.tar.gz -O 9vm-kodachi-1.0.tar.gz
tar -xzf 9vm-kodachi-1.0.tar.gz
plugin /path/to/9vm-kodachi-1.0/9vm-kodachi.bash
9vm-kodachi      # run the plugin — guest console in the pane
9vm-kodachi gui  # or the desktop in a window
```

### From the source tree

Install `terminal9-3.1.deb` (version `3.1`) on Kodachi or Debian 13 and restart Terminal9. Debian packages required for building and running include `build-essential`, `pkg-config`, `libgtk-3-dev`, `python3`, `sudo`, `7zip`, `fakeroot`, `e2fsprogs`, `qemu-utils`, `qemu-system-x86` and `qemu-system-gui` — the QEMU packages are installed automatically (`sudo apt install`) on the first `9vm-kodachi`/`9vm-kodachi gui` run if missing.

In a regular Terminal9 pane, install the complete bundle with the built-in command.

```bash
plugin ~/CascadeProjects/kodachi-1.0_plugin/9vm-kodachi.bash
```

Confirm replacement if prompted and authenticate with sudo. Both commands are available immediately and in new panes. To build from source, run `make` in the project directory before installation. `make install` also works outside Terminal9. Each launch requires fresh sudo authentication. QEMU runs as your desktop user.

### Repair a partial installation

Run `make install` in the complete source directory and open a new Terminal9
pane. This restores the runner, native module, agreement and manifest even
when the current shell still remembers an earlier installation. Terminal9
`3.1` also repairs the bundle when you repeat the `plugin` command.

## Launch

- `9vm-kodachi` starts a live guest in the current pane. Log in with the guest defaults shown above the prompt.
- `9vm-kodachi gui` opens the graphical guest in a separate window. `9vm-koadachi gui` is also accepted. Terminal9 immediately provides a protected host prompt while the desktop runs.

The first launch displays the agreement. Scroll to the end to enable Agree. Disagree or closing the window cancels the launch. Both commands share the acceptance record for the displayed agreement and the ISO directory.

Installation and launch both show the official links and destination while the ISO is missing. Visit the [official downloads page](https://kodachi.cloud/downloads/) and download the [XFCE ISO](https://kodachi.cloud/downloads/download.php?f=xfce-iso). Place one downloaded ISO in `~/.local/share/terminal9/9vm-kodachi/iso/` or the printed location if you use `XDG_DATA_HOME`. Run the command again.

The VM boots directly from the live image with 4 GiB RAM and two virtual CPUs. The plugin authenticates with sudo. Confirm pane replacement and unlock the encrypted disk when prompted. Unsaved changes disappear when the VM shuts down. The launcher uses KVM when available and software emulation otherwise. Guest login follows Kodachi's live media settings. The Terminal9 sudo password authenticates the host operation only.

## VM commands

On X11, Terminal9 places the host and QEMU side by side on launch and resume. In GUI mode, Terminal9 gives you a protected host prompt while QEMU displays the desktop. Commands typed here run on the host. Use `9save` or `9pause` to keep the VM. `exit` or `logout` requests guest shutdown and restores a regular pane.

Use the same commands in the serial console or an XFCE Bash terminal. Type `exit` or `logout` to power off and return to a regular Terminal9 prompt. Closing a desktop session also powers off the guest.

- `9save` (also `9vmsave` in the host shell and new Kodachi guests) names and retains the encrypted workspace. New workspaces use a 24 GiB LUKS-encrypted QCOW2 disk that grows as needed. Terminal9 verifies LUKS encryption at launch and reopen. Existing disks retain their size. Paused memory and device state use AES-GCM. The original ISO and workspace metadata remain readable.
- `9vmpause`, `9pause`, `vmpause`, or `9vm-pause` saves memory and disk state and returns to the host.
- `9vmopen` opens a saved VM or resumes a paused one with the original display mode. Keep the same ISO in the ISO folder for each saved VM.
- `9vmdelete` deletes a saved workspace after confirmation. Inside the guest, `9open` and `9delete` use the VM lists too.
- `9vm`, `9vm gui` and `9vm-gui` report that a VM is already running in this pane, as in Terminal9's Debian guests.
- `9help` lists guest commands. `9clear` and `9private` control the host pane.
