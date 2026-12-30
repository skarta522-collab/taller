"""PLAN B Y PLAN C DE LA FÁBRICA (28-dic-2026). Sin IA y sin gastar Claude: solo cuenta, compara y decide.
Cada tanda anota por qué no salió cada reel (temas/conteo_armado/). El vigilante lee esas notas y deja el plan de la tanda
siguiente en temas/plan_actual.json: A = normal, B = otra forma de hacerlo, C = parar esa parte un rato y vivir de lo ya terminado.
Aquí NO hay nada que quite controles de calidad, de repetidos o de seguridad: ningún plan los toca.
  respaldos.py preparar <fábrica> <código>   pone el código en su sitio y lo prueba; si está dañado usa la última versión buena
  respaldos.py murio <fábrica> <registro>    si la tanda se cayó sin contar, la cuenta
  respaldos.py decidir <fábrica> <videos> <programados.json> [sha]   mira las últimas tandas y escribe el plan y el tablero
Los nombres de las fallas son los mismos del catálogo de la autogestión (fallas.json)."""
import collections, glob, json, os, re, shutil, subprocess, sys, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RITMO, META_DIAS = 3, 7                      # Shorts por canal al día y días de reserva que se buscan
META = RITMO * META_DIAS
CANALES = {"yt_gamer": ("secretosgamer", "Secretos Gamer", "secretos_gamer"), "yt_es": ("gta6es", "Secretos de GTA 6", "secretos_gta6"),
           "yt_gta6ar": ("gta6ar", "GTA 6 en árabe", "gta6ar"), "yt_gta6secrets": ("gta6secrets", "GTA 6 en inglés", "gta6secrets"),
           "yt_gta6de": ("gta6de", "GTA 6 en alemán", "gta6de")}
NOMBRE = {"sin_tomas_libres": "faltan clips que no se hayan usado", "sin_guion": "no hay guion listo para ese canal", "voz_caida": "la voz no respondió",
          "servicio_caido": "un servicio de internet no respondió", "codigo_roto": "el programa se dañó", "texto_danado": "guiones con texto dañado",
          "reel_parecido": "reels parecidos a otros", "arranque_oscuro": "reels con arranque oscuro", "desconocida": "motivo sin identificar"}
CODIGO = re.compile(r"^\s*(SyntaxError|IndentationError|NameError|ImportError|ModuleNotFoundError|AttributeError|TypeError|UnboundLocalError)\b", re.M)
RED = re.compile(r"HTTP Error (5\d\d|429)|HTTPError|URLError|timed? ?out|Connection (reset|refused|aborted)|Remote end closed|Temporary failure|Unable to download|yt-dlp|IncompleteRead", re.I)
TEMPORAL = {"voz_caida", "servicio_caido"}    # el guion no tiene la culpa: vuelve a la cola


def causa(codigo, error=""):
    """Por qué no salió un reel, según el código de salida de hacer_reel.py y lo que escribió al fallar."""
    if codigo in (7, 8, 9, 10): return {7: "sin_tomas_libres", 8: "texto_danado", 9: "arranque_oscuro", 10: "reel_parecido"}[codigo]
    if "LA VOZ NO PASÓ" in error: return "voz_caida"
    if "RECHAZADO" in error: return "texto_danado"
    if RED.search(error): return "servicio_caido"
    if CODIGO.search(error): return "codigo_roto"
    return "desconocida"


def leer(f, d):
    try:
        with open(f, encoding="utf-8") as a: return json.load(a)
    except Exception: return d  # noqa: BLE001


def inspector():
    """¿Puede correr el inspector de voz? El 28-dic se vio que llevaba días sin correr y nadie lo notó: una pieza (av 19)
    cambió. Si le falta esa pieza, la pone en la versión que sirve y vuelve a mirar."""
    prueba = "import faster_whisper, av\ntry: av.open('/no-existe', mode='r', metadata_errors='ignore')\nexcept TypeError: raise SystemExit(1)\nexcept Exception: pass"
    bien = lambda: subprocess.run([sys.executable, "-c", prueba], capture_output=True).returncode == 0
    if bien(): return "si"
    if os.environ.get("GITHUB_ACTIONS"): subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper", "av<19"], capture_output=True)
    return "si" if bien() else "no"


def aplicar(raiz=RAIZ):
    """Lo llama la tanda al empezar: pone los ajustes del plan de su grupo. Lo que ya venga puesto a mano manda."""
    g = os.environ.get("PAGINAS_ROTACION", "") or "general"
    p = leer(os.path.join(raiz, "temas", "plan_actual.json"), {}).get("grupos", {}).get(g, {})
    for k, v in p.get("env", {}).items(): os.environ.setdefault(k, v)
    print("PLAN", p.get("plan", "A"), "para", g, "|", NOMBRE.get(p.get("causa"), "todo normal"))
    return p.get("plan", "A")


