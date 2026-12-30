"""Build the shareable release folder:

    uv run python scripts/build_release.py

releases/CANETA-<version>/
  CANETA-Instalador-Windows.exe     ← clique duplo (Windows)
  CANETA-<version>-windows.zip      ← install.bat + install.ps1
  CANETA-<version>-linux.zip        ← install.sh
  CANETA-<version>-macos.zip        ← "Instalar CANETA.command" + install.sh
  windows/  linux/  macos/          ← the same, unzipped
  LEIA-ME.txt

Every installer downloads CANETA from GitHub at tag v<version> (push the tag before sharing). This script
refuses to build when an installer points at another tag. The .exe is built only on Windows (PyInstaller
does not cross-compile). The official build runs in .github/workflows/release.yml when a v* tag is pushed.

The .exe carries uv_pin.json (UV_VERSION + the SHA256 of its official Windows .zip, read here from the uv
release) so the installer can fetch uv without running a downloaded script, and a Windows version resource
(product, company, version) so it does not look anonymous to Windows and antivirus software."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
UV_VERSION = "0.13.10"  # uv the Windows installer downloads when the machine has none; bump deliberately
UV_ASSETS = {"x86_64": "uv-x86_64-pc-windows-msvc.zip", "aarch64": "uv-aarch64-pc-windows-msvc.zip"}
INSTALLERS = {"install.ps1": r'else \{ "(v[^"]+)" \}', "install.sh": r'CANETA_REF:-(v[^}]+)\}',
              "packaging/installer_gui.py": r'REF = "(v[^"]+)"'}
APP_VERSION = r'__version__ = "([^"]+)"'  # shown in the footer, in the log and in checkpoints


def sh(*cmd: str) -> None:
    print(">", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def write_text(path: Path, text: str, crlf: bool = False, executable: bool = False) -> None:
    text = text.replace("\r\n", "\n")
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    if executable:
        path.chmod(0o755)


def zip_dir(folder: Path, dest: Path) -> None:
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                info = zipfile.ZipInfo.from_file(p, Path("CANETA") / p.relative_to(folder))
                if p.suffix in (".sh", ".command"):
                    info.external_attr = (0o755 << 16)  # keep scripts executable on macOS/Linux
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())


def write_uv_pin(dest: Path) -> None:
    """Record the URL and published SHA256 of each pinned uv Windows .zip (the installer checks the download)."""
    base = f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}"
    assets = {}
    for arch, name in UV_ASSETS.items():
        with urllib.request.urlopen(f"{base}/{name}.sha256", timeout=60) as resp:  # noqa: S310 - fixed https URL
            sha = resp.read().decode("ascii").split()[0].lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            sys.exit(f"unexpected checksum for {name}: {sha!r}")
        assets[arch] = {"url": f"{base}/{name}", "sha256": sha}
    dest.write_text(json.dumps({"uv_version": UV_VERSION, "assets": assets}, indent=2), encoding="utf-8")
    print(f"uv {UV_VERSION} pinned:", ", ".join(f"{a}={v['sha256'][:12]}…" for a, v in assets.items()))


VERSION_INFO = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={tup}, prodvers={tup}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'Ciência de Mundo Aberto'),
      StringStruct('FileDescription', 'Instalador da CANETA'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'CANETA-Instalador-Windows'),
      StringStruct('LegalCopyright', 'CANETA contributors - AGPL-3.0-or-later'),
      StringStruct('OriginalFilename', 'CANETA-Instalador-Windows.exe'),
      StringStruct('ProductName', 'CANETA'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"""


def write_version_file(dest: Path, version: str) -> None:
    nums = [int(n) for n in re.findall(r"\d+", version)[:4]]
    tup = tuple(nums + [0] * (4 - len(nums)))
    dest.write_text(VERSION_INFO.format(tup=tup, version=version), encoding="utf-8")


