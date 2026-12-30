#!/usr/bin/env python3
"""Write a GitHub release page: what to download, then what is new.

    scripts/release-notes.py VERSION FILE...

FILEs are the release's files (only their names matter): a system is listed
only if its file is there. GitHub sorts the ARM files first in its own list,
and people on a PC took those (mfat/cassa#1), so the PC table comes first and
the ARM one is folded away. The news is VERSION's section of CHANGELOG.md.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get("GITHUB_REPOSITORY", "mfat/cassa")
DEB_SYSTEMS = "Ubuntu 24.04, Debian 13, Linux Mint 22, Zorin OS 18, or newer"


def changelog(version: str) -> str:
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as handle:
        match = re.search(r"^## \[%s\].*?\n(.*?)(?=^## \[|\Z)" % re.escape(version),
                          handle.read(), re.M | re.S)
    if not match or not match.group(1).strip():
        sys.exit("no CHANGELOG.md section for %s" % version)
    return match.group(1).strip()


def table(version: str, names: "list[str]", cpu: str, deb_cpu: str,
          deb_systems: str) -> str:
    """The download table for one kind of computer."""
    base = "https://github.com/%s/releases/download/v%s/" % (REPO, version)
    v = re.escape(version)
    rows = []

    def add(system: str, pattern: str, label: str, how: str) -> None:
        for name in sorted(names, reverse=True):  # the newest Fedora first
            match = re.fullmatch(pattern, name)
            if match:
                rows.append("| %s | **[%s](%s%s)** | %s |" % (
                    system.format(*match.groups()), label, base, name,
                    how.format(name=name)))

    add(deb_systems, r"cassa_%s_%s\.deb" % (v, deb_cpu), "Download .deb",
        "`sudo apt install ./{name}`")
    add("Fedora {0}", r"cassa-%s-\d+\.fc(\d+)\.%s\.rpm" % (v, cpu), "Download .rpm",
        "`sudo dnf install ./{name}`")
    if cpu == "x86_64":
        rows.append("| Arch Linux | **[AUR package](https://aur.archlinux.org/packages/cassa)** "
                    "| `yay -S cassa` |")
    add("Any other Linux", r"cassa-%s-linux-%s\.AppImage" % (v, cpu),
        "Download AppImage", "Allow it to run as a program, then open it")
    add("Any Linux with Flatpak", r"cassa-%s-%s\.flatpak" % (v, cpu),
        "Download Flatpak", "`flatpak install --user ./{name}`")
    return "\n".join(["| Your system | File | How to install |", "|---|---|---|", *rows])


def notes(version: str, names: "list[str]", deb_systems: str = DEB_SYSTEMS) -> str:
    return """## Download

### Most PCs and laptops (Intel or AMD)

%s

<details>
<summary><b>ARM computers</b> (such as a Raspberry Pi)</summary>

%s

</details>

Not sure which you have? Run `uname -m` in a terminal: `x86_64` is Intel or \
AMD, `aarch64` is ARM. A file for the other kind does not start.

You don't need the other files listed under Assets.

## What's new

%s
""" % (table(version, names, "x86_64", "amd64", deb_systems),
       table(version, names, "aarch64", "arm64", deb_systems), changelog(version))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    print(notes(sys.argv[1], [os.path.basename(p) for p in sys.argv[2:]]), end="")
