#!/usr/bin/env python3
"""Release a new version: one command updates every file that carries it.

    scripts/bump-version.py 0.3.0 [--date YYYY-MM-DD]

* CHANGELOG.md: the "Unreleased" section becomes "[0.3.0] - DATE" (a new,
  empty Unreleased goes on top). Its bullet points are the release notes.
* Version strings: meson.build, pyproject.toml, cassa/__init__.py, the RPM
  spec, the Arch PKGBUILD (pkgrel back to 1; its tarball checksum is filled
  by the release workflow once the tag exists) and the Flathub example in
  packaging/flatpak/README.md.
* Release notes: a <release> in the AppStream metainfo, an entry on top of
  debian/changelog and of the RPM %changelog.

Then commit, tag vX.Y.Z and push the tag: the release workflow builds the
packages. tests/test_version.py fails while the files disagree.
"""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import html
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAINTAINER = "Mehdi <mah.fat@gmail.com>"


def _sub(path: str, pattern: str, repl: str, *, count: int = 1) -> None:
    file = ROOT / path
    text = file.read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, text, count=count, flags=re.M)
    if n == 0:
        sys.exit(f"error: {path}: no match for {pattern!r}")
    file.write_text(new, encoding="utf-8")


def _notes(changelog: str) -> list[str]:
    match = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[)", changelog, re.M | re.S)
    if not match:
        sys.exit("error: CHANGELOG.md has no '## [Unreleased]' section")
    notes, current = [], None
    for line in match.group(1).splitlines():
        if line.startswith("- "):
            current = line[2:].strip()
            notes.append(current)
        elif line.startswith("  ") and current is not None:
            notes[-1] = f"{notes[-1]} {line.strip()}"
    if not notes:
        sys.exit("error: the Unreleased section of CHANGELOG.md is empty")
    return notes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("version", help="the new version, e.g. 0.3.0")
    parser.add_argument("--date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    version = args.version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("error: the version must look like 1.2.3")
    date = dt.date.fromisoformat(args.date)

    changelog_path = ROOT / "CHANGELOG.md"
    changelog = changelog_path.read_text(encoding="utf-8")
    if f"## [{version}]" in changelog:
        sys.exit(f"error: CHANGELOG.md already has {version}")
    notes = _notes(changelog)
    changelog_path.write_text(changelog.replace(
        "## [Unreleased]\n",
        f"## [Unreleased]\n\n## [{version}] - {date.isoformat()}\n", 1),
        encoding="utf-8")

    _sub("meson.build", r"^(  version: ')[^']+(')", rf"\g<1>{version}\g<2>")
    _sub("pyproject.toml", r'^(version = ")[^"]+(")', rf"\g<1>{version}\g<2>")
    _sub("cassa/__init__.py", r'^(__version__ = ")[^"]+(")', rf"\g<1>{version}\g<2>")
    _sub("packaging/fedora/cassa.spec", r"^(Version:\s+%\{\?version\}%\{!\?version:)[^}]+(\})",
         rf"\g<1>{version}\g<2>")
    _sub("packaging/arch/PKGBUILD", r"^pkgver=.*$", f"pkgver={version}")
    _sub("packaging/arch/PKGBUILD", r"^pkgrel=.*$", "pkgrel=1")
    # The new tag's tarball has no checksum yet: the release workflow pins it.
    _sub("packaging/arch/PKGBUILD", r"^(sha256sums=\()'[^']*'", r"\g<1>'SKIP'")
    _sub("packaging/flatpak/README.md", r"(tag: v)\d+\.\d+\.\d+", rf"\g<1>{version}")

    items = "\n".join(f"          <li>{html.escape(n)}</li>" for n in notes)
    _sub("data/io.github.mfat.Cassa.metainfo.xml", r"^  <releases>\n",
         "  <releases>\n"
         f'    <release version="{version}" date="{date.isoformat()}">\n'
         "      <description>\n"
         "        <ul>\n"
         f"{items}\n"
         "        </ul>\n"
         "      </description>\n"
         "    </release>\n")

    stamp = email.utils.format_datetime(
        dt.datetime.combine(date, dt.time(12, 0), dt.timezone.utc))
    deb = ROOT / "debian/changelog"
    deb.write_text(
        f"cassa ({version}) unstable; urgency=medium\n\n"
        + "".join(textwrap.fill(n, 79, initial_indent="  * ",
                                subsequent_indent="    ") + "\n" for n in notes)
        + f"\n -- {MAINTAINER}  {stamp}\n\n" + deb.read_text(encoding="utf-8"),
        encoding="utf-8")

    rpm_date = date.strftime("%a %b %d %Y")
    _sub("packaging/fedora/cassa.spec", r"^%changelog\n",
         f"%changelog\n* {rpm_date} {MAINTAINER} - {version}-1\n"
         + "".join(f"- {n}\n" for n in notes) + "\n")

    print(f"Cassa is now {version}. Next:\n"
          f"  git commit -am 'Release {version}' && git tag -a v{version} -m 'Cassa {version}'\n"
          f"  git push origin main v{version}")


if __name__ == "__main__":
    main()