# ---------- qué plan toca ----------
def tandas(raiz, ahora, horas=48):
    L = [leer(f, None) for f in glob.glob(os.path.join(raiz, "temas", "conteo_armado", "*.json"))]
    return sorted((r for r in L if isinstance(r, dict) and ahora - r.get("ts", 0) < horas * 3600), key=lambda r: -r["ts"])


def causa_de_tanda(r):
    C = dict(r.get("causas") or {})
    if r.get("armados") and len(C) > 1: C.pop("sin_guion", None)   # hubo guiones: manda el motivo de los que se intentaron
    if C: return max(C, key=C.get)
    return "sin_guion" if not r.get("armados") else "desconocida"


def cupo_nuevo(ts):
    """Google renueva lo gratis a las 3 am de Bogotá; 3:20 am para ir seguros."""
    d = ts - ts % 86400 + 8 * 3600 + 20 * 60
    return d if d > ts else d + 86400


IDIOMAS = ("gta6ar", "gta6secrets", "gta6de")
def plan_de(grupo, L, ahora, sha=""):
    """L = tandas de ese grupo, la más nueva primero."""
    ceros = 0
    for r in L:
        if r.get("hechos"): break
        ceros += 1
    if not ceros: return {"plan": "A", "ceros": 0}
    c = collections.Counter(causa_de_tanda(r) for r in L[:min(ceros, 3)]).most_common(1)[0][0]
    p = {"plan": "B" if ceros == 1 else "C", "ceros": ceros, "causa": c, "env": {}}
    if sha and L[0].get("sha") and L[0]["sha"] != sha:   # hubo un arreglo después: se prueba enseguida
        return {**p, "plan": "B", "nota": "hay código nuevo: se prueba sin esperar"}
    ult = L[0]["ts"]
    if c == "sin_guion":
        p["env"] = {"GEMINI_TOPE_SEG": "40", "TOPE_TEMA_S": "300"}
        if p["plan"] == "C":
            p["pausa_hasta"] = cupo_nuevo(ult)
            if grupo not in IDIOMAS: p["env"]["PLAN_SIN_IA"] = "si"     # usa guiones ya escritos; las traducciones sí necesitan IA
        p["nota"] = "sigue con la otra IA gratis; si ninguna da, guiones ya escritos, y el cupo vuelve a las 3 am"
    elif c == "codigo_roto": p["nota"] = "trabaja con la última versión que sacó reels"
    else:
        h = {"sin_tomas_libres": (2, 4, 6), "servicio_caido": (1, 2, 3), "voz_caida": (1, 2, 3)}.get(c, (1, 2, 4))
        if p["plan"] == "C": p["pausa_hasta"] = ult + 3600 * h[min(ceros - 2, 2)]
        p["nota"] = {"sin_tomas_libres": "pide clips a la despensa y espera a que lleguen en vez de repetir tomas", "voz_caida": "otra voz aprobada; si no hay, el guion vuelve a la cola",
                     "servicio_caido": "repite más tarde; el guion vuelve a la cola"}.get(c, "prueba con otros guiones")
    if p.get("pausa_hasta", 0) <= ahora: p.pop("pausa_hasta", None)
    return p


def version(L, sha, antes):
    """Última versión del código que sacó reels. Si la de ahora se dañó en 2 tandas seguidas, se marca mala y se usa la buena.
    No borra ni devuelve cambios: solo dice cuál usar. Cuando llega un arreglo (otra versión), se prueba la nueva."""
    con = [r for r in L if r.get("sha")]
    buena = next((r["sha"] for r in con if r.get("hechos")), antes.get("buena", ""))
    mala = antes.get("mala", ""); mias = [r for r in con if r["sha"] == sha][:2]
    if sha and len(mias) == 2 and all(not r.get("hechos") and causa_de_tanda(r) == "codigo_roto" for r in mias) and buena and buena != sha: mala = sha
    return {"buena": buena, **({"mala": mala} if mala and mala == sha else {})}


# ---------- reserva de reels terminados ----------
def reserva(conteo, programados, ahora):
    S = collections.Counter(v.get("canal") for v in programados.values() if (v.get("sale") or "") > time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ahora)))
    A = conteo.get("aprobados", conteo.get("aprobados_proximos_3_dias", {})); R = {}
    for ruta, (_pg, nombre, canal) in CANALES.items():
        libres, prog = A.get(ruta, 0), S.get(canal, 0)
        R[ruta] = {"canal": nombre, "programados": prog, "terminados": libres, "dias": round((prog + libres) / RITMO, 1), "falta": max(0, META - prog - libres)}
    return R


