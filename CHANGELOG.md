# Changelog

All notable changes to Cassa. `scripts/bump-version.py` turns the
**Unreleased** section into a release and copies its notes into the
AppStream metainfo, `debian/changelog` and the RPM spec.

## [Unreleased]

## [0.6.2] - 2026-12-31

- The .deb now also installs on Ubuntu 24.04 and systems based on it, such as
  Zorin OS 18 and Linux Mint 22
- There is a package for Fedora 44 too, not only for Fedora 45
- Fedora: the app now also starts when it was installed without the optional
  packages
- The AppImage for ARM computers starts: every earlier one crashed at once
- The download page now says which file is for which computer: the ARM files
  do not start on an Intel or AMD PC
- Starting, stopping or restarting a stack now reaches all of its containers
  when several compose files in one folder make up the stack
- Stacks started with the old `docker-compose` tool can be deployed and edited
  again: their compose files are now found in the right folder

## [0.6.1] - 2026-12-22

- The app description now says that Docker or Podman must already be installed
- The Flatpak includes the licences and credits for all of its bundled parts

## [0.6.0] - 2026-12-21

- Light, dark or follow-system style, picked from the top of the main menu
  and remembered
- The tab bar no longer shows a lone Cassa icon under the title bar; it
  appears only when a terminal tab is open

## [0.5.0] - 2026-12-21

- New Stack: start a Compose stack from a compose file (picked on this
  computer, or by its path on an SSH host)
- The Containers page's New button also offers a stack from a compose file
- The main tab no longer shows a close button that did nothing (with a
  terminal tab open)
- The first container no longer shows as selected after a refresh when
  nothing was clicked
- "Up with options" is now "Deploy with Options", and its window "Deploy
  Stack"

## [0.4.0] - 2026-12-21

- Main menu with Settings (Ctrl+,) and About Cassa
- Narrow windows: the section tabs move to a row of their own, and below
  about 960 px a container's details replace the list; the window now fits
  in 680 px (it needed about 1165)
- Every icon is bundled, so Cassa looks the same on every desktop, and the
  window shows Cassa's icon even when it isn't installed (AppImage)
- Fixes: the "Healthy" badge icon was missing; names were squashed to "…"
  with the details panel open; container data such as labels or
  environment values with "&" or "<" could show garbled; doubled close
  buttons in Settings and dialogs with Cancel; clearer cleanup menu wording
- Removed "Open in tab" for ports: it only ever opened the browser

## [0.3.2] - 2026-12-21

- Releases include a Flatpak bundle (x86_64 and aarch64)

## [0.3.1] - 2026-12-21

- New app icon: a blue crate
- Releases no longer include debug-symbol packages, and the AUR package
  updates itself

## [0.3.0] - 2026-12-21

- SSH hosts can log in with a password: Cassa asks once per session and can
  remember it in the system keyring
- Packages: .deb, .rpm, Arch (AUR) PKGBUILD and AppImage, built by the
  release workflow
- The Flatpak builds on GNOME 51

## [0.2.0] - 2026-12-20

- Renamed to Cassa, with a redesigned interface kept in step with SSH Pilot's
  Docker Console
- Containers in a table grouped by Compose stack, with a side panel for
  details, logs and stats
- Logs for whole stacks, image update checks, Compose file editing and a
  volume file browser
- Add SSH hosts from the host menu and manage their containers
- Toolbox and Distrobox containers are recognised
- Terminal tabs use gtkghostty

## [0.1.0] - 2026-06-23

- Initial standalone release: local Docker/Podman management
