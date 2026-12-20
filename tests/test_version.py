"""Every file that carries the version agrees (scripts/bump-version.py)."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _find(path, pattern):
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.M)
    assert match, f"{path}: no version found"
    return match.group(1)


def test_versions_agree():
    version = _find("cassa/__init__.py", r'^__version__ = "([^"]+)"')
    found = {
        "meson.build": _find("meson.build", r"^  version: '([^']+)'"),
        "pyproject.toml": _find("pyproject.toml", r'^version = "([^"]+)"'),
        "cassa.spec": _find("packaging/fedora/cassa.spec",
                            r"^Version:\s+%\{\?version\}%\{!\?version:([^}]+)\}"),
        "PKGBUILD": _find("packaging/arch/PKGBUILD", r"^pkgver=(.+)$"),
        "debian/changelog": _find("debian/changelog", r"^cassa \(([^)]+)\)"),
        "metainfo": _find("data/io.github.mfat.Cassa.metainfo.xml",
                          r'<release version="([^"]+)"'),
        "CHANGELOG.md": _find("CHANGELOG.md", r"^## \[(\d+\.\d+\.\d+)\]"),
        "spec %changelog": _find("packaging/fedora/cassa.spec",
                                 r"^\* .* - (\d+\.\d+\.\d+)-\d+$"),
    }
    assert found == dict.fromkeys(found, version), found


def test_bump_script_runs_on_a_copy(tmp_path):
    # Only the files the script touches (no git needed: CI checkouts may
    # have no .git).
    for name in ("scripts/bump-version.py", "CHANGELOG.md", "meson.build",
                 "pyproject.toml", "cassa/__init__.py",
                 "packaging/fedora/cassa.spec", "packaging/arch/PKGBUILD",
                 "packaging/flatpak/README.md", "debian/changelog",
                 "data/io.github.mfat.Cassa.metainfo.xml"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    # Something to release, whatever state the real CHANGELOG is in.
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(changelog.read_text().replace(
        "## [Unreleased]\n", "## [Unreleased]\n\n- A test change\n", 1))
    subprocess.run([sys.executable, str(tmp_path / "scripts/bump-version.py"),
                    "9.8.7", "--date", "2030-01-02"], check=True,
                   capture_output=True)
    copy = tmp_path
    assert '__version__ = "9.8.7"' in (copy / "cassa/__init__.py").read_text()
    assert "## [9.8.7] - 2030-01-02" in (copy / "CHANGELOG.md").read_text()
    assert (copy / "debian/changelog").read_text().startswith("cassa (9.8.7)")
    assert '<release version="9.8.7" date="2030-01-02">' in (
        copy / "data/io.github.mfat.Cassa.metainfo.xml").read_text()
    assert "sha256sums=('SKIP'" in (copy / "packaging/arch/PKGBUILD").read_text()
    deb_lines = (copy / "debian/changelog").read_text().splitlines()
    assert all(len(line) <= 80 for line in deb_lines[:12])