def decidir(raiz, videos, programados, sha="", ahora=None):
    ahora = ahora or time.time(); f = os.path.join(raiz, "temas", "plan_actual.json"); antes = leer(f, {}); L = tandas(raiz, ahora)
    conteo = leer(os.path.join(videos, "conteo.json"), {}); G = collections.defaultdict(list)
    for r in L: G[r.get("paginas") or "general"].append(r)
    V = version(L, sha, antes.get("version", {})); usa = V["buena"] if V.get("mala") else sha
    grupos = {g: plan_de(g, x, ahora, usa) for g, x in G.items()}
    R = reserva(conteo, leer(programados, {}), ahora); av = []
    secos = [x["canal"] for ruta, x in R.items() if x["dias"] < 1 and grupos.get(CANALES[ruta][0], {}).get("plan") == "C"]
    if secos: av.append({"clave": "canal_seco", "texto": "Sin reels listos y sin poder hacer nuevos: " + ", ".join(secos) + ". " + "; ".join(sorted({NOMBRE.get(p.get("causa"), "") for p in grupos.values() if p["plan"] == "C"})) + "."})
    P = {"cuando": time.strftime("%Y-%m-%d %H:%M", time.gmtime(ahora - 5 * 3600)) + " (Bogotá)", "version": V, "grupos": grupos, "avisos": av}
    if P["version"].get("mala"): av.append({"clave": "version_vieja", "texto": "El último cambio del programa se dañó. La fábrica sigue con la versión anterior; Claude revisa el cambio."})
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".nuevo", "w", encoding="utf-8") as a: json.dump(P, a, ensure_ascii=False, indent=1)
    os.replace(f + ".nuevo", f)
    with open(os.path.join(videos, "TABLERO.md"), "w", encoding="utf-8") as a: a.write(tablero(P, R, conteo, L, ahora))
    return P, R


LUZ = {"A": "🟢", "B": "🟡", "C": "🔴"}
def tablero(P, R, conteo, L, ahora):
    hoy = [r for r in L if ahora - r["ts"] < 86400]; c = collections.Counter()
    for r in hoy: c.update(r.get("causas") or {causa_de_tanda(r): 1} if not r.get("hechos") else r.get("causas") or {})
    o = ["# Tablero de la fábrica", "", P["cuando"], "", f"Últimas 24 horas: **{sum(r.get('hechos', 0) for r in hoy)} reels terminados** de {sum(r.get('armados', 0) for r in hoy)} intentos, en {len(hoy)} tandas.", "", "## Reserva", ""]
    o += [f"- {'🟢' if x['dias'] >= META_DIAS else '🟡' if x['dias'] >= 2 else '🔴'} **{x['canal']}:** {x['dias']} días ({x['programados']} programados y {x['terminados']} terminados)." for x in R.values()]
    fb = conteo.get("facebook_reserva") or {}
    if fb: o.append("- Facebook, en espera de salir: " + ", ".join(f"{k} {v}" for k, v in fb.items()) + ".")
    o += ["", "## Cada grupo", ""] + [f"- {LUZ[p['plan']]} **{g}:** plan {p['plan']}" + (f", {p['ceros']} tandas seguidas en 0: {NOMBRE.get(p['causa'], p['causa'])}; {p.get('nota', '')}." if p["ceros"] else ".")
                                       + (" Espera hasta " + time.strftime("%d %b %H:%M", time.gmtime(p["pausa_hasta"] - 5 * 3600)) + "." if p.get("pausa_hasta") else "") for g, p in sorted(P["grupos"].items())]
    if c: o += ["", "## Motivos de hoy", ""] + [f"- {NOMBRE.get(k, k)}: {n}" for k, n in c.most_common()]
    v = P["version"]; o += ["", "## Programa", "", "🔴 Trabaja con la versión anterior: la última se dañó." if v.get("mala") else "🟢 Trabaja con la última versión."]
    dif = L[0].get("distintas") if L else ""
    if dif: o += ["", f"🟡 Hay cambios que no están en los dos repos: {dif}."]
    if next((r["inspector"] for r in L if r.get("inspector")), "si") == "no": o += ["", "🔴 El inspector de voz no está corriendo."]
    return "\n".join(o) + "\n"


