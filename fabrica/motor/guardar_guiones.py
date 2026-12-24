"""Guarda los guiones y temas de una tanda en la rama principal de la fábrica SIN choques (24-dic-2026).
Falla real (22 veces en 5 días): dos tandas en paralelo cambiaban los mismos archivos; el primer choque dejaba el guardado
a medias y los 3 intentos fallaban con «No pude guardar los guiones». Ahora no se mezclan renglones: se toma la versión
nueva de la rama y encima se ponen, archivo por archivo, los que cambió esta tanda. En las listas compartidas
(temas.json, retenidos.json…) se juntan las dos. Un guion que otra tanda ya sacó de la cola no vuelve a entrar.
Uso (dentro de la copia de la fábrica): python3 motor/guardar_guiones.py "mensaje" [carpetas…]"""
import json, os, random, subprocess, sys, time

INTENTOS = 6


def git(*a, ok=True):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *a], capture_output=True, text=True)
    if ok and r.returncode: raise RuntimeError(" ".join(a[:3]) + ": " + r.stderr.strip()[-200:])
    return r


def leer_en(ref, f):
    r = subprocess.run(["git", "show", f"{ref}:{f}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def juntar(base, suyo, mio):
    """Une dos versiones de una lista o de un diccionario JSON. Lo que esta tanda quitó, queda quitado."""
    B, S, M = (json.loads(x) if x else None for x in (base, suyo, mio))
    if isinstance(S, dict) and isinstance(M, dict):
        B = B if isinstance(B, dict) else {}; out = dict(S)
        for k, v in M.items():
            if B.get(k) != v or k not in B: out[k] = v
        for k in B:
            if k not in M: out.pop(k, None)
        return out
    if isinstance(S, list) and isinstance(M, list):
        B = B if isinstance(B, list) else []
        nom = lambda x: x["clave"] if isinstance(x, dict) and "clave" in x else json.dumps(x, sort_keys=True, ensure_ascii=False)
        b, s, m = ({nom(x): x for x in L} for L in (B, S, M))
        out = [m[k] if k in m and m[k] != b.get(k) else x for k, x in s.items() if not (k in b and k not in m)]
        nuevos = [x for k, x in m.items() if k not in s and k not in b]
        return nuevos + out
    return M


def guardar(mensaje, carpetas):
    git("checkout", "-q", "--", "motor", "calidad", ok=False)   # el código público que se copió encima no se guarda
    git("add", "-A", *carpetas)
    lineas = [l.split("\t") for l in git("diff", "--cached", "--name-status", "--no-renames").stdout.splitlines()]
    if not lineas: print("Sin cambios de guiones."); return True
    base = git("rev-parse", "HEAD").stdout.strip()
    mios = {f: (None if e == "D" else open(f, "rb").read()) for e, f in lineas}
    for n in range(INTENTOS):
        try:
            git("fetch", "-q", "--depth", "50", "origin", "main"); git("reset", "-q", "--hard", "FETCH_HEAD")
            for f, dato in mios.items():
                suyo = leer_en("HEAD", f)
                if dato is None:
                    if os.path.exists(f): os.remove(f)
                    continue
                if suyo is None and leer_en(base, f) is not None and f.startswith("reels/cola/"): continue   # otra tanda ya lo usó
                nuevo = dato
                if suyo is not None and suyo != leer_en(base, f) and suyo != dato and f.endswith(".json") and not f.startswith("reels/"):
                    try: nuevo = (json.dumps(juntar(leer_en(base, f), suyo, dato), ensure_ascii=False, indent=1)).encode()
                    except Exception: nuevo = dato  # noqa: BLE001
                os.makedirs(os.path.dirname(f) or ".", exist_ok=True); open(f, "wb").write(nuevo)
            git("add", "-A", *carpetas)
            if git("diff", "--cached", "--quiet", ok=False).returncode == 0: print("Ya estaba guardado."); return True
            git("commit", "-qm", mensaje); git("push", "-q", "origin", "HEAD:main"); print("Guardado", f"(intento {n + 1})."); return True
        except RuntimeError as e: print("Otra vez:", str(e)[:120]); time.sleep(float(os.environ.get("ESPERA", "8")) * (n + 1) * random.uniform(0.6, 1.4))
    print("No pude guardar los guiones."); return False


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    sys.exit(0 if guardar(sys.argv[1], sys.argv[2:] or ["reels", "temas"]) else 1)
