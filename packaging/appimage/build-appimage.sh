#!/usr/bin/env bash
# Build a self-contained Cassa AppImage.
#
#   packaging/appimage/build-appimage.sh [VERSION] [OUTDIR]
#
# VERSION defaults to cassa/__init__.py::__version__, OUTDIR to dist/.
#
# Adapted from SSH Pilot's packaging/appimage/build-appimage.sh, minus what
# Cassa doesn't use (WebKitGTK, GtkSourceView, Vte, PyPI dependencies). The
# AppImage bundles the GTK 4 stack (GTK, libadwaita, libsecret), their
# typelibs, a CPython interpreter, PyGObject, and the gtkghostty terminal with
# libghostty-vt. Not bundled: anything host-coupled (excludelist), and the
# docker, podman and ssh it drives -- those are the host's, as in every other
# package. glibc is bundled too, but off to the side, for hosts older than the
# build host only (step 8b).
#
# What makes the result relocatable:
#
#   * every bundled ELF gets an $ORIGIN RPATH, so nothing needs
#     LD_LIBRARY_PATH and nothing the app spawns (docker, ssh, sh) inherits
#     our libraries;
#   * the bundled interpreter sits in the usual $prefix/bin + $prefix/lib
#     layout, so it finds usr/lib/python3/dist-packages -- where Meson put the
#     app -- with no PYTHONHOME or PYTHONPATH;
#   * the Meson-generated launcher and build_config.py are rewritten to derive
#     paths from their own location instead of the /usr baked in at install.
#
# Build host: anything with libadwaita >= 1.6, GTK >= 4.14 and the tools
# checked below (the release workflow uses Debian 13). Hosts with an older
# glibc than the build host's run on the bundled copy (step 8b and AppRun).
set -euo pipefail

log() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)

APP_ID=io.github.mfat.Cassa
ARCH=$(uname -m)
PYTHON_BIN=${PYTHON_BIN:-/usr/bin/python3}
BUILD_DIR=${BUILD_DIR:-$ROOT/build/appimage}
APPDIR=$BUILD_DIR/AppDir
OUTDIR=${2:-$ROOT/dist}

VERSION=${1:-}
if [ -z "$VERSION" ]; then
    VERSION=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$ROOT/cassa/__init__.py")
    [ -n "$VERSION" ] || die "no __version__ in cassa/__init__.py"