# ---------- volver solo a la última versión buena ----------
def sano(raiz):
    """¿El código abre? Revisa que cada programa se pueda leer y que las piezas principales carguen."""
    F = sorted(glob.glob(os.path.join(raiz, "motor", "*.py")) + glob.glob(os.path.join(raiz, "calidad", "*.py")))
    r = subprocess.run([sys.executable, "-m", "py_compile", *F], capture_output=True, text=True)
    if r.returncode == 0:
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'motor'); import piloto, hacer_reel, fondos, parecidos"], cwd=raiz, capture_output=True, text=True, timeout=180)
    return "" if r.returncode == 0 else (r.stderr.strip().splitlines() or ["no abre"])[-1][:160]


def murio(raiz, registro):
    """La tanda se cayó sin dejar su conteo: se anota igual, para que no parezca que no pasó nada."""
    n = os.environ.get("GITHUB_RUN_ID", "local"); d = os.path.join(raiz, "temas", "conteo_armado")
    if glob.glob(os.path.join(d, f"*_{n}.json")): return
    try: t = open(registro, encoding="utf-8", errors="replace").read()[-6000:]
    except Exception: t = ""  # noqa: BLE001
    c = "codigo_roto" if CODIGO.search(t) else causa(1, t); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, time.strftime("%Y-%m-%d", time.gmtime(time.time() - 5 * 3600)) + f"_{n}.json"), "w") as a:
        json.dump({"armados": 0, "hechos": 0, "causas": {c: 1}, "paginas": os.environ.get("PAGINAS_ROTACION", ""), "ts": int(time.time()), "sha": os.environ.get("SHA_CODIGO", ""), "murio": True}, a)
    print("La tanda se cayó:", c)


def poner(codigo, raiz):
    for d in ("motor", "calidad"):
        for f in glob.glob(os.path.join(codigo, "fabrica", d, "*.py")): shutil.copy(f, os.path.join(raiz, d))


def distintos(raiz, codigo):
    """Programas que cambiaron en un repo y no en el otro (28-dic: un cambio pedido por el dueño llevaba días sin correr por esto)."""
    igual = lambda a, b: open(a, "rb").read() == open(b, "rb").read()
    return sorted(os.path.basename(p) for d in ("motor", "calidad") for p in glob.glob(os.path.join(codigo, "fabrica", d, "*.py"))
                  if os.path.exists(os.path.join(raiz, d, os.path.basename(p))) and not igual(p, os.path.join(raiz, d, os.path.basename(p))))


def preparar(raiz, codigo):
    g = lambda *c: subprocess.run(["git", "-C", codigo, *c], capture_output=True, text=True)
    sha = g("rev-parse", "HEAD").stdout.strip(); V = leer(os.path.join(raiz, "temas", "plan_actual.json"), {}).get("version", {}); usa = sha
    dif = distintos(raiz, codigo); print("Copias distintas:", " ".join(dif) or "ninguna")
    poner(codigo, raiz); mal = "marcada como dañada" if V.get("mala") == sha else sano(raiz)
    if mal:
        b = V.get("buena", ""); print("VERSIÓN DAÑADA:", mal)
        if re.fullmatch(r"[0-9a-f]{40}", b) and b != sha:
            g("fetch", "-q", "--depth", "1", "origin", b)
            if g("checkout", "-q", b, "--", "fabrica").returncode == 0:
                poner(codigo, raiz); mal = sano(raiz)
                if not mal: usa = b; print("Uso la última versión buena:", b[:7])
        else: print("No tengo otra versión buena anotada.")
    e = os.environ.get("GITHUB_ENV")
    if e:
        with open(e, "a") as a: a.write(f"SHA_CODIGO={usa}\nCOPIAS_DISTINTAS={' '.join(dif)}\n")
    print("Código listo:", usa[:7] if usa else "?"); return usa, mal


if __name__ == "__main__":
    o = sys.argv[1] if len(sys.argv) > 1 else ""
    if o == "preparar": sys.exit(1 if preparar(sys.argv[2], sys.argv[3])[1] else 0)
    if o == "murio": murio(sys.argv[2], sys.argv[3]); sys.exit(0)
    if o == "decidir":
        P, R = decidir(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "")
        for g, p in P["grupos"].items(): print("PLAN", p["plan"], g, p.get("causa", ""), p["ceros"])
        s = os.environ.get("GITHUB_OUTPUT")
        if s:
            with open(s, "a") as a:
                for ruta, x in R.items(): a.write(f"cubre_{ruta}={x['programados'] + x['terminados']}\n")
                a.write("en_pausa=" + ";".join(g for g, p in P["grupos"].items() if p.get("pausa_hasta")) + "\n")
        print("RESERVA", {x["canal"]: x["dias"] for x in R.values()}); sys.exit(0)
    sys.exit(__doc__)
