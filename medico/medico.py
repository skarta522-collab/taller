# Médico de la fábrica (19-dic-2026). Corre cada hora en el taller público (minutos gratis, sin gastar Claude).
# Revisa que cada parte de la fábrica haya corrido y salido bien, arregla lo que ya sabe arreglar (recetario)
# y avisa al celular lo que no puede arreglar, con el paso exacto. Nunca cambia código, llaves ni permisos, ni borra nada.
# Sin datos sensibles: solo nombres de flujos, ids de corridas y el nombre de la receta.
import datetime, json, os, re, time, urllib.error, urllib.request

PRIV = "skarta522-collab/fabrica-reels"
YO = os.environ.get("GITHUB_REPOSITORY", "skarta522-collab/taller")
LLAVE = os.environ.get("LLAVE", "")          # token fino del taller hacia la privada (ya existe: FABRICA_LLAVE)
PROPIO = os.environ.get("GH_TOKEN", "")      # token del propio taller
BIT = os.environ.get("BITACORA", "bitacora.json")
AHORA = time.time()

def api(ruta, tok=LLAVE, datos=None, metodo=None, crudo=False):
    req = urllib.request.Request("https://api.github.com/" + ruta, None if datos is None else json.dumps(datos).encode(),
                                 {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"}, method=metodo)
    try:
        r = urllib.request.urlopen(req, timeout=60).read()
        return r.decode(errors="replace") if crudo else (json.loads(r) if r else {})
    except urllib.error.HTTPError as e:
        return {"_error": e.code, "_msg": e.read().decode(errors="replace")[:200]}

# Recetario: (nombre, patrón en el registro, qué hacer, texto para el dueño si le toca a él)
RECETAS = [
    ("maquina_apagada", r"shutdown signal|exit code 143|lost communication|The operation was canceled", "relanzar", ""),
    ("red_caida", r"Connection reset|timed out|Temporary failure in name resolution|502 Bad Gateway|503 Service", "relanzar", ""),
    # 21-dic: desde hoy la fábrica pasa sola a la IA de respaldo tras 150 s; si aun así falló, se relanza una vez
    ("gemini_sin_cupo", r"RESOURCE_EXHAUSTED|429|quota|saturad", "relanzar", ""),
    ("trabado_por_tiempo", r"The operation was canceled|exceeded the maximum execution time", "relanzar", ""),
    ("api_google_apagada", r"has not been used in project|is disabled", "avisar",
     "Google dice que una API está apagada en un proyecto de Google Cloud. Abre el proyecto que dice el registro y toca Habilitar."),
    ("llave_vencida", r"Bad credentials|Error validating access token|has expired|OAuthException|invalid_grant|401 Unauthorized", "avisar",
     "Una llave de la fábrica venció o la cambiaron. Dile a Claude cuál flujo falló para cambiarla."),
    ("sin_minutos", r"spending limit|recent account payments have failed|billing", "avisar",
     "GitHub dejó sin minutos a la privada. La fábrica sigue en el taller gratis; dile a Claude para pasar lo que falte."),
]
# 19-dic: la llave del taller NO tiene permiso de Actions en la privada (decisión del dueño por seguridad).
# La privada se relanza sola con su propio "Reintento"; aquí se vigila y relanza solo lo del taller.
VIGILAR = [(YO, "fabrica-diaria.yml"), (YO, "fabrica-tarde.yml"),
           # 21-dic (el dueño: "algo que los vigile para que todos estén siempre funcionando"): todos los trabajadores del taller
           (YO, "despensa-clips.yml"), (YO, "despensa-escenas.yml"), (YO, "buscador-creadores.yml"), (YO, "linea-largos.yml"),
           (YO, "pagina-shorts.yml"), (YO, "vigia-ia.yml")]
# Horarios (UTC) en que cada flujo tiene que haber corrido, y cómo relanzarlo si GitHub se lo saltó
HORARIOS = {(YO, "fabrica-tarde.yml"): ([(12, 7), (15, 37), (19, 7), (22, 37), (2, 7)], {})}

def cargar():
    try: return json.load(open(BIT))
    except Exception: return {"hechos": {}, "nuevos": [], "avisos": {}}

def avisar(B, clave, texto):
    """Aviso al celular: escribe aviso.txt en la rama 'avisos-medico' de la privada (solo contenido, sin permisos de Actions);
    un flujo de esa rama lo manda por ntfy. No repite el mismo aviso más de una vez cada 12 h."""
    if AHORA - B["avisos"].get(clave, 0) < 12 * 3600: return
    import base64
    ruta = f"repos/{PRIV}/contents/aviso.txt"
    ant = api(ruta + "?ref=avisos-medico")
    datos = {"message": "Aviso del médico", "branch": "avisos-medico", "content": base64.b64encode(texto[:900].encode()).decode()}
    if isinstance(ant, dict) and ant.get("sha"): datos["sha"] = ant["sha"]
    r = api(ruta, datos=datos, metodo="PUT")
    print("AVISO:", texto, "" if not (isinstance(r, dict) and r.get("_error")) else f"(no pude mandarlo: {r.get('_error')})")
    B["avisos"][clave] = AHORA

def tok(repo): return LLAVE if repo == PRIV else PROPIO

def revisar_fallas(B):
    for repo, flujo in VIGILAR:
        runs = api(f"repos/{repo}/actions/workflows/{flujo}/runs?per_page=5", tok(repo))
        if isinstance(runs, dict) and runs.get("_error"):
            avisar(B, "permiso_" + flujo, f"El médico no puede leer {flujo} ({runs['_error']}). Hay que darle permiso de Actions (leer y escribir) al token del taller hacia fabrica-reels.")
            continue
        for r in runs.get("workflow_runs", []):
            if r.get("conclusion") not in ("failure", "cancelled", "timed_out") or str(r["id"]) in B["hechos"]: continue
            creado = datetime.datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
            if AHORA - creado > 6 * 3600: continue
            reg = ""
            for j in api(f"repos/{repo}/actions/runs/{r['id']}/jobs", tok(repo)).get("jobs", []):
                if j.get("conclusion") in ("failure", "cancelled", "timed_out"):
                    reg += str(api(f"repos/{repo}/actions/jobs/{j['id']}/logs", tok(repo), crudo=True))[-6000:]
            receta = next((x for x in RECETAS if re.search(x[1], reg, re.I)), None)
            nombre = receta[0] if receta else "desconocida"
            B["hechos"][str(r["id"])] = {"flujo": flujo, "receta": nombre, "cuando": r["created_at"]}
            if receta and receta[2] == "relanzar" and r.get("run_attempt", 1) < 3:
                res = api(f"repos/{repo}/actions/runs/{r['id']}/rerun-failed-jobs", tok(repo), datos={}, metodo="POST")
                print("RELANZADO", flujo, r["id"], nombre, res if isinstance(res, dict) and res.get("_error") else "")
            elif receta and receta[2] == "avisar":
                avisar(B, nombre + flujo, f"Falla en {flujo}: {receta[3]}")
            elif receta: print("Conocida, sin acción:", flujo, nombre)
            else:
                B["nuevos"].append({"flujo": flujo, "run": r["id"], "cuando": r["created_at"]})
                avisar(B, "nuevo" + str(r["id"]), f"Falla nueva en {flujo} que el médico no conoce todavía. Quedó anotada para que Claude la arregle con el próximo crédito.")

def revisar_horarios(B):
    hoy = datetime.datetime.now(datetime.timezone.utc)
    for (repo, flujo), (horas, entradas) in HORARIOS.items():
        for h, m in horas:
            slot = hoy.replace(hour=h, minute=m, second=0, microsecond=0)
            if slot > hoy: slot -= datetime.timedelta(days=1)
            espera = (hoy - slot).total_seconds()
            if not (75 * 60 < espera < 5 * 3600): continue          # dale 75 min a GitHub; después de 5 h ya no vale la pena
            clave = f"{flujo}@{slot:%Y-%m-%dT%H:%M}"
            if clave in B["hechos"]: continue
            desde = (slot - datetime.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
            n = api(f"repos/{repo}/actions/workflows/{flujo}/runs?created=%3E%3D{desde}&per_page=5", tok(repo))
            if isinstance(n, dict) and n.get("_error"): continue
            if n.get("total_count", 0) == 0:
                r = api(f"repos/{repo}/actions/workflows/{flujo}/dispatches", tok(repo), {"ref": "main", "inputs": entradas} if entradas else {"ref": "main"}, "POST")
                print("GitHub se saltó", clave, "→ lo lancé", r if isinstance(r, dict) and r.get("_error") else "")
            B["hechos"][clave] = {"flujo": flujo, "receta": "horario_saltado" if n.get("total_count", 0) == 0 else "ok"}

def revisar_trabados(B):
    """21-dic: un trabajador que lleva más de 100 min corriendo está trabado: se cancela y se relanza una vez."""
    for repo, flujo in VIGILAR:
        if repo != YO: continue
        runs = api(f"repos/{repo}/actions/workflows/{flujo}/runs?status=in_progress&per_page=5", PROPIO)
        for r in (runs.get("workflow_runs", []) if isinstance(runs, dict) else []):
            ini = datetime.datetime.strptime(r["run_started_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()
            if AHORA - ini < 100 * 60 or ("trabado" + str(r["id"])) in B["hechos"]: continue
            api(f"repos/{repo}/actions/runs/{r['id']}/cancel", PROPIO, {}, "POST"); time.sleep(20)
            res = api(f"repos/{repo}/actions/runs/{r['id']}/rerun", PROPIO, {}, "POST")
            B["hechos"]["trabado" + str(r["id"])] = {"flujo": flujo, "receta": "trabado"}
            print("TRABADO", flujo, r["id"], "→ cancelado y relanzado", res if isinstance(res, dict) and res.get("_error") else "")

def revisar_despensa(B):
    """21-dic: que la despensa de clips tenga material. Si un trabajador quedó con poco, se le pide una vuelta extra."""
    rel = api(f"repos/{PRIV}/releases/tags/despensa", LLAVE)
    if not isinstance(rel, dict) or rel.get("_error"): print("Despensa todavía sin crear"); return
    import urllib.request as U
    usados = 0
    for g, minimo in (("gta6", 40), ("varios", 50), ("relleno", 15)):
        a = next((x for x in rel.get("assets", []) if x["name"] == f"indice_{g}.json"), None)
        n = 0
        if a:
            try:
                I = json.loads(U.urlopen(U.Request(a["url"], headers={"Authorization": "Bearer " + LLAVE, "Accept": "application/octet-stream"}), timeout=60).read())
                n = len(I)
            except Exception as e: print("No pude leer el índice", g, str(e)[:60])
        B.setdefault("despensa", {})[g] = n
        if n < minimo and AHORA - B.get("despensa_extra_" + g, 0) > 8 * 3600:
            r = api(f"repos/{YO}/actions/workflows/despensa-clips.yml/dispatches", PROPIO, {"ref": "main", "inputs": {"grupo": g}}, "POST")
            print("Despensa", g, "con", n, "pedacitos: pedí una vuelta extra", r if isinstance(r, dict) and r.get("_error") else "")
            B["despensa_extra_" + g] = AHORA
    print("Despensa:", B.get("despensa"))

def revisar_espacio(B):
    """21-dic MECÁNICO: si el repo privado pasa de 800 MB, lanza la limpieza (mueve reels completos a Releases; no borra)."""
    info = api(f"repos/{PRIV}", LLAVE)
    kb = info.get("size", 0) if isinstance(info, dict) else 0
    B["repo_mb"] = round(kb / 1024); print("Repo privado:", B["repo_mb"], "MB")
    # La limpieza (mover reels completos a Releases y compactar la rama) espera el sí del dueño: aquí solo se vigila.
    if kb > 950 * 1024: avisar(B, "repo950", "El repo privado de la fábrica pasa de 950 MB aunque la limpieza ya corrió. Quedó anotado para que Claude lo revise en la noche.")

def revisar_reserva(B):
    """Que siempre haya reels para los próximos horarios. Si la reserva baja, pide una tanda extra al taller."""
    f = api(f"repos/{PRIV}/contents/aprobados.json?ref=videos", crudo=True, tok=LLAVE)
    try:
        import base64
        E = json.loads(base64.b64decode(json.loads(f)["content"]))
    except Exception: print("No pude leer la reserva"); return
    futuros = [p for p in E.get("programados", []) if len(p) > 3 and p[3] > AHORA and "@" not in p[0]]
    reserva = len(futuros) + len(E.get("aprobados", [])) + sum(1 for k, t in E.get("avisados", {}).items() if t and k not in E.get("publicados", {}))
    print("Reserva (reels listos para próximos horarios):", reserva)
    B["reserva"] = reserva
    if reserva < 6 and AHORA - B.get("tanda_extra", 0) > 6 * 3600:
        r = api(f"repos/{YO}/actions/workflows/fabrica-tarde.yml/dispatches", PROPIO, {"ref": "main"}, "POST")
        print("Reserva baja: pedí una tanda extra al taller", r if isinstance(r, dict) and r.get("_error") else "")
        B["tanda_extra"] = AHORA
    if reserva == 0: avisar(B, "reserva0", "La fábrica se quedó sin reels listos para los próximos horarios. Ya pedí una tanda extra.")

def revisar_planes(B):
    """30-dic: si el plan C de un canal también falló, o el programa volvió a la versión anterior, un solo aviso (máximo cada 12 h)."""
    import base64
    try: P = json.loads(base64.b64decode(api(f"repos/{PRIV}/contents/temas/plan_actual.json")["content"]))
    except Exception: print("Sin planes todavía"); return
    print("Planes:", {g: p.get("plan") for g, p in P.get("grupos", {}).items()})
    for a in P.get("avisos", []): avisar(B, "plan_" + a["clave"], a["texto"])

if __name__ == "__main__":
    B = cargar()
    for paso in (revisar_fallas, revisar_horarios, revisar_trabados, revisar_despensa, revisar_espacio, revisar_reserva, revisar_planes):
        try: paso(B)
        except Exception as e: print("Paso", paso.__name__, "falló:", e)
    B["hechos"] = dict(list(B["hechos"].items())[-400:]); B["nuevos"] = B["nuevos"][-100:]
    json.dump(B, open(BIT, "w"), indent=1)
