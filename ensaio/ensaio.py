import base64, ctypes, hashlib, http.cookiejar, io, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path
import pyautogui
from PIL import ImageGrab
pyautogui.FAILSAFE = False
H = Path.home(); D = Path("C:/ensaio"); OK = []
APPDATA, LOCAL = Path(os.environ["APPDATA"]), Path(os.environ["LOCALAPPDATA"])
LNKS = [APPDATA / "Microsoft/Windows/Start Menu/Programs/CANETA.lnk", H / "Desktop/CANETA.lnk"]
CANETA = H / ".local/bin/caneta.exe"

def diz(nome, passou, extra=""):
    OK.append((nome, bool(passou))); print(("PASSOU " if passou else "FALHOU ") + nome, extra, flush=True)

def foto(nome):
    im = ImageGrab.grab().convert("RGB"); b = io.BytesIO(); im.save(b, "JPEG", quality=60)
    s = base64.b64encode(b.getvalue()).decode()
    print(f"FOTO {nome} {im.size}")
    for i in range(0, len(s), 4000): print("F64 " + nome + " " + s[i:i + 4000])
    sys.stdout.flush(); return im

def limpo(git: bool):
    """O ambiente de um computador comum: sem uv, sem Python e, se for o caso, sem Git no PATH."""
    tira = ["uv", "python", "scripts", "hostedtoolcache", ".local", ".venv"] + ([] if git else ["git", "mingw", "usr\\bin", "msys", "strawberry", "cygwin"])
    e = {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "VIRTUAL_ENV", "PYTHON", "GH_", "GITHUB_"))}
    chave = next(k for k in e if k.upper() == "PATH")
    e[chave] = ";".join(p for p in e[chave].split(";") if p and not any(t in p.lower() for t in tira))
    e["UV_PYTHON_PREFERENCE"] = "only-managed"
    print("   git:", shutil.which("git", path=e[chave]), "| uv:", shutil.which("uv", path=e[chave]))
    return e

def janela(titulo):
    return ctypes.windll.user32.FindWindowW(None, titulo)

