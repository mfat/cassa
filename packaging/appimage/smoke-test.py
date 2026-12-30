"""Check a bundled Cassa under AppRun's environment.

Run by build-appimage.sh against the AppDir: the bundled interpreter reads
this from stdin with the AppDir as argv[1], after sourcing AppRun minus its
exec line, and with CASSA_APPIMAGE_LIBC naming the C library to check.
Exits non-zero with an assertion on the first thing that is wrong.
"""
# ruff: noqa: E402  (imports follow the sys.path set-up below)
import os
import subprocess
import sys

appdir = sys.argv[1]
assert sys.executable.startswith(appdir), sys.executable
# As the launcher does: the bundled package first, never a checkout nearby.
sys.path = [p for p in sys.path if p not in ("", os.getcwd())]
for root, dirs, _files in os.walk(os.path.join(appdir, "usr", "lib")):
    if os.path.basename(root).endswith("-packages") and "cassa" in dirs:
        sys.path.insert(0, root)
        break

with open("/proc/self/maps", encoding="utf-8") as maps:
    libc_paths = {line.split()[-1] for line in maps if line.rstrip().endswith("/libc.so.6")}
bundled_libc = os.path.join(appdir, "usr", "lib", "libc", "libc.so.6")
libc_mode = os.environ.get("CASSA_APPIMAGE_LIBC", "auto")
if libc_mode not in ("host", "bundled"):
    libc_mode = "bundled" if sys.executable.endswith("/python3-bundled-libc") else "host"
print("smoke test: %s C library" % libc_mode)
if libc_mode == "bundled":
    assert libc_paths == {bundled_libc}, libc_paths
else:
    assert bundled_libc not in libc_paths, libc_paths

for variable, expected in (("GI_TYPELIB_PATH", "Gtk-4.0.typelib"),
                           ("GSETTINGS_SCHEMA_DIR", "gschemas.compiled"),
                           ("GIO_MODULE_DIR", None)):
    value = os.environ.get(variable)
    assert value and value.startswith(appdir), "%s=%r" % (variable, value)
    if expected:
        assert os.path.exists(os.path.join(value, expected)), (variable, expected)

import gi

for namespace, version in (("Gtk", "4.0"), ("Adw", "1"), ("Secret", "1"),
                           ("GLibUnix", "2.0"), ("PangoFT2", "1.0")):
    gi.require_version(namespace, version)
    module = __import__("gi.repository", fromlist=[namespace])
    getattr(module, namespace)

from gi.repository import Adw, Gtk

assert (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 6), \
    "libadwaita %d.%d < 1.6" % (Adw.get_major_version(), Adw.get_minor_version())

# Cassa itself, and its terminal: the private gtkghostty, from the bundle.
from cassa import build_config, terminal

assert build_config.__file__.startswith(appdir), build_config.__file__

assert build_config.GTKGHOSTTY_LIBDIR.startswith(appdir), build_config.GTKGHOSTTY_LIBDIR
ghostty = terminal.ghostty_module()
assert ghostty is not None, "gtkghostty did not load"
assert ghostty.__path__[0].startswith(appdir), ghostty.__path__
import cassa.page  # noqa: F401  (the whole UI imports)

# Nothing bundled leaks into what the app runs on the host.
leak = subprocess.run(["sh", "-c", 'echo "$LD_LIBRARY_PATH|$PYTHONHOME|$PYTHONPATH"'],
                      capture_output=True, text=True).stdout.strip()
assert leak == "||", leak

# With a display, build a terminal and the main window for real.
if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    if Gtk.init_check():
        term = ghostty.Terminal()
        assert term.get_columns() > 0
        # Widgets built from templates inside the GTK and libadwaita files:
        # they come out empty when patching the libraries broke those.
        Adw.init()
        for widget in (Gtk.DropDown(), Adw.TabBar(), Adw.WindowTitle()):
            assert widget.get_first_child() is not None, \
                "%s has no content: library resources unreadable" % type(widget).__name__
        print("smoke test: terminal widget and GTK OK")
print("smoke test: OK")