fi
VERSION=${VERSION#v}

[ -x "$PYTHON_BIN" ] || die "no Python interpreter at $PYTHON_BIN (set PYTHON_BIN)"
for tool in meson ninja patchelf readelf glib-compile-schemas glib-compile-resources ldconfig ldd; do
    command -v "$tool" >/dev/null || die "$tool is required but not installed"
done

PY_VER=$("$PYTHON_BIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
PY_REAL=$("$PYTHON_BIN" -c 'import os, sys; print(os.path.realpath(sys.executable))')
PY_STDLIB=$("$PYTHON_BIN" -c 'import sysconfig; print(sysconfig.get_paths()["stdlib"])')

log "Building Cassa $VERSION AppImage for $ARCH (python $PY_VER from $PY_REAL)"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR" "$OUTDIR"

# --------------------------------------------------------------------------
# 1. Install the app the way every package does, with the gtkghostty terminal
#    built against the prebuilt libghostty-vt.
# --------------------------------------------------------------------------
log "Installing with Meson"
GHOSTTY_VT=$BUILD_DIR/ghostty-vt
"$PYTHON_BIN" "$ROOT/packaging/libghostty-vt.py" --arch "$ARCH" --prefix "$GHOSTTY_VT"
# Prepend PYTHON_BIN's directory so python.find_installation() cannot pick a
# different interpreter than the one being bundled.
PATH="$(dirname "$PY_REAL"):$PATH" \
PKG_CONFIG_PATH="$GHOSTTY_VT/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}" \
    meson setup "$BUILD_DIR/meson" "$ROOT" --prefix=/usr --libdir=lib \
    --buildtype=release -Dgtkghostty=enabled
meson install -C "$BUILD_DIR/meson" --destdir "$APPDIR"
rm -f "$APPDIR/usr/lib/cassa/libgtkghostty-1.so"

MODULEDIR=$(dirname "$(find "$APPDIR/usr" -type d -path '*-packages/cassa' -print -quit)")
[ -d "$MODULEDIR/cassa" ] || die "Meson did not install the Python package under $APPDIR/usr"
echo "package installed into ${MODULEDIR#"$APPDIR"}"

LIBDIR="$APPDIR/usr/lib"
PRIVATE_LIBDIR="$LIBDIR/cassa"
[ -f "$PRIVATE_LIBDIR/libgtkghostty-1.so.0" ] || die "the gtkghostty widget was not built"
TYPELIBDIR="$LIBDIR/girepository-1.0"
PIXBUF_DIR="$LIBDIR/gdk-pixbuf-2.0/2.10.0"
mkdir -p "$TYPELIBDIR" "$PIXBUF_DIR/loaders" "$LIBDIR/gio/modules"

# --------------------------------------------------------------------------
# 2. The interpreter and its standard library.
# --------------------------------------------------------------------------
log "Bundling CPython $PY_VER"
install -Dm755 "$PY_REAL" "$APPDIR/usr/bin/python$PY_VER"
ln -sf "python$PY_VER" "$APPDIR/usr/bin/python3"
cp -a "$PY_STDLIB" "$LIBDIR/"
STDLIB_COPY="$LIBDIR/$(basename "$PY_STDLIB")"
rm -rf "$STDLIB_COPY/test" "$STDLIB_COPY/idlelib" "$STDLIB_COPY/tkinter" \
       "$STDLIB_COPY/turtledemo" "$STDLIB_COPY/ensurepip" "$STDLIB_COPY/lib2to3" \
       "$STDLIB_COPY"/config-* "$STDLIB_COPY/site-packages" "$STDLIB_COPY/dist-packages"
find "$STDLIB_COPY" -name __pycache__ -type d -prune -exec rm -rf {} +

# --------------------------------------------------------------------------
# 3. PyGObject and pycairo, from the distribution (C extensions against the
#    system GObject stack). Cassa needs nothing from PyPI.
# --------------------------------------------------------------------------
log "Bundling PyGObject and pycairo"
for pkg in gi cairo; do
    pkg_dir=$("$PYTHON_BIN" -c "import $pkg, os; print(os.path.dirname($pkg.__file__))" 2>/dev/null) \
        || die "$PYTHON_BIN cannot import $pkg (install python3-gi python3-gi-cairo)"
    cp -a "$pkg_dir" "$MODULEDIR/"
done
find "$MODULEDIR/gi" "$MODULEDIR/cairo" -name __pycache__ -type d -prune -exec rm -rf {} +

# --------------------------------------------------------------------------
# 4. Make the Meson install relocatable.
# --------------------------------------------------------------------------
log "Rewriting the launcher and build_config for a relocatable prefix"
"$PYTHON_BIN" - "$APPDIR" "$MODULEDIR" "$PRIVATE_LIBDIR" <<'PY'
"""Meson wrote /usr paths into bin/cassa and build_config.py; inside an
AppImage those name the *host's* install. Derive them from the files' own
location instead."""
import os
import stat
import sys

appdir, moduledir, private_libdir = sys.argv[1:4]
bindir = os.path.join(appdir, "usr", "bin")
package_dir = os.path.join(moduledir, "cassa")

with open(os.path.join(package_dir, "build_config.py"), "w", encoding="utf-8") as handle:
    handle.write(
        '"""Build-time paths, resolved relative to this file (AppImage build)."""\n\n'
        "import os\n\n"
        "GTKGHOSTTY_LIBDIR = os.path.normpath(\n"
        "    os.path.join(os.path.dirname(os.path.abspath(__file__)), %r)\n"
        ")\n" % os.path.relpath(private_libdir, package_dir))

launcher = os.path.join(bindir, "cassa")
with open(launcher, "w", encoding="utf-8") as handle:
    handle.write('''#!/usr/bin/env python3
"""Relocatable Cassa launcher (AppImage build)."""
import os
import sys

_moduledir = os.path.normpath(
    os.path.join(os.path.dirname(os.path.realpath(__file__)), %r)
)
if _moduledir not in sys.path:
    sys.path.insert(0, _moduledir)

from cassa.app import main

sys.exit(main())
''' % os.path.relpath(moduledir, bindir))
os.chmod(launcher, os.stat(launcher).st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
PY

# --------------------------------------------------------------------------
# 5. GObject introspection typelibs, and the libraries they name.
# --------------------------------------------------------------------------
log "Bundling typelibs"
"$PYTHON_BIN" - > "$BUILD_DIR/typelibs.txt" <<'PY'
import sys

import gi

try:
    gi.require_version("GIRepository", "3.0")
except ValueError:
    gi.require_version("GIRepository", "2.0")
from gi.repository import GIRepository

WANTED = [
    ("Gtk", "4.0"), ("Gdk", "4.0"), ("Gsk", "4.0"), ("Adw", "1"),
    ("Secret", "1"), ("Gio", "2.0"), ("GLib", "2.0"), ("GLibUnix", "2.0"),
    ("GObject", "2.0"), ("GdkPixbuf", "2.0"), ("Pango", "1.0"),
    ("PangoCairo", "1.0"), ("PangoFT2", "1.0"), ("cairo", "1.0"),
    ("Graphene", "1.0"), ("GIRepository", gi.get_required_version("GIRepository")),
]


def lookup(namespace, version):
    if gi.get_required_version("GIRepository") == "3.0":
        repo = GIRepository.Repository.new()
        repo.require(namespace, version, 0)
        libraries = repo.get_shared_libraries(namespace)
    else:
        repo = GIRepository.Repository.get_default()
        repo.require(namespace, version, 0)
        libraries = (repo.get_shared_library(namespace) or "").split(",")
    return (repo.get_typelib_path(namespace),
            [lib for lib in libraries if lib],
            repo.get_immediate_dependencies(namespace))


seen = set()
queue = list(WANTED)
while queue:
    namespace, version = queue.pop(0)
    if namespace in seen:
        continue
    seen.add(namespace)
    try:
        typelib, libraries, dependencies = lookup(namespace, version)
    except Exception as exc:
        print("SKIP\t%s-%s\t%s" % (namespace, version, exc), file=sys.stderr)
        continue
    print("%s\t%s" % (typelib, ",".join(libraries)))
    for dep in dependencies:
        dep_ns, _, dep_ver = dep.partition("-")
        queue.append((dep_ns, dep_ver))
PY

typelib_libs=()
while IFS=$'\t' read -r typelib shared; do
    [ -n "$typelib" ] || continue
    install -Dm644 "$typelib" "$TYPELIBDIR/$(basename "$typelib")"
    IFS=',' read -ra sonames <<<"$shared"
    for soname in "${sonames[@]}"; do
        [ -n "$soname" ] && typelib_libs+=("$soname")
    done
done < "$BUILD_DIR/typelibs.txt"
[ "${#typelib_libs[@]}" -gt 0 ] || die "no typelibs were resolved"

# --------------------------------------------------------------------------
# 6. Loadable modules GTK/GLib open by path rather than by DT_NEEDED.
# --------------------------------------------------------------------------
LDCONFIG_CACHE=$(ldconfig -p)
resolve_soname() {
    awk -v name="$1" '$1 == name { print $NF; exit }' <<<"$LDCONFIG_CACHE"
}
SYS_LIBDIR=$(dirname "$(resolve_soname libglib-2.0.so.0)")
[ -d "$SYS_LIBDIR" ] || die "could not locate the system library directory"

log "Bundling gdk-pixbuf loaders and GIO modules"
# The SVG loader (librsvg) draws Cassa's icons, and the .DirIcon below.
ls "$SYS_LIBDIR"/gdk-pixbuf-2.0/2.10.0/loaders/*svg* >/dev/null 2>&1 \
    || die "no SVG gdk-pixbuf loader (install librsvg2-common)"
cp -a "$SYS_LIBDIR/gdk-pixbuf-2.0/2.10.0/loaders/." "$PIXBUF_DIR/loaders/"
for module in "$SYS_LIBDIR"/gio/modules/*.so; do
    [ -e "$module" ] && cp -a "$module" "$LIBDIR/gio/modules/"
done

# --------------------------------------------------------------------------
# 7. Shared libraries: the transitive closure of everything bundled so far,
#    minus what has to come from the host.
# --------------------------------------------------------------------------
log "Collecting shared libraries"
declare -A EXCLUDED=()
while read -r entry; do
    entry=${entry%%#*}
    entry=$(printf '%s' "$entry" | tr -d '[:space:]')
    [ -n "$entry" ] && EXCLUDED[$entry]=1
done < "$SCRIPT_DIR/excludelist"

declare -A COLLECTED=()
# Already in the private directory: never copy a second libghostty-vt.
for private in "$PRIVATE_LIBDIR"/*.so.*; do
    COLLECTED[$(basename "$private")]=1
done
queue=("$APPDIR/usr/bin/python$PY_VER" "$PRIVATE_LIBDIR"/*.so.*)
while IFS= read -r -d '' elf; do
    queue+=("$elf")
done < <(find "$MODULEDIR" "$STDLIB_COPY/lib-dynload" "$PIXBUF_DIR/loaders" \
              "$LIBDIR/gio/modules" -name '*.so' -print0 2>/dev/null)
for soname in "${typelib_libs[@]}"; do
    [ -n "${EXCLUDED[$soname]:-}" ] && continue
    [ -n "${COLLECTED[$soname]:-}" ] && continue
    path=$(resolve_soname "$soname")
    [ -n "$path" ] || die "typelib names $soname but ldconfig cannot find it"
    COLLECTED[$soname]=1
    install -Dm644 "$(readlink -f "$path")" "$LIBDIR/$soname"
    queue+=("$LIBDIR/$soname")
done

while [ "${#queue[@]}" -gt 0 ]; do
    current=${queue[0]}
    queue=("${queue[@]:1}")
    while read -r name arrow path _; do
        [ "$arrow" = "=>" ] || continue
        case "$path" in /*) ;; *) continue ;; esac
        [ -n "${EXCLUDED[$name]:-}" ] && continue
        [ -n "${COLLECTED[$name]:-}" ] && continue
        COLLECTED[$name]=1
        install -Dm644 "$(readlink -f "$path")" "$LIBDIR/$name"
        queue+=("$LIBDIR/$name")
    done < <(LD_LIBRARY_PATH="$PRIVATE_LIBDIR" ldd "$current" 2>/dev/null || true)
done
echo "bundled ${#COLLECTED[@]} shared libraries"

# --------------------------------------------------------------------------
# 8. RPATHs: AppRun sets no LD_LIBRARY_PATH, so docker, ssh and the shells
#    the app starts run against the host's libraries.
# --------------------------------------------------------------------------
log "Setting \$ORIGIN RPATHs"
# Where the code expects its data: every PROGBITS section and its address.
data_addresses() {
    readelf -SW "$1" | sed 's/^ *\[ *[0-9]*\] *//' |
        awk '$2 == "PROGBITS" && $1 != ".interp" { print $1, $3 }' | sort
}
# patchelf makes room for a longer path by moving the first sections of the
# file. In the aarch64 GTK and libadwaita those are .gresource.*, which the
# code then looks for in the old place: every built-in template is missing and
# the app aborts. Such a library is left as it was; without a RUNPATH of its
# own, the loader finds its dependencies through the interpreter's DT_RPATH
# (--force-rpath below), which libraries inherit, unlike a RUNPATH.
set_rpath() {
    local elf=$1 rel
    rel=$(realpath --relative-to="$(dirname "$elf")" "$LIBDIR")
    cp -p "$elf" "$BUILD_DIR/unpatched"
    if [ "$rel" = "." ]; then
        patchelf --set-rpath '$ORIGIN' "$elf" 2>/dev/null || true
    else
        patchelf --set-rpath "\$ORIGIN/$rel" "$elf" 2>/dev/null || true
    fi
    if [ "$(data_addresses "$elf")" != "$(data_addresses "$BUILD_DIR/unpatched")" ]; then
        cp -p "$BUILD_DIR/unpatched" "$elf"
        [ -z "$(patchelf --print-rpath "$elf")" ] ||
            die "$(basename "$elf") has its own library path and patchelf breaks it"
        echo "left unpatched: $(basename "$elf")"
    fi
}
PYTHON_ELF="$APPDIR/usr/bin/python$PY_VER"
before=$(data_addresses "$PYTHON_ELF")
patchelf --force-rpath --set-rpath '$ORIGIN/../lib' "$PYTHON_ELF"
[ "$before" = "$(data_addresses "$PYTHON_ELF")" ] || die "patchelf broke $PYTHON_ELF"
while IFS= read -r -d '' elf; do
    set_rpath "$elf"
done < <(find "$LIBDIR" "$MODULEDIR" \( -name '*.so' -o -name '*.so.*' \) \
              -not -path "$PRIVATE_LIBDIR/*" -print0 2>/dev/null | sort -zu)
# The widget finds libghostty-vt beside it, and GTK one level up.
for elf in "$PRIVATE_LIBDIR"/*.so.*; do
    patchelf --set-rpath '$ORIGIN:$ORIGIN/..' "$elf"
done

# --------------------------------------------------------------------------
# 8b. The C library, for hosts older than this build host. Done after the
#     RPATH pass on purpose: patchelf must never touch the loader or libc.
#     Reached only through the bundled loader's --library-path (AppRun picks
#     it on older hosts), never an RPATH: a bundled libc.so.6 found by the
#     host's loader would be a mixed glibc.
# --------------------------------------------------------------------------
log "Bundling the C library for hosts older than the build host"
LIBC_DIR=$LIBDIR/libc
mkdir -p "$LIBC_DIR"
LOADER=$(patchelf --print-interpreter "$APPDIR/usr/bin/python$PY_VER")
LOADER_NAME=$(basename "$LOADER")
install -Dm755 "$(readlink -f "$LOADER")" "$LIBC_DIR/$LOADER_NAME"
for soname in libc.so.6 libm.so.6 libmvec.so.1 libpthread.so.0 libdl.so.2 \
              librt.so.1 libresolv.so.2 libutil.so.1 libanl.so.1 \
              libnss_files.so.2 libnss_dns.so.2 \
              libstdc++.so.6 libgcc_s.so.1 \
              libharfbuzz.so.0; do
    path=$(resolve_soname "$soname")
    if [ -z "$path" ]; then
        [ "$soname" != libc.so.6 ] || die "ldconfig cannot find libc.so.6"
        continue
    fi
    install -Dm644 "$(readlink -f "$path")" "$LIBC_DIR/$soname"
done
LIBC_VERSION=$(getconf GNU_LIBC_VERSION | awk '{ print $2 }')
[ -n "$LIBC_VERSION" ] || die "getconf cannot report the glibc version"
printf '%s\n' "$LIBC_VERSION" > "$LIBC_DIR/VERSION"
echo "bundled glibc $LIBC_VERSION ($LOADER_NAME)"

# --argv0 keeps the wrapper in argv[0]: Python reports it as sys.executable.
cat > "$APPDIR/usr/bin/python3-bundled-libc" <<EOF
#!/bin/sh
# Runs the bundled Python on the C library in usr/lib/libc. AppRun picks this
# only on hosts whose glibc is older than $LIBC_VERSION.
here=\$(dirname "\$0")
exec "\$here/../lib/libc/$LOADER_NAME" --library-path "\$here/../lib/libc" \\
    --argv0 "\$0" "\$here/python$PY_VER" "\$@"
EOF
chmod 755 "$APPDIR/usr/bin/python3-bundled-libc"

# --------------------------------------------------------------------------
# 9. Data GTK looks up by path: schemas, icon themes, pixbuf loader cache.
# --------------------------------------------------------------------------
log "Bundling GSettings schemas and icon themes"
mkdir -p "$APPDIR/usr/share/glib-2.0/schemas"
cp -a /usr/share/glib-2.0/schemas/*.xml "$APPDIR/usr/share/glib-2.0/schemas/" 2>/dev/null || true
glib-compile-schemas "$APPDIR/usr/share/glib-2.0/schemas" >/dev/null

mkdir -p "$APPDIR/usr/share/icons"
[ -d /usr/share/icons/Adwaita ] || die "adwaita-icon-theme is not installed"
cp -a /usr/share/icons/Adwaita "$APPDIR/usr/share/icons/"
install -Dm644 /usr/share/icons/hicolor/index.theme \
    "$APPDIR/usr/share/icons/hicolor/index.theme"

QUERY_LOADERS=$SYS_LIBDIR/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders
[ -x "$QUERY_LOADERS" ] || QUERY_LOADERS=$(command -v gdk-pixbuf-query-loaders || true)
[ -x "$QUERY_LOADERS" ] || die "gdk-pixbuf-query-loaders not found"
"$QUERY_LOADERS" "$PIXBUF_DIR/loaders/"*.so > "$PIXBUF_DIR/loaders.cache.in"
sed -i "s|$APPDIR|@APPDIR@|g" "$PIXBUF_DIR/loaders.cache.in"

# --------------------------------------------------------------------------
# 10. AppDir metadata.
# --------------------------------------------------------------------------
log "Assembling AppDir metadata"
install -Dm755 "$SCRIPT_DIR/AppRun" "$APPDIR/AppRun"
install -Dm644 "$APPDIR/usr/share/applications/$APP_ID.desktop" "$APPDIR/$APP_ID.desktop"
install -Dm644 "$APPDIR/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg" "$APPDIR/$APP_ID.svg"
# .DirIcon must be a PNG (appimagetool will refuse an SVG one).
"$PYTHON_BIN" - "$APPDIR/$APP_ID.svg" "$APPDIR/.DirIcon" <<'PY'
import sys

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 256, 256, True).savev(
    sys.argv[2], "png", [], [])
PY
# appimagetool looks for the AppStream file under its older name.
ln -sf "$APP_ID.metainfo.xml" "$APPDIR/usr/share/metainfo/$APP_ID.appdata.xml"

# --------------------------------------------------------------------------
# 11. Smoke-test the bundle on both C libraries, under AppRun's environment
#     (AppRun minus its exec line), with none of the build host's leaking in.
# --------------------------------------------------------------------------
grep -v '^exec ' "$APPDIR/AppRun" > "$BUILD_DIR/apprun-env.sh"
smoke_test() {
    log "Smoke test on the $1 C library"
    env -i \
        HOME="${HOME:-/tmp}" \
        PATH=/usr/bin:/bin \
        APPDIR="$APPDIR" \
        CASSA_APPIMAGE_LIBC="$1" \
        ${DISPLAY:+DISPLAY="$DISPLAY"} \
        ${XAUTHORITY:+XAUTHORITY="$XAUTHORITY"} \
        ${WAYLAND_DISPLAY:+WAYLAND_DISPLAY="$WAYLAND_DISPLAY"} \
        ${XDG_RUNTIME_DIR:+XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR"} \
        bash -c '. "$1"; shift; cd /; exec "$CASSA_PYTHON" "$@"' _ "$BUILD_DIR/apprun-env.sh" \
        - "$APPDIR" < "$SCRIPT_DIR/smoke-test.py"
}
smoke_test host
smoke_test bundled

# --------------------------------------------------------------------------
# 12. Pack it.
# --------------------------------------------------------------------------
log "Building the AppImage"
# Not whatever appimagetool is on PATH: an old AppImageKit build embeds a
# runtime needing libfuse2, which current distros don't install. The current
# AppImage/appimagetool (libfuse3 runtime) unless APPIMAGETOOL names one.
APPIMAGETOOL=${APPIMAGETOOL:-}
if [ -z "$APPIMAGETOOL" ] || [ ! -x "$APPIMAGETOOL" ]; then
    APPIMAGETOOL=$BUILD_DIR/appimagetool
    curl -fsSL -o "$APPIMAGETOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
    chmod +x "$APPIMAGETOOL"
fi

OUTDIR=$(realpath "$OUTDIR")
APPIMAGETOOL=$(realpath "$APPIMAGETOOL")
APPDIR=$(realpath "$APPDIR")
OUTPUT="$OUTDIR/cassa-$VERSION-linux-$ARCH.AppImage"

# Update information: AppImageUpdate, Gear Lever and similar find newer
# releases through it (latest GitHub release and its .zsync, which
# appimagetool writes when zsyncmake is installed). The glob must match
# OUTPUT. CASSA_APPIMAGE_UPDATE_INFO="" builds an image without it.
UPDATE_INFO=${CASSA_APPIMAGE_UPDATE_INFO-"gh-releases-zsync|mfat|cassa|latest|cassa-*-linux-$ARCH.AppImage.zsync"}
UPDATE_ARGS=()
if [ -n "$UPDATE_INFO" ]; then
    UPDATE_ARGS=(--updateinformation "$UPDATE_INFO")
fi

# Runners have no FUSE; extracting the tool is the supported way around it.
(
    cd "$OUTDIR"
    APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$APPIMAGETOOL" "${UPDATE_ARGS[@]}" "$APPDIR" "$OUTPUT"
)

log "Built $OUTPUT ($(du -h "$OUTPUT" | cut -f1))"
