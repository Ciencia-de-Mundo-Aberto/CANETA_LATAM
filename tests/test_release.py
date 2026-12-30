"""One version everywhere: the app, the package, the installers and the citation file."""

import re
import tomllib
from pathlib import Path

import pytest

import caneta

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def test_app_shows_the_version_of_the_package():
    assert caneta.__version__ == VERSION


@pytest.mark.parametrize("name, pattern", [("install.ps1", r'\{ "v([^"]+)" \}'), ("install.sh", r"CANETA_REF:-v([^}]+)\}"),
                                           ("packaging/installer_gui.py", r'REF = "v([^"]+)"'),
                                           ("CITATION.cff", r"(?m)^version: (.+)$")])
def test_other_files_name_the_same_version(name, pattern):
    assert re.search(pattern, (ROOT / name).read_text(encoding="utf-8")).group(1).strip() == VERSION
