"""The release page points each computer at a file that exists and runs."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "release-notes.py"
spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

FILES = [
    "cassa-0.6.1-1-x86_64.pkg.tar.zst", "PKGBUILD", "SRCINFO",
    "cassa-0.6.1-1.fc44.aarch64.rpm", "cassa-0.6.1-1.fc44.x86_64.rpm",
    "cassa-0.6.1-1.fc45.aarch64.rpm", "cassa-0.6.1-1.fc45.x86_64.rpm",
    "cassa-0.6.1-aarch64.flatpak", "cassa-0.6.1-x86_64.flatpak",
    "cassa-0.6.1-linux-aarch64.AppImage", "cassa-0.6.1-linux-aarch64.AppImage.zsync",
    "cassa-0.6.1-linux-x86_64.AppImage", "cassa-0.6.1-linux-x86_64.AppImage.zsync",
    "cassa_0.6.1_amd64.deb", "cassa_0.6.1_arm64.deb",
]


def test_each_kind_of_computer_gets_only_its_own_files():
    pc, arm = release_notes.notes("0.6.1", FILES).split("<details>")
    arm = arm.split("</details>")[0]
    for name in FILES:
        linked = f"/v0.6.1/{name})"
        wanted = name.endswith((".deb", ".rpm", ".AppImage", ".flatpak"))
        is_arm = "aarch64" in name or "arm64" in name
        assert (linked in pc) == (wanted and not is_arm), name
        assert (linked in arm) == (wanted and is_arm), name
    assert pc.index("Fedora 45") < pc.index("Fedora 44")


def test_a_missing_file_is_not_offered():
    page = release_notes.notes("0.6.1", [f for f in FILES if "fc44" not in f])
    assert "Fedora 45" in page and "Fedora 44" not in page
    assert "What's new" in page and "licences and credits" in page


def test_a_version_without_news_stops_the_release():
    with pytest.raises(SystemExit):
        release_notes.notes("99.0.0", FILES)
