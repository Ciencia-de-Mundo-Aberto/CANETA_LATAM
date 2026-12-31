"""One version everywhere: the app, the package, the installers and the citation file."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import caneta
from caneta import extras

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def test_app_shows_the_version_of_the_package():
    assert caneta.__version__ == VERSION


@pytest.mark.parametrize("name, pattern", [("install.ps1", r'\{ "v([^"]+)" \}'), ("install.sh", r"CANETA_REF:-v([^}]+)\}"),
                                           ("packaging/installer_gui.py", r'REF = "v([^"]+)"'),
                                           ("CITATION.cff", r"(?m)^version: (.+)$")])
def test_other_files_name_the_same_version(name, pattern):
    assert re.search(pattern, (ROOT / name).read_text(encoding="utf-8")).group(1).strip() == VERSION


# ---------------------------------------------------------------- library versions
LOCK = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]


def _needed() -> set[tuple[str, str]]:
    """(name, version) of every library CANETA uses, optional features included, as uv.lock has them."""
    by_name: dict[str, list[dict]] = {}
    for p in LOCK:
        by_name.setdefault(p["name"], []).append(p)
    todo, seen, out = ["caneta", "latam-oa-mcp"], set(), set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for p in by_name[name]:
            ours = "registry" not in p["source"]
            if not ours:
                out.add((name, p["version"]))
            deps = list(p.get("dependencies", []))
            for extra in p.get("optional-dependencies", {}).values() if ours else []:
                deps += extra
            for d in list(deps):  # "mcp[cli]" also needs what the extra brings
                for e in d.get("extra", []):
                    for target in by_name[d["name"]]:
                        deps += target.get("optional-dependencies", {}).get(e, [])
            todo += [d["name"] for d in deps]
    return out


def test_tested_versions_are_the_ones_in_the_lock():
    listed = set(re.findall(r"(?m)^([a-z0-9-]+)==([^\s;]+)", extras.TESTED_VERSIONS.read_text(encoding="utf-8")))
    assert listed == _needed(), "run: uv run python scripts/tested_versions.py"
    assert {"fastembed", "rapidocr-onnxruntime"} <= {n for n, _ in listed}


@pytest.mark.parametrize("uv", ["/bin/uv", None])
def test_optional_features_install_the_tested_versions(monkeypatch, uv):
    ran = []

    class Done:
        stdout = ()

        def __init__(self, cmd, **_):
            ran.append(cmd)

        def wait(self):
            return 0

    monkeypatch.setattr(extras, "uv_binary", lambda: uv)
    monkeypatch.setattr(extras.subprocess, "Popen", Done)
    extras.install(["fastembed>=0.9"], log=lambda *_: None)
    assert ran[0][ran[0].index("--constraint") + 1] == str(extras.TESTED_VERSIONS)


FAKE_UV = """#!/bin/sh
echo "$@" >> "$CALLS"
while [ $# -gt 0 ]; do
  if [ "$1" = "--constraints" ]; then cp "$2" "$CALLS.versions"; fi
  shift
done
if [ "$(tail -1 "$CALLS")" = "tool dir --bin" ]; then echo "$BINDIR"; fi
"""
FAKE_CURL = """#!/bin/sh
echo "curl $*" >> "$CALLS"
if [ -n "$OFFLINE" ]; then exit 22; fi
while [ $# -gt 0 ]; do if [ "$1" = "-o" ]; then echo "fastapi==1.2.3" > "$2"; fi; shift; done
"""


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is for Linux and macOS")
@pytest.mark.parametrize("source, offline", [(False, False), (False, True), (True, False)])
def test_install_sh_installs_the_tested_versions(tmp_path, source, offline):
    bindir = tmp_path / "bin dir"
    bindir.mkdir()
    for name, text in (("uv", FAKE_UV), ("curl", FAKE_CURL), ("caneta", "#!/bin/sh\necho opened\n")):
        (bindir / name).write_text(text, encoding="utf-8")
        (bindir / name).chmod(0o755)
    calls = tmp_path / "calls"
    env = {"PATH": f"{bindir}:/usr/bin:/bin", "HOME": str(tmp_path), "CALLS": str(calls), "BINDIR": str(bindir),
           "OFFLINE": "1" if offline else "", "CANETA_SOURCE": str(ROOT) if source else ""}
    out = subprocess.run(["sh", str(ROOT / "install.sh")], env=env, capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "opened" in out.stdout, out.stderr
    ran, versions = calls.read_text(encoding="utf-8"), tmp_path / "calls.versions"
    assert f"/v{VERSION}/src/caneta/data/tested-versions.txt" in ran or source
    assert (f"/archive/v{VERSION}.zip" in ran) is not source and "git+" not in ran
    assert versions.exists() is not offline and ("--constraints" in ran) is not offline
    if offline:
        assert "versões testadas" in out.stdout  # says so, and installs anyway
    elif source:
        assert versions.read_bytes() == extras.TESTED_VERSIONS.read_bytes()


@pytest.mark.parametrize("name", ["install.ps1", "install.sh", "packaging/installer_gui.py"])
def test_installers_do_not_need_git(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert not re.search(r"caneta @ git\+", text)
    assert "#subdirectory=packages/latam-oa-mcp" in text and (ROOT / "packages/latam-oa-mcp/pyproject.toml").is_file()


def test_windows_installers_stop_while_caneta_is_open():
    """Before anything is changed: replacing the files of a running CANETA breaks it."""
    gui = (ROOT / "packaging/installer_gui.py").read_text(encoding="utf-8")
    assert 0 < gui.index("if caneta_is_open():") < gui.index("uv = find_uv()")
    ps1 = (ROOT / "install.ps1").read_text(encoding="utf-8")
    assert 0 < ps1.index("Get-Process caneta") < ps1.index("Get-Command uv")


def test_windows_installers_use_the_tested_versions():
    listed = "src/caneta/data/tested-versions.txt"
    assert listed in (ROOT / "install.ps1").read_text(encoding="utf-8")
    assert listed in (ROOT / "scripts/build_release.py").read_text(encoding="utf-8")  # carried inside the .exe
    for name in ("install.ps1", "packaging/installer_gui.py"):
        assert '"--constraints"' in (ROOT / name).read_text(encoding="utf-8")