README = """CANETA {version} - Central de Assistência e Navegação para Escrita de Textos Avançados
Assistente aberto de escrita científica, seção por seção, focado em revistas Diamond Open Access.

COMO INSTALAR (precisa de internet; leva de 1 a 3 minutos; a CANETA é baixada do GitHub)

  Windows (mais fácil): clique duas vezes em CANETA-Instalador-Windows.exe
      Se o Windows mostrar "O Windows protegeu o computador": clique em "Mais informações" > "Executar assim mesmo"
      (o instalador ainda não tem assinatura digital paga).
  Windows (alternativa): descompacte CANETA-{version}-windows.zip e clique duas vezes em install.bat

  macOS: descompacte CANETA-{version}-macos.zip e clique duas vezes em "Instalar CANETA.command"
      Se o macOS bloquear: botão direito no arquivo > Abrir > Abrir.

  Linux: descompacte CANETA-{version}-linux.zip e rode no terminal:  sh install.sh

PARA ATUALIZAR
  Salve o texto, feche a CANETA e instale por cima. Os projetos continuam em Documentos/CANETA.

DEPOIS DE INSTALAR
  A CANETA abre no navegador. Para abrir de novo: Menu Iniciar > CANETA (Windows) ou o comando  caneta
  A janela/terminal do servidor precisa ficar aberta enquanto você escreve; feche-a para encerrar.
  Tudo roda no seu computador. Os manuscritos ficam em Documentos/CANETA.

DESINSTALAR
  uv tool uninstall caneta

VERIFICAR O ARQUIVO, PRIVACIDADE E O QUE O INSTALADOR MUDA NO SISTEMA
  Code signing policy: https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/blob/main/CODE_SIGNING.md
  Confira o .exe com o SHA256SUMS.txt desta release.

Código: https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM
AGPL-3.0 (código) · CC BY 4.0 (textos) · Leia o MANIFESTO.md
"""


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    out = ROOT / "releases" / f"CANETA-{version}"
    build = ROOT / "build" / "release"
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)
    for name, pattern in INSTALLERS.items():
        ref = re.search(pattern, (ROOT / name).read_text(encoding="utf-8")).group(1)
        if ref != f"v{version}":
            sys.exit(f"{name} installs {ref}, but the version is {version}: update it first")
    shown = re.search(APP_VERSION, (ROOT / "src/caneta/__init__.py").read_text(encoding="utf-8")).group(1)
    if shown != version:
        sys.exit(f"src/caneta/__init__.py says {shown}, but the version is {version}: update it first")
    out.mkdir(parents=True)

    # 1) per-platform folders (the installers download CANETA from GitHub)
    for plat in ("windows", "linux", "macos"):
        folder = out / plat
        folder.mkdir()
        write_text(folder / "LEIA-ME.txt", README.format(version=version), crlf=(plat == "windows"))
    write_text(out / "windows" / "install.ps1", (ROOT / "install.ps1").read_text(encoding="utf-8"), crlf=True)
    write_text(out / "windows" / "install.bat", (PACKAGING / "install.bat").read_text(encoding="utf-8"), crlf=True)
    write_text(out / "linux" / "install.sh", (ROOT / "install.sh").read_text(encoding="utf-8"), executable=True)
    write_text(out / "macos" / "install.sh", (ROOT / "install.sh").read_text(encoding="utf-8"), executable=True)
    write_text(out / "macos" / "Instalar CANETA.command", (PACKAGING / "install.command").read_text(encoding="utf-8"),
               executable=True)
    write_text(out / "LEIA-ME.txt", README.format(version=version))
    for plat in ("windows", "linux", "macos"):
        zip_dir(out / plat, out / f"CANETA-{version}-{plat}.zip")

    # 2) the Windows .exe (graphical installer)
    if os.name == "nt":
        ico = build / "caneta.ico"
        sh("uv", "run", "--with", "pillow", "python", str(PACKAGING / "make_icon.py"), str(ico))
        pin = build / "uv_pin.json"
        write_uv_pin(pin)
        version_file = build / "version_info.txt"
        write_version_file(version_file, version)
        sep = ";"
        sh("uv", "run", "--with", "pyinstaller", "pyinstaller", "--noconfirm", "--onefile", "--windowed", "--noupx",
           "--name", "CANETA-Instalador-Windows", "--icon", str(ico), "--version-file", str(version_file),
           "--add-data", f"{ico}{sep}.", "--add-data", f"{pin}{sep}.",
           "--add-data", f"{ROOT / 'src/caneta/data/tested-versions.txt'}{sep}.",
           "--distpath", str(out), "--workpath", str(build / "pyi"), "--specpath", str(build / "pyi"),
           str(PACKAGING / "installer_gui.py"))
    else:
        print("(.exe skipped: build it on Windows)", file=sys.stderr)

    print("\nRelease:", out)
    for p in sorted(out.iterdir()):
        size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size
        print(f"  {p.name:40} {size / 1e6:6.1f} MB")


if __name__ == "__main__":
    main()
