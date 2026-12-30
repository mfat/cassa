#!/bin/bash
# Install a built Cassa package on this system and check that it starts, the
# way a user would find it:
#
#   1. the package manager resolves every dependency from the distribution's
#      own repositories, Recommends left out (an AppImage is just run);
#   2. the bundled terminal widget (gtkghostty) loads (.deb and .rpm; the
#      AppImage's own smoke test checks it while building);
#   3. the app opens its window and stays up, under Xvfb and as a plain user.
#
# The release workflow runs it on the oldest and newest systems the README
# names, and publishes nothing until it passes. For a disposable container
# running as root -- it installs packages and adds a user:
#
#   podman run --rm --init -v "$PWD:/src:ro" ubuntu:24.04 \
#       /src/scripts/test-package.sh /src/dist/cassa_*_amd64.deb
set -euo pipefail

[ -e /run/.containerenv ] || [ -e /.dockerenv ] || [ -n "${CI:-}" ] || {
    echo "run this in a disposable container (see the top of the script)" >&2; exit 2; }
PACKAGE=$(readlink -f "${1:?usage: test-package.sh <cassa .deb|.rpm|.AppImage>}")
. /etc/os-release
echo "### $(basename "$PACKAGE") on $PRETTY_NAME"

if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    INSTALL=(apt-get install -y -qq --no-install-recommends)
    TOOLS=(xvfb xauth xdotool util-linux passwd procps)
    apt-get update -qq
else
    # fedora-cisco-openh264 is hosted by Cisco and often unreachable from CI.
    INSTALL=(dnf install -y -q --setopt=install_weak_deps=False
             --disablerepo=fedora-cisco-openh264)
    TOOLS=(xorg-x11-server-Xvfb xorg-x11-xauth xdotool util-linux
           shadow-utils procps-ng)
fi

# --- 1. install ------------------------------------------------------------
case "$PACKAGE" in
*.deb|*.rpm)
    "${INSTALL[@]}" "$PACKAGE"
    COMMAND=(cassa)
    ;;
*.AppImage)
    # What every desktop has, and the image takes from the host (excludelist).
    if command -v apt-get >/dev/null; then
        "${INSTALL[@]}" libegl1 libgl1 libgles2 libgl1-mesa-dri libx11-6 \
            libx11-xcb1 libwayland-client0 libfontconfig1 libfreetype6 \
            libharfbuzz0b libfribidi0 fonts-dejavu-core shared-mime-info \
            libcom-err2
    else
        "${INSTALL[@]}" mesa-libEGL mesa-libGL libglvnd-gles mesa-dri-drivers libX11 \
            libX11-xcb libwayland-client fontconfig freetype harfbuzz fribidi \
            dejavu-sans-fonts shared-mime-info
    fi
    install -m755 "$PACKAGE" /tmp/Cassa.AppImage
    # Containers have no FUSE to mount the image with.
    COMMAND=(env APPIMAGE_EXTRACT_AND_RUN=1 /tmp/Cassa.AppImage)
    ;;
*)
    echo "not a .deb, .rpm or .AppImage: $PACKAGE" >&2
    exit 2
    ;;
esac
"${INSTALL[@]}" "${TOOLS[@]}"

# --- 2. the bundled terminal -----------------------------------------------
if [ "${COMMAND[0]}" = cassa ]; then
    # Recommended: how PyGObject before 3.52 finds the private directory.
    if command -v apt-get >/dev/null; then
        "${INSTALL[@]}" gir1.2-girepository-2.0
    fi
    MODULEDIR=$(find /usr/lib/python3* -path '*-packages/cassa/app.py' -print -quit)
    [ -n "$MODULEDIR" ] || { echo "the cassa package is not installed"; exit 1; }
    PYTHONPATH=${MODULEDIR%/cassa/app.py} python3 -c '
from cassa import terminal
assert terminal.ghostty_module() is not None, "the bundled gtkghostty does not load"
print("terminal widget OK")'
fi

# --- 3. the window ---------------------------------------------------------
id smoke >/dev/null 2>&1 || useradd -m -s /bin/bash smoke
install -d -m 700 -o smoke /tmp/smoke-runtime
# No session bus: the window must not depend on one, and nothing on the
# machine can be started through it.
runuser -u smoke -- env -u WAYLAND_DISPLAY GDK_BACKEND=x11 HOME=/home/smoke \
    XDG_RUNTIME_DIR=/tmp/smoke-runtime DBUS_SESSION_BUS_ADDRESS=disabled: \
    xvfb-run -a -s "-screen 0 1280x800x24" \
    bash "$(dirname "$(readlink -f "$0")")/window-test.sh" "${COMMAND[@]}"
echo "### works on $PRETTY_NAME"
