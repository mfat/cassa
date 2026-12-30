# Contributing to Cassa

## Run from a checkout

Cassa needs these system packages (GObject-introspection libraries, not
installable with pip):

- GTK 4, libadwaita 1.5 or newer, PyGObject (`python3-gi`)
- For terminal tabs, either gtkghostty (see below) or Vte 3.91
- A working `docker` or `podman` CLI

On Debian/Ubuntu:

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-vte-3.91
```

Then:

```sh
./run.py            # or: python3 -m cassa
```

`run.py` compiles the bundled icons (`cassa/cassa.gresource`) when
`glib-compile-resources` is installed, and picks up a local gtkghostty build.

## Build and install with meson

```sh
meson setup builddir --prefix=/usr/local
meson install -C builddir
```

This also installs the desktop entry, the app icon and the metainfo.

Interactive and streamed commands (`exec -it`, `logs -f`, `pull`,
`compose up`) open in a terminal tab. The terminal is
[gtkghostty](https://github.com/mfat/gtkghostty) (Ghostty's terminal core),
vendored in `subprojects/gtkghostty`. If
[libghostty-vt](https://lib.ghostty.org/vt/) 1.0 or newer is installed (found
through pkg-config), meson builds gtkghostty into `<libdir>/cassa` with a
private copy of libghostty-vt; `packaging/libghostty-vt.py --prefix DIR`
installs a prebuilt one to point `PKG_CONFIG_PATH` at. `-Dgtkghostty=disabled`
skips it (terminal tabs then use Vte); `-Dbundle_libghostty_vt=false` leaves
out the private copy where the system provides the library.

The Flatpak: [packaging/flatpak](packaging/flatpak/README.md).

## Code shared with SSH Pilot

The UI is kept in step with the Docker Console in
[SSH Pilot](https://github.com/mfat/sshpilot): `page.py`, `client.py`,
`dialogs.py`, `widgets.py`, `registry.py` and the `tab_*.py` modules are
copied from it almost verbatim. The few SSH Pilot helpers they use come from
`compat.py`, and `context.py` stands in for SSH Pilot's plugin context.

## Remote hosts: how the connection works

Cassa uses the system `ssh` and keeps one shared connection (ControlMaster)
per host, so refreshes stay fast. With a password host that connection is the
only one that logs in, and Cassa closes it when it quits. The password reaches
`ssh` through a private one-time pipe, never a command line or environment
variable. A host's key is remembered the first time you connect; a key that
later changes is refused. Opening a container's web port on a remote host goes
through an SSH port forward.

With sudo on, Cassa checks the sudo password once and answers later sudo
prompts itself; the password never appears on a command line.

## Icons

Cassa bundles every icon it draws (`cassa/resources/icons`, compiled into
`cassa.gresource` by meson or `run.py`), named `cassa-…` so no desktop icon
theme replaces them. To use a new icon, name it `"cassa-<adwaita-name>"` in
the code and run `scripts/update-icons.py`: it copies the icon from Adwaita
and updates the resource list. The tests fail while the two are out of step.

## Tests

```sh
python3 -m pytest -q
```

## Releasing

1. Add the changes under **Unreleased** in `CHANGELOG.md`.
2. `scripts/bump-version.py X.Y.Z` updates the version everywhere and copies
   the notes into the metainfo, `debian/changelog` and the RPM spec.
3. Commit, `git tag -a vX.Y.Z -m "Cassa X.Y.Z"`, and push the commit and tag.

The release workflow (`.github/workflows/release.yml`) then runs the tests,
builds the .deb, .rpm, AppImage and Flatpak for both architectures and the
Arch package from the tag, installs and starts all but the Arch package on the
oldest and newest systems the README names (`scripts/test-package.sh`, and
`scripts/window-test.sh` for the Flatpak), publishes the GitHub
release with all of them, and pushes the new `PKGBUILD` and `.SRCINFO` to the
[AUR package](https://aur.archlinux.org/packages/cassa). The AUR push uses the
`AUR_SSH_PRIVATE_KEY` repository secret, a key used for nothing else whose
public half is in the AUR account; without the secret the release still
happens and the step only warns. The packaging files are `debian/`,
`packaging/fedora/cassa.spec`, `packaging/arch/PKGBUILD`,
`packaging/appimage/` and `packaging/flatpak/`.
