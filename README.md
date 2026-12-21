# Cassa



A Docker/Podman manager for the GNOME desktop — GTK4 + libadwaita.
Point it at the Docker (or Podman) daemon on your machine and manage containers,
images, volumes, networks, and Compose projects from a clean native UI.

> Grew out of the Docker Console feature in
> [sshpilot](https://github.com/mfat/sshpilot). Also manages **remote hosts over
> SSH** — see *Remote hosts* below.

<img width="1331" height="818" alt="Cassa" src="https://github.com/user-attachments/assets/b23304e3-eaa4-4f69-b79e-cf72c1a35599" />

## Features

- **Containers** — a table grouped by Compose stack (collapsible, with a stack
  filter) and a status filter (All / Running / Problems / Stopped); health and
  exit-code badges, published ports as clickable links, live CPU/memory bars.
  Start/stop/restart/pause/kill/remove, multi-select for bulk actions, and a
  **side panel** with details, logs and stats for the selected container.
  **Create** containers (image, ports, volumes, env, network, `-i`/`-t`, user,
  memory/CPU limits), open a **shell**, manage a container's networks.
  Toolbox and Distrobox containers are labelled and entered with their own tool.
- **Logs** — per-container or whole-stack, with follow, search, errors-only,
  timestamps, copy and save; very long lines are cut.
- **Stacks (Compose)** — start a **new stack** from a compose file, up
  (split button with “Deploy with Options”), redeploy,
  start/stop/restart, per-service breakdown, view and **edit** the compose
  files (passwords are kept out of saved files), tear down.
- **Images** — a table with “Used by” counts, In use / Unused / **Updates**
  filters (checks registries for newer images), pull, history, remove, prune.
- **Volumes / Networks** — tables with in-use filters, inspect and remove; a
  read-only volume file browser; connect containers to networks.
- Disk-usage summary, pausable auto-refresh with a configurable interval,
  optional `sudo` (asks for the password once and answers later prompts for
  you), docker/podman runtime override, and a per-host `DOCKER_HOST` setting
  (a rootless daemon's socket is found automatically).

Interactive/streamed commands (`exec -it`, `logs -f`, `pull`, `compose up`)
open in a terminal tab. The terminal is
[gtkghostty](https://github.com/mfat/gtkghostty) (Ghostty's terminal core, as
in SSH Pilot), vendored in `subprojects/gtkghostty`; where it isn't built,
Vte is used instead.

The UI is kept in step with the Docker Console in
[sshpilot](https://github.com/mfat/sshpilot): `page.py`, `client.py`,
`dialogs.py`, `widgets.py`, `registry.py` and the `tab_*.py` modules are copied
from it almost verbatim. The few sshpilot helpers they use come from
`compat.py`, and `context.py` stands in for sshpilot's plugin context.

## Requirements

System packages (GObject-introspection libraries — not installable via pip):

- GTK 4, libadwaita ≥ 1.6, PyGObject (`python3-gi`)
- For terminal tabs, either gtkghostty (built by meson when
  [libghostty-vt](https://lib.ghostty.org/vt/) ≥ 1.0 is installed; `run.py`
  also picks up a local build) or Vte 3.91
- A working `docker` or `podman` CLI on your machine

Debian/Ubuntu:

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-vte-3.91
```

## Run

```sh
./run.py
# or
python3 -m cassa
# or, after `pip install .`:
cassa
```

If your user isn't in the `docker` group, turn on **sudo** in the host menu. If
sudo needs a password, the app asks for it once, checks it, and feeds it to
`sudo` itself (never on a command line).


## Install

Every release on GitHub carries ready-made packages (x86_64 and aarch64):

- **Debian 13 / Ubuntu 25.04 and newer** — `cassa_<version>_amd64.deb`
  (`sudo apt install ./cassa_*.deb`)
- **Fedora** — `cassa-<version>-1.<dist>.x86_64.rpm` (`sudo dnf install ./cassa-*.rpm`)
- **Arch Linux** — the `PKGBUILD` (for the AUR) and a built `.pkg.tar.zst`
- **Any distribution** — `cassa-<version>-linux-x86_64.AppImage`: make it
  executable and run it. It carries GTK and libadwaita itself, and updates
  through AppImageUpdate or Gear Lever.
- **Flatpak** — `cassa-<version>-x86_64.flatpak`:
  `flatpak install --user ./cassa-*-x86_64.flatpak` (the GNOME runtime comes
  from Flathub). Building it yourself: [packaging/flatpak](packaging/flatpak/README.md).

Every package includes the gtkghostty terminal. In all of them Cassa drives
the docker, podman and ssh installed on your system.

From a checkout, with meson (installs the app-menu entry and icon too):

```sh
meson setup builddir --prefix=/usr/local
meson install -C builddir
```

If libghostty-vt is installed (found through pkg-config), this also builds
the gtkghostty terminal into `<libdir>/cassa`, with a private copy of
libghostty-vt; `packaging/libghostty-vt.py --prefix DIR` installs a prebuilt
one to point `PKG_CONFIG_PATH` at. `-Dgtkghostty=disabled` skips it (terminal
tabs then use Vte); `-Dbundle_libghostty_vt=false` leaves out the copy where
the system provides the library.

### Icons

Cassa bundles every icon it draws (`cassa/resources/icons`, compiled into
`cassa.gresource` by meson or `run.py`), named `cassa-…` so no desktop icon
theme replaces them. To use a new icon, name it `"cassa-<adwaita-name>"` in
the code and run `scripts/update-icons.py`: it copies the icon from Adwaita
and updates the resource list. The tests fail while the two are out of step.

## Releasing

1. Add the changes under **Unreleased** in `CHANGELOG.md`.
2. `scripts/bump-version.py X.Y.Z` — updates the version everywhere and copies
   the notes into the metainfo, `debian/changelog` and the RPM spec.
3. Commit, `git tag -a vX.Y.Z -m "Cassa X.Y.Z"`, and push the commit and tag.

The release workflow (`.github/workflows/release.yml`) then runs the tests,
builds the .deb, .rpm and AppImage for both architectures and the Arch package
from the tag, publishes the GitHub release with all of them, and pushes the
new `PKGBUILD` and `.SRCINFO` to the [AUR package](https://aur.archlinux.org/packages/cassa).
The AUR push uses the `AUR_SSH_PRIVATE_KEY` repository secret, a key used for
nothing else whose public half is in the AUR account; without the secret the
release still happens and the step only warns. The packaging
files are `debian/`, `packaging/fedora/cassa.spec`, `packaging/arch/PKGBUILD`
and `packaging/appimage/`.

## Remote hosts (SSH)

Open the host menu (top left, where it says **Local**) and choose
**Add host…**. Give it a name, the address, and optionally a user and port,
choose how to **log in**, then press **Connect**. The host is saved and
appears in the menu next to Local, with buttons to edit or remove it. The
app opens on whichever host you used last.

Two ways to log in:

- **SSH key or agent** — the host accepts your key (optionally a specific
  key file) without asking for a password.
- **Password** — Cassa asks for the password when it connects. Tick
  **Remember password** to keep it in your system keyring; a remembered
  password that stops working is forgotten and you are asked again. If the
  connection drops, **Refresh** logs in again.

The host needs `docker` or `podman` installed. If your user isn't in the
`docker` group there, turn on sudo in the host menu as you would locally.

The app uses your system `ssh` and keeps one shared connection per host, so
refreshes stay fast; with a password host that connection is the only one
that logs in, and Cassa closes it when it quits. The password reaches `ssh`
through a private one-time pipe (never a command line or environment
variable). A host's key is remembered the first time you connect; a key
that later changes is refused. Opening a container's web port on a remote
host goes through an SSH port forward.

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
