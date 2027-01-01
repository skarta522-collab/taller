"""1-ene: un «git fetch» cortado por tiempo deja .git/shallow.lock y desde ahí TODAS las bajadas de la tanda fallan
(los clips propios de Xbox salían como «0 pedacitos» y no se armaba ningún reel). Aquí se quita el candado viejo, y los
archivos de una rama se bajan por la API de GitHub, sin git."""
import os, subprocess, time, urllib.parse, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get("FABRICA_REPO", "skarta522-collab/fabrica-reels")


def libre(edad=45):
    """Quita candados de git con más de `edad` segundos si no hay ningún git trabajando en esta carpeta."""
    for n in ("shallow.lock", "index.lock", "FETCH_HEAD.lock"):
        f = os.path.join(RAIZ, ".git", n)
        try:
            if os.path.exists(f) and time.time() - os.path.getmtime(f) > edad and subprocess.run(["pgrep", "-f", "git.*fetch"], capture_output=True).returncode != 0:
                os.remove(f); print("Candado viejo de git quitado:", n)
        except Exception: pass  # noqa: BLE001


def de_rama(rama, ruta, destino=None):
    """Baja un archivo de una rama privada por la API (hasta 100 MB). Devuelve los datos o, con destino, lo guarda."""
    t = (os.environ.get("DESPENSA_TOKEN") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    u = f"https://api.github.com/repos/{REPO}/contents/{urllib.parse.quote(ruta)}?ref={urllib.parse.quote(rama)}"
    h = {"Accept": "application/vnd.github.raw", "User-Agent": "fabrica"}
    if t: h["Authorization"] = "Bearer " + t
    with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=180) as r: d = r.read()
    if destino is None: return d
    with open(destino, "wb") as o: o.write(d)
    return destino
