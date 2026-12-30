# Cassa RPM. Build from a release tag:
#   spectool -g -R packaging/fedora/cassa.spec && rpmbuild -bb packaging/fedora/cassa.spec
# libghostty-vt (for the gtkghostty terminal) is a source file here, so the
# build itself needs no network.

%global ghostty_vt 1.0.0
%global ghostty_rel https://github.com/mfat/gtkghostty/releases/download/v0.2.0

Name:           cassa
Version:        %{?version}%{!?version:0.6.2}
Release:        1%{?dist}
Summary:        Manage Docker and Podman containers, locally or over SSH
# GPL: Cassa. LGPL: the bundled gtkghostty widget. MIT: libghostty-vt.
License:        GPL-3.0-or-later AND LGPL-2.1-or-later AND MIT
URL:            https://github.com/mfat/cassa
Source0:        %{url}/archive/refs/tags/v%{version}.tar.gz#/%{name}-%{version}.tar.gz
Source1:        %{ghostty_rel}/libghostty-vt-%{ghostty_vt}-linux-x86_64.tar.gz
Source2:        %{ghostty_rel}/libghostty-vt-%{ghostty_vt}-linux-aarch64.tar.gz
# The gtkghostty widget is compiled in; libghostty-vt exists for these two.
ExclusiveArch:  x86_64 aarch64

BuildRequires:  meson >= 0.59
BuildRequires:  ninja-build
BuildRequires:  gcc
BuildRequires:  python3-devel
BuildRequires:  pkgconfig(gtk4)
BuildRequires:  pkgconfig(gobject-introspection-1.0)
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
# glib-compile-resources, for the bundled icons (cassa.gresource)
BuildRequires:  /usr/bin/glib-compile-resources

# The private widget and libghostty-vt in %%{_libdir}/cassa: nothing else
# may link to them, and nothing should be required because of them.
%global __provides_exclude_from ^%{_libdir}/%{name}/.*$
# The prebuilt libghostty-vt is stripped without a build-id note.
%global _missing_build_ids_terminate_build 0
%global __requires_exclude ^libghostty-vt\\.so.*$
%{!?_metainfodir:%global _metainfodir %{_datadir}/metainfo}

Requires:       python3-gobject
Requires:       gtk4 >= 4.14
Requires:       libadwaita >= 1.6
Requires:       libsecret
# The cairo-1.0 typelib, without which Gtk-4.0 does not import. Fedora ships
# it here and pulls it in only as a weak dependency.
Requires:       gobject-introspection
# GTK opens libGLESv2 at run time and aborts without it.
Requires:       libglvnd-gles
Requires:       openssh-clients
Recommends:     (podman or docker-cli or moby-engine)

%description
Cassa is a native GTK4/Adwaita manager for Docker or Podman, on your machine
or on remote hosts over SSH. Containers grouped by Compose stack, logs, shells
in a built-in terminal, Compose stacks, images with update checks, volumes and
networks. It runs the docker or podman command-line tool you already have.

%prep
%autosetup -n %{name}-%{version}
# Both NOTICE files land in the licence directory: keep them apart.
cp -p subprojects/gtkghostty/NOTICE gtkghostty-NOTICE
cp -p subprojects/gtkghostty/COPYING gtkghostty-COPYING

%build
python3 packaging/libghostty-vt.py --arch %{_arch} --cache %{_sourcedir} \
    --prefix %{_builddir}/ghostty-vt
export PKG_CONFIG_PATH=%{_builddir}/ghostty-vt/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}
%meson -Dgtkghostty=enabled
%meson_build

%install
%meson_install
# The private widget's unversioned link is a development file.
rm -f %{buildroot}%{_libdir}/%{name}/libgtkghostty-1.so

%check
%meson_test

%files
%license LICENSE NOTICE
%license gtkghostty-COPYING gtkghostty-NOTICE
%doc README.md
%{_bindir}/cassa
%{python3_sitelib}/cassa/
%{_libdir}/%{name}/
%{_datadir}/applications/io.github.mfat.Cassa.desktop
%{_metainfodir}/io.github.mfat.Cassa.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/io.github.mfat.Cassa.svg

%changelog
* Thu Dec 31 2026 mFat <mah.fat@gmail.com> - 0.6.2-1
- The .deb now also installs on Ubuntu 24.04 and systems based on it, such as Zorin OS 18 and Linux Mint 22
- There is a package for Fedora 44 too, not only for Fedora 45
- Fedora: the app now also starts when it was installed without the optional packages
- The AppImage for ARM computers starts: every earlier one crashed at once
- The download page now says which file is for which computer: the ARM files do not start on an Intel or AMD PC
- Starting, stopping or restarting a stack now reaches all of its containers when several compose files in one folder make up the stack
- Stacks started with the old `docker-compose` tool can be deployed and edited again: their compose files are now found in the right folder

* Tue Dec 22 2026 mFat <mah.fat@gmail.com> - 0.6.1-1
- The app description now says that Docker or Podman must already be installed
- The Flatpak includes the licences and credits for all of its bundled parts

* Mon Dec 21 2026 mFat <mah.fat@gmail.com> - 0.6.0-1
- Light, dark or follow-system style, picked from the top of the main menu and remembered
- The tab bar no longer shows a lone Cassa icon under the title bar; it appears only when a terminal tab is open

* Mon Dec 21 2026 mFat <mah.fat@gmail.com> - 0.5.0-1
- New Stack: start a Compose stack from a compose file (picked on this computer, or by its path on an SSH host)
- The Containers page's New button also offers a stack from a compose file
- The main tab no longer shows a close button that did nothing (with a terminal tab open)
- The first container no longer shows as selected after a refresh when nothing was clicked
- "Up with options" is now "Deploy with Options", and its window "Deploy Stack"

* Mon Dec 21 2026 Mehdi <mah.fat@gmail.com> - 0.4.0-1
- Main menu with Settings (Ctrl+,) and About Cassa
- Narrow windows: the section tabs move to a row of their own, and below about 960 px a container's details replace the list; the window now fits in 680 px (it needed about 1165)
- Every icon is bundled, so Cassa looks the same on every desktop, and the window shows Cassa's icon even when it isn't installed (AppImage)
- Fixes: the "Healthy" badge icon was missing; names were squashed to "…" with the details panel open; container data such as labels or environment values with "&" or "<" could show garbled; doubled close buttons in Settings and dialogs with Cancel; clearer cleanup menu wording
- Removed "Open in tab" for ports: it only ever opened the browser

* Mon Dec 21 2026 Mehdi <mah.fat@gmail.com> - 0.3.2-1
- Releases include a Flatpak bundle (x86_64 and aarch64)

* Mon Dec 21 2026 Mehdi <mah.fat@gmail.com> - 0.3.1-1
- New app icon: a blue crate
- Releases no longer include debug-symbol packages, and the AUR package updates itself

* Mon Dec 21 2026 Mehdi <mah.fat@gmail.com> - 0.3.0-1
- SSH hosts can log in with a password: Cassa asks once per session and can remember it in the system keyring
- Packages: .deb, .rpm, Arch (AUR) PKGBUILD and AppImage, built by the release workflow
- The Flatpak builds on GNOME 51

* Sun Dec 20 2026 Mehdi <mah.fat@gmail.com> - 0.2.0-1
- Renamed to Cassa, with a redesigned interface and remote SSH hosts
