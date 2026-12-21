#!/usr/bin/env python3
"""Run Cassa from a source checkout: ``./run.py`` or ``python3 run.py``.

Terminal tabs use a locally built gtkghostty when there is one, as in
sshtune (GTKGHOSTTY_BUILD and LIBGHOSTTY_VT_LIB override the defaults
~/GitHub/gtkghostty/_build-local/src and ~/.local/opt/ghostty-vt/lib);
otherwise Vte, if installed.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
GG = os.environ.get("GTKGHOSTTY_BUILD") or os.path.join(
    HOME, "GitHub/gtkghostty/_build-local/src")
VT = os.environ.get("LIBGHOSTTY_VT_LIB") or os.path.join(
    HOME, ".local/opt/ghostty-vt/lib")


def _prepend(name: str, *paths: str) -> bool:
    """Put *paths* first in the variable *name*; True if it changed."""
    old = os.environ.get(name, "")
    parts = old.split(os.pathsep) if old else []
    missing = [p for p in paths if p not in parts]
    if missing:
        os.environ[name] = os.pathsep.join(missing + parts)
    return bool(missing)


if os.path.isfile(os.path.join(GG, "GtkGhostty-1.typelib")):
    _prepend("GI_TYPELIB_PATH", GG)
    # The dynamic loader reads LD_LIBRARY_PATH when the process starts:
    # changed, it takes a new start of this script to apply.
    if sys.platform.startswith("linux") and _prepend("LD_LIBRARY_PATH", GG, VT):
        os.execv(sys.executable,
                 [sys.executable, os.path.abspath(__file__)] + sys.argv[1:])

sys.path.insert(0, HERE)


def _compile_resources() -> None:
    """Build cassa/cassa.gresource (the bundled icons) as Meson would, when
    it is missing or older than its sources. Without glib-compile-resources
    the app loads the same icons from cassa/resources/icons instead."""
    import glob
    import shutil
    import subprocess

    tool = shutil.which("glib-compile-resources")
    res = os.path.join(HERE, "cassa", "resources")
    apps = os.path.join(HERE, "data", "icons", "hicolor", "scalable", "apps")
    xml = os.path.join(res, "cassa.gresource.xml")
    out = os.path.join(HERE, "cassa", "cassa.gresource")
    if tool is None or not os.path.isfile(xml):
        return
    sources = [xml] + glob.glob(os.path.join(res, "icons", "*.svg")) \
        + glob.glob(os.path.join(apps, "*.svg"))
    if os.path.isfile(out) and os.path.getmtime(out) >= max(
            os.path.getmtime(p) for p in sources):
        return
    subprocess.run([tool, "--sourcedir", res, "--sourcedir", apps,
                    "--target", out, xml], check=False)


_compile_resources()

from cassa.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
