# Cassa

A native GNOME app for managing Docker and Podman containers, on your own
machine or on remote hosts over SSH. It grew out of the Docker Console in
[SSH Pilot](https://github.com/mfat/sshpilot).

<img width="1331" height="818" alt="Cassa" src="https://github.com/user-attachments/assets/b23304e3-eaa4-4f69-b79e-cf72c1a35599" />

## Features

- **Containers:** start, stop and remove containers, with live CPU, memory
  and health. Open a shell or create a new one.
- **Stacks:** deploy a stack from a compose file, start, stop, redeploy or
  tear it down, and edit its compose file in place.
- **Logs:** live logs for one container or a whole stack, with search and an
  errors-only view.
- **Images, volumes and networks:** see what's in use, clean up what isn't,
  check images for updates and browse volume files.
- **Local or remote:** Docker or Podman on your machine, or on any host over
  SSH (with a key or a password).
- **Built for GNOME:** a native GTK 4 and libadwaita app, in light or dark
  style to match your desktop.

## Install

Every [release](https://github.com/mfat/cassa/releases) has ready-made
packages for x86_64 and aarch64:

- **AppImage** (any distribution): make it executable and run it.
- **Flatpak:** `flatpak install --user ./cassa-*.flatpak` (the GNOME runtime
  comes from Flathub).
- **Debian 13 / Ubuntu 25.04 and newer:** `sudo apt install ./cassa_*.deb`
- **Fedora:** `sudo dnf install ./cassa-*.rpm`
- **Arch Linux:** the [AUR package](https://aur.archlinux.org/packages/cassa).

Cassa uses the `docker` or `podman` and `ssh` already on your system. If your
user isn't in the `docker` group, turn on **Run with sudo** in the host
options (the gear next to the host name): Cassa asks for the password once.

To run it from a checkout or build it yourself, see
[CONTRIBUTING.md](CONTRIBUTING.md).

## Remote hosts

Click the host name (top left, **Local** at first) and choose **Add host…**.
Enter a name and the address, then pick how to log in:

- **SSH key or agent:** no password needed.
- **Password:** Cassa asks when it connects, and can remember it in your
  system keyring.

The remote host needs `docker` or `podman`; nothing else is installed there.

## License

GPL-3.0-or-later.

## AI disclosure

The app was developed with Claude Code as a coding assistant. Involvement by area:

Design (architecture, system design): Pair
Implementation (production code): Generated
Testing (tests, test plans, QA): Pair. Tests are largely generated; QA is done on real devices.
Documentation (docs, changelogs, this post): Pair
Review (code review): AI
Deployment (CI/CD): Pair
