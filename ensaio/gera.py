"""O mesmo .exe do lançamento, só com outro endereço: o commit de teste no lugar da tag que ainda não existe."""
import os, re, shutil, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import build_release as b
out = R / "releases/CANETA-0.1.12"
Path("C:/ensaio").mkdir(exist_ok=True)
exe = out / "CANETA-Instalador-Windows.exe"
print("lancamento:", exe.stat().st_size, "bytes")
shutil.copy2(exe, "C:/ensaio/lancamento.exe")
g = R / "packaging/installer_gui.py"
t = g.read_text(encoding="utf-8")
n = re.sub(r'REF = "v[^"]+"', f'REF = "{os.environ["ALVO"]}"', t, count=1)
assert n != t
g.write_text(n, encoding="utf-8")
b.INSTALLERS = {}
b.main()
shutil.copy2(exe, "C:/ensaio/novo.exe")
g.write_text(t, encoding="utf-8")