def portas():
    out = subprocess.run(["tasklist", "/fi", "imagename eq caneta.exe", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    return "caneta.exe" in out

def fecha():
    for n in ("caneta.exe", "novo.exe", "velho.exe", "msedge.exe", "chrome.exe", "firefox.exe"):
        subprocess.run(["taskkill", "/f", "/t", "/im", n], capture_output=True)
    time.sleep(3)

def retangulo():
    from ctypes import wintypes
    r = wintypes.RECT(); ctypes.windll.user32.GetWindowRect(janela("Instalador da CANETA"), ctypes.byref(r)); return r.left, r.top, r.right, r.bottom

def acha_botao():
    if not janela("Instalador da CANETA"): return None
    x0, y0, x1, y1 = retangulo(); im = ImageGrab.grab().convert("RGB"); w, h = im.size; px = im.load()
    pts = [(x, y) for y in range(max(0, y0 + 300), min(h - 50, y1), 2) for x in range(max(0, x0), min(w, x1), 2) if all(abs(a - b) < 6 for a, b in zip(px[x, y], (0xF2, 0xC1, 0x4E)))]
    if len(pts) < 200: return None
    xs, ys = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
    return xs[len(xs) // 2], ys[len(ys) // 2]

def filhos(pid):
    """Há uv ou powershell trabalhando para o instalador? (o uv deste ensaio não conta)"""
    out = subprocess.run(["powershell", "-NoProfile", "-c", "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId),$($_.ParentProcessId),$($_.Name)\" }"], capture_output=True, text=True).stdout
    t = [l.strip().split(",") for l in out.splitlines() if l.count(",") == 2]; meus = {str(pid)}
    for _ in range(6): meus |= {a for a, b, _n in t if b in meus}
    return any(n.lower() in ("uv.exe", "powershell.exe") for a, _b, n in t if a in meus)

def roda(nome):
    out = subprocess.run(["tasklist", "/fi", f"imagename eq {nome}", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    return nome in out

def instala(exe, git, nome, espera=420, move=False):
    """Clica no botão e espera o instalador terminar: nenhum uv nem powershell trabalhando para ele por 12 s."""
    print(f"\n=== {nome}", flush=True)
    ja = portas(); p = subprocess.Popen([str(exe)], env=limpo(git))
    for _ in range(60):
        time.sleep(1)
        if janela("Instalador da CANETA"): break
    time.sleep(3)
    u = ctypes.windll.user32; j = janela("Instalador da CANETA")
    if move: u.SetWindowPos(j, 0, 150, 10, 0, 0, 1)
    u.SetForegroundWindow(j); time.sleep(1)
    print("   janela:", retangulo()); foto(nome + "-1-janela")
    b = acha_botao(); diz(nome + ": janela abre com o botão à vista", b, str(b))
    if not b: p.kill(); return False
    pyautogui.click(*b); t = time.time(); quieto = time.time()
    while time.time() - t < espera:
        time.sleep(1)
        if filhos(p.pid) or time.time() - t < 15: quieto = time.time()
        if time.time() - quieto > 12: break
    print(f"   {round(time.time() - t - 12)} s"); foto(nome + "-2-fim")
    return portas() if not ja else None

def app(porta):
    """Abre o caneta.exe instalado sem navegador e devolve uma função que pede páginas."""
    log = open(D / f"srv{porta}.txt", "w+", encoding="utf-8")
    p = subprocess.Popen([str(CANETA), "--no-browser", "--port", str(porta)], stdout=log, stderr=subprocess.STDOUT, env=limpo(False))
    url = None
    for _ in range(60):
        time.sleep(1); t = (D / f"srv{porta}.txt").read_text(encoding="utf-8", errors="replace")
        m = re.search(r"http://127\.0\.0\.1:\d+/auth\?t=\S+", t)
        if m: url = m[0]; break
    print("  ", t.strip().replace(url or "-", "(endereço)")[:200])
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    for _ in range(20):
        try: op.open(url, timeout=20).read(); break
        except OSError: time.sleep(1)
    def go(path, body=None, head=None):
        r = op.open(urllib.request.Request(f"http://127.0.0.1:{porta}{path}", data=body, headers=head or {}), timeout=120)
        return r.status, r.headers.get("HX-Redirect") or r.headers.get("Location") or r.geturl(), r.read()
    return p, go, t

def multipart(campos, arq, nome):
    b = "----ensaio"; out = b""
    for k, v in campos.items(): out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += f'--{b}\r\nContent-Disposition: form-data; name="{arq}"; filename="{nome}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
    out += ARTIGO.encode() + f"\r\n--{b}--\r\n".encode()
    return out, {"Content-Type": f"multipart/form-data; boundary={b}"}

CORPO = "Este estudo inventado mostra que a água do rio e a chuva são importantes para a vida na margem, como já se via antes. "
ARTIGO = "# Água e açúcar no rio inventado\n\n# Resumo\n\n" + CORPO * 3 + "\n\nPalavras-chave: água; rio; chuva.\n\n# Introdução\n\n" + CORPO * 4 + "\n\n# Resultados\n\n" + CORPO * 4 + "\n\n# Referências\n\nTavares, B. (2022). Um estudo inventado sobre rios. Revista Inventada, 3(2), 1-9.\n"

def importa(go):
    st, url, c = go("/")
    campos = {m[0]: m[1] for m in re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', c.decode())}
    nome = "files" if 'name="files"' in c.decode() else "file"
    body, head = multipart({"lang": "pt_BR", **campos}, nome, "Artigo de ação.md")
    st, url, c = go("/projects/import", body, head)
    print("   importou:", st, urllib.parse.urlparse(url).path); return urllib.parse.urlparse(url).path.split("/")[2]

def projetos():
    for base in (H / "Documents/CANETA", H / "OneDrive/Documents/CANETA"):
        if base.is_dir(): return base
    return None

def digitais(base):
    return {str(f.relative_to(base)): hashlib.sha256(f.read_bytes()).hexdigest() for f in base.rglob("sections/*.md")}

def versao():
    return subprocess.run([str(CANETA), "--version"], capture_output=True, text=True).stdout.strip() if CANETA.exists() else "não instalada"

def paginas(go, slug, lista):
    ruins = []
    for x in lista:
        try: st, _, c = go(f"/p/{slug}{x}")
        except Exception as e: st, c = str(e), b""
        print("  ", x or "/", st, len(c))
        if st != 200 or len(c) < 200: ruins.append(x)
    return ruins

def desinstala():
    uv = H / ".local/bin/uv.exe"
    uv = str(uv) if uv.exists() else shutil.which("uv")
    r = subprocess.run([uv, "tool", "uninstall", "caneta"], env=limpo(False), capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("  ", (r.stdout + r.stderr).strip()); return r.returncode

for n in ("uv.exe", "uvx.exe", "uvw.exe"): (H / ".local/bin" / n).unlink(missing_ok=True)
subprocess.run(["reg", "add", r"HKLM\SOFTWARE\Policies\Microsoft\Edge", "/v", "HideFirstRunExperience", "/t", "REG_DWORD", "/d", "1", "/f"], capture_output=True)
info = subprocess.run(["powershell", "-NoProfile", "-c", "(Get-ComputerInfo).OsName; (Get-MpComputerStatus).RealTimeProtectionEnabled; (Get-AuthenticodeSignature C:/ensaio/lancamento.exe).Status; (Get-Item C:/ensaio/lancamento.exe).VersionInfo | Format-List ProductName,CompanyName,FileVersion"], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(info.stdout.strip(), info.stderr[-300:])

# 1. o instalador publicado hoje, sem Git: mostra se o defeito existe no Windows
r = subprocess.run(["gh", "release", "download", "v0.1.11", "-R", "Ciencia-de-Mundo-Aberto/CANETA_LATAM", "-p", "*.exe", "-O", "C:/ensaio/velho.exe"], capture_output=True, text=True); print(r.stderr)
a = instala(D / "velho.exe", False, "velho-sem-git", 240, True)
print("   0.1.11 publicada, sem Git: abriu?", a, "|", versao()); fecha()
desinstala() if CANETA.exists() else None

# 2. instalação limpa do novo, sem Git e sem uv
for n in ("uv.exe", "uvx.exe", "uvw.exe"): (H / ".local/bin" / n).unlink(missing_ok=True)
for f in LNKS: f.unlink(missing_ok=True)
a = instala(D / "novo.exe", False, "limpa")
diz("instalação limpa sem Git: a CANETA abre sozinha", a, versao()); diz("versão certa", versao() == "caneta 0.1.12", versao())
diz("uv baixado e conferido", (H / ".local/bin/uv.exe").exists())
diz("atalhos no menu e na área de trabalho", all(f.exists() for f in LNKS), str([f.exists() for f in LNKS]))
time.sleep(10); foto("limpa-3-navegador"); fecha()
os.startfile(LNKS[0]); time.sleep(20); diz("abre pelo atalho do Menu Iniciar", portas()); foto("limpa-4-atalho"); fecha()
diz("desinstala", desinstala() == 0 and not CANETA.exists())
print("   depois de desinstalar: atalhos", [f.exists() for f in LNKS], "| ícone", (LOCAL / "CANETA").exists(), "| uv", (H / ".local/bin/uv.exe").exists())
for f in LNKS: f.unlink(missing_ok=True)

# 3. atualização da 0.1.11 (instalada com Git, como ela pede)
a = instala(D / "velho.exe", True, "velho-com-git", 420, True); print("   0.1.11 com Git:", a, versao()); fecha()
p, go, t = app(9411); slug = importa(go); p.kill(); fecha()
base = projetos(); antes = digitais(base); print("   artigos em", base.relative_to(H), len(antes), "seções")
a = instala(D / "novo.exe", False, "atualiza")
diz("atualiza da 0.1.11 por cima, sem Git", a and versao() == "caneta 0.1.12", versao()); fecha()
diz("textos do artigo iguais depois de atualizar", antes and digitais(base) == antes)
p, go, t = app(9412); st, _, c = go("/"); diz("tela inicial mostra o artigo antigo", slug in c.decode())
ruins = paginas(go, slug, ["", "/overview", "/sheet", "/prepare", "/journal", "/export", "/log", "/export/docx", "/checkpoint"])
diz("telas e exportação com o artigo antigo", not ruins, str(ruins))
go("/setup/lang", b"lang=pt_BR", {"Content-Type": "application/x-www-form-urlencoded"}); p.kill(); fecha()

# 3b. as telas no navegador que a própria CANETA abre
os.startfile(LNKS[0]); time.sleep(15); pyautogui.hotkey("win", "up"); time.sleep(1); foto("tela-1-inicio")
for i, x in enumerate((f"/p/{slug}/overview", f"/p/{slug}/sheet", f"/p/{slug}/sections"), 2):
    pyautogui.hotkey("ctrl", "l"); pyautogui.write(f"127.0.0.1:8765{x}", interval=0.02); pyautogui.press("enter"); time.sleep(6); foto(f"tela-{i}")
fecha()

# 4. com a CANETA aberta durante a instalação
p, go, t = app(9413)
instala(D / "novo.exe", False, "aberta", 200)
try: st = go("/")[0] == 200 and go(f"/p/{slug}/overview")[0] == 200
except OSError: st = False
diz("instalador para e a CANETA aberta continua funcionando", st and versao() == "caneta 0.1.12", versao())
# fecha só a CANETA e clica em Tentar de novo na mesma janela
subprocess.run(["taskkill", "/f", "/t", "/im", "caneta.exe"], capture_output=True); time.sleep(3)
b = acha_botao(); print("   Tentar de novo em", b); pyautogui.click(*b); time.sleep(75); foto("aberta-3-de-novo")
diz("Tentar de novo instala e abre", portas() and versao() == "caneta 0.1.12", versao()); fecha()
diz("artigos intactos", digitais(base) == antes)
r = desinstala(); diz("desinstala e mantém os artigos", r == 0 and not CANETA.exists() and digitais(base) == antes)
print("\nRESUMO"); [print("  ", "ok " if v else "NÃO", n) for n, v in OK]
sys.exit(0 if all(v for _, v in OK) else 1)
