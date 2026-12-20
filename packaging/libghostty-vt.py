#!/usr/bin/env python3
"""Install a prebuilt libghostty-vt into a prefix, for building gtkghostty.

    python3 packaging/libghostty-vt.py --prefix DIR

libghostty-vt is Ghostty's terminal core (MIT), which the gtkghostty terminal
widget links to. Distributions don't package it yet, and building it needs
Zig 0.17, which they don't ship either. So the .deb, .rpm and AppImage builds
use the Linux archive gtkghostty's CI builds and attaches to its releases
(glibc 2.31 and newer, baseline CPU, relocatable pkg-config file) — the same
archive SSH Pilot uses. Arch and the Flatpak build it from source instead.

Each download is pinned by SHA-256. Afterwards, point meson at it:

    PKG_CONFIG_PATH=DIR/lib/pkgconfig meson setup ... -Dgtkghostty=enabled
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.0.0"
RELEASE = "https://github.com/mfat/gtkghostty/releases/download/v0.2.0"
ARCHIVES = {
    "x86_64": (f"{RELEASE}/libghostty-vt-{VERSION}-linux-x86_64.tar.gz",
               "1f89ef0ca0dc329c5b6b782d37f97492e3a9deb44b112dd4f4a4e58e74d67b9a"),
    "aarch64": (f"{RELEASE}/libghostty-vt-{VERSION}-linux-aarch64.tar.gz",
                "5f1f47b6f2b415a80e482076e0cf259d904de5d0481290d37dbf792c290267f3"),
}
_ALIASES = {"amd64": "x86_64", "arm64": "aarch64"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(arch: str, cache: Path) -> Path:
    url, sha = ARCHIVES[arch]
    target = cache / url.rsplit("/", 1)[1]
    if target.exists() and _sha256(target) == sha:
        return target
    cache.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=60) as response, open(tmp, "wb") as out:
        shutil.copyfileobj(response, out)
    actual = _sha256(tmp)
    if actual != sha:
        tmp.unlink()
        sys.exit(f"error: {url} has SHA-256 {actual}, expected {sha}")
    os.replace(tmp, target)
    return target


def install(archive: Path, prefix: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="data")
        (top,) = Path(tmp).iterdir()
        prefix.mkdir(parents=True, exist_ok=True)
        shutil.copytree(top, prefix, dirs_exist_ok=True, symlinks=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--prefix", required=True, type=Path)
    parser.add_argument("--arch", default=platform.machine())
    parser.add_argument("--cache", type=Path,
                        default=Path(os.environ.get("XDG_CACHE_HOME")
                                     or Path.home() / ".cache") / "cassa-build")
    args = parser.parse_args()
    arch = _ALIASES.get(args.arch, args.arch)
    if arch not in ARCHIVES:
        sys.exit(f"error: no prebuilt libghostty-vt for {args.arch} "
                 f"(have: {', '.join(ARCHIVES)})")
    install(fetch(arch, args.cache), args.prefix.resolve())
    print(f"libghostty-vt {VERSION} ({arch}) installed in {args.prefix}")


if __name__ == "__main__":
    main()
