"""21-dic (idea del dueño: "un trabajador que se encargue de ir escogiendo los videos e ir descargándolos", luego "unos 3 o 4
trabajadores ... según las fuentes"). DESPENSA DE CLIPS: cuatro trabajadores que bajan, cortan y etiquetan material ANTES de
cada tanda, para que la fábrica no pierda su tiempo buscando y bajando, y para que lo que se ve coincida con lo que dice el
narrador (cada pedacito lleva etiquetas: juego, lugar, acción, objeto, vehículo, hora del día).

    python3 motor/despensa_clips.py gta6      GTA 6: tráilers oficiales, creadores con permiso (Ftug), sus clips de Xbox
    python3 motor/despensa_clips.py varios    otros juegos: creadores con permiso, editoras que dejan, sus clips de Xbox
    python3 motor/despensa_clips.py relleno   relleno, dormir y series: Pexels, Pixabay (con llave), NASA, Prelinger
    (el cuarto, escenas propias con IA y movimiento 3D, es motor/escenas.py: ya existía y ahora tiene su propio horario)

Dónde guarda: en la Release PRIVADA "despensa" de fabrica-reels (nunca en el taller público: varios creadores prohíben
resubir sus videos). Cada pedacito es un .mp4 corto; el índice de cada trabajador es indice_<grupo>.json en la misma Release,
así los cuatro no chocan. Tope de espacio por trabajador; borra primero lo ya usado y lo más viejo.
Los clips propios de Xbox no se vuelven a subir: el índice apunta a la rama privada clips-xbox y solo guarda las etiquetas.
"""
import base64, hashlib, json, os, random, re, subprocess, sys, time, urllib.parse, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
REPO = os.environ.get("FABRICA_REPO", "skarta522-collab/fabrica-reels")
TAG = "despensa"
TRAB = os.path.join(RAIZ, "trabajo", "_despensa")
GTA = "Grand Theft Auto VI"
SEG = float(os.environ.get("DESPENSA_SEG", "6"))                    # segundos de cada pedacito
TOPE_MB = {"gta6": 1500, "varios": 3000, "relleno": 800}           # espacio máximo de cada trabajador
META = {"gta6": 350, "varios": 450, "relleno": 80}                  # 24-dic: más stock (antes 160/220); la Release aguanta 1000 archivos
if os.environ.get("DESPENSA_META"): META = {k: int(os.environ["DESPENSA_META"]) for k in META}  # 23-dic: a pedido, más stock
PROPIOS_MAX = int(os.environ.get("DESPENSA_PROPIOS", "2"))            # clips propios por vuelta (a pedido, todos los nuevos)
VENTA_NO = ("microsoft", "rockstar")                                  # editoras que no van en páginas que venden


def archive():
    """23-dic: fuentes con permiso y descarga directa de archive.org (temas/fuentes_archive.json). Se baja un tramo de
    10 min por vez (#ss=), sin sonido y sin bordes (logos, nombres de jugadores, minimapa)."""
    try: D = json.load(open(os.path.join(RAIZ, "temas", "fuentes_archive.json")))["fuentes"]
    except Exception: return []  # noqa: BLE001
    out = []
    for x in D:
        c = re.findall(r'"([^"]+)"', x.get("credito", ""))
        cred = (c[0] + " (editado)") if c else "Gameplay de uso libre: " + x["id"] + " (archive.org)"
        if "CC BY" in x.get("licencia", ""): cred += " · " + x.get("licencia")
        no_venta = any(e in x.get("editora", "").lower() for e in VENTA_NO)
        for a in x.get("archivos", []):
            # 28-dic: TODOS los tramos de cada archivo largo (antes uno por día: de 28 horas solo se aprovechaba una parte)
            for ss in range(int(a.get("desde", 0)), max(int(a.get("segundos", 600)) - 60, 1), 600):
                out.append((a["url"] + f"#ss={ss}", a["juego"], x["id"] + " " + a["url"].rsplit("/", 1)[-1][:60], cred, False, no_venta))
    return out
POR_FUENTE = int(os.environ.get("DESPENSA_POR_FUENTE", "10"))
MAX_FUENTES = int(os.environ.get("DESPENSA_FUENTES", "12"))
VIEJO_DIAS = 10                                                     # lo usado se borra a los 3 días


def token():
    return os.environ.get("DESPENSA_TOKEN") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""


def api(ruta, metodo="GET", datos=None, sube=None, tipo="application/json"):
    url = ruta if ruta.startswith("http") else "https://api.github.com/repos/" + REPO + ruta
    h = {"Authorization": "Bearer " + token(), "Accept": "application/vnd.github+json", "User-Agent": "fabrica-despensa"}
    cuerpo = None
    if sube is not None: cuerpo = sube; h["Content-Type"] = tipo
    elif datos is not None: cuerpo = json.dumps(datos).encode(); h["Content-Type"] = "application/json"
    r = urllib.request.urlopen(urllib.request.Request(url, cuerpo, h, method=metodo), timeout=300)
    t = r.read()
    return json.loads(t) if t and t[:1] in b"[{" else t


def release():
    try: return api("/releases/tags/" + TAG)
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
        return api("/releases", "POST", {"tag_name": TAG, "name": "Despensa de clips (privada)", "draft": False, "prerelease": True,
                                         "body": "Material cortado y etiquetado para la fábrica. Privado: no resubir."})


def bajar_asset(a, destino):
    h = {"Authorization": "Bearer " + token(), "Accept": "application/octet-stream", "User-Agent": "fabrica-despensa"}
    with urllib.request.urlopen(urllib.request.Request(a["url"], headers=h), timeout=300) as r, open(destino, "wb") as o:
        o.write(r.read())


def release_libre():
    """28-dic: una Release aguanta 1000 archivos y la despensa ya tiene más de 900: lo nuevo va a la primera con campo."""
    for i in range(1, 6):
        tag = TAG if i == 1 else f"{TAG}-{i}"
        try: R = api("/releases/tags/" + tag)
        except urllib.error.HTTPError as e:
            if e.code != 404: raise
            return api("/releases", "POST", {"tag_name": tag, "name": f"Despensa de clips {i} (privada)", "draft": False, "prerelease": True,
                                             "body": "Material cortado y etiquetado para la fábrica. Privado: no resubir."})
        if len(R.get("assets", [])) < 900: return R
    return R


_ACT = {}


def archivos():
    """Todos los pedacitos guardados, de todas las Releases de la despensa: {nombre: archivo}."""
    if not _ACT:
        for i in range(1, 6):
            try: R = api("/releases/tags/" + (TAG if i == 1 else f"{TAG}-{i}"))
            except urllib.error.HTTPError as e:
                if e.code == 404: break
                raise
            _ACT.update({a["name"]: a for a in R.get("assets", [])})
    return _ACT


def subir_asset(R, nombre, archivo, tipo="video/mp4"):
    for a in R.get("assets", []):
        if a["name"] == nombre: api(a["url"], "DELETE")
    up = R["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(nombre)
    return api(up, "POST", sube=open(archivo, "rb").read(), tipo=tipo)


def leer_indice(grupo, R=None, estricto=False):
    """Índice de un trabajador (lista de pedacitos). Lo usan también fondos.py y el planificador."""
    R = R or release()
    a = next((x for x in R.get("assets", []) if x["name"] == f"indice_{grupo}.json"), None)
    if not a: return []
    f = os.path.join(TRAB if os.path.isdir(TRAB) else "/tmp", f"_ind_{grupo}.json")
    bajar_asset(a, f)
    try: return json.load(open(f))
    except Exception:  # noqa: BLE001
        if estricto: raise
        return []


# ---------------------------------------------------------------- etiquetas (lo que se ve en cada pedacito)
ETIQ = """Eres el catalogador de una fábrica de reels de videojuegos. Te paso FOTOS de pedacitos de video del juego JUEGO
(título del video de origen: TITULO). Para cada foto, en orden, di lo que se ve. Devuelve SOLO JSON: una lista con un objeto por
foto: {"lugar": "dónde (ciudad, playa, pantano, garaje, tienda, mar, interior...)", "accion": "qué pasa (conduce, dispara,
nada, bucea, baila, roba, explora, pelea, menú, mapa...)", "objeto": "objeto principal (caja fuerte, oro, arma, dinero...)",
"vehiculo": "vehículo si hay (lancha, moto, auto deportivo...) o vacío", "hora": "día, atardecer o noche",
"palabras": ["5 a 8 palabras clave en español para buscar esta toma"], "sirve": true o false (false si es menú, pantalla negra,
logo, texto grande o cinemática suelta)}"""


def _fotos(clips):
    out = []
    for c in clips:
        j = c["archivo"] + ".jpg"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(SEG / 2), "-i", c["archivo"], "-frames:v", "1", "-vf", "scale=384:-2", j], check=False)
        out.append(base64.b64encode(open(j, "rb").read()).decode() if os.path.exists(j) else "")
    return out


def etiquetar(clips, juego, titulo):
    """Mira una foto de cada pedacito con Gemini (o GLM visión de respaldo). Si ninguna IA responde, quedan las palabras del título."""
    if not clips: return
    fotos = _fotos(clips)
    prompt = ETIQ.replace("JUEGO", juego or "varios").replace("TITULO", titulo[:120])
    res = None
    for n in ("GEMINI_API_KEY",):  # 21-dic: la llave 2 ya no tiene plan gratis
        k = os.environ.get(n, "").strip()
        if not k or res: continue
        partes = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/jpeg", "data": f}} for f in fotos if f]
        try:
            req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/" + os.environ.get("ETIQUETAS_MODELO", "gemini-flash-lite-latest") + ":generateContent?key=" + k,
                                         json.dumps({"contents": [{"parts": partes}], "generationConfig": {"responseMimeType": "application/json"}}).encode(),
                                         {"Content-Type": "application/json"})
            t = json.load(urllib.request.urlopen(req, timeout=120))["candidates"][0]["content"]["parts"][0]["text"]
            res = json.loads(t)
        except Exception as e: print("Etiquetas: Gemini no respondió:", str(e)[:80])  # noqa: BLE001
    if res is None and os.environ.get("GLM_API_KEY", "").strip():
        try:
            cont = [{"type": "text", "text": prompt + "\nResponde SOLO con el JSON."}] + \
                   [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + f}} for f in fotos if f]
            req = urllib.request.Request("https://api.z.ai/api/paas/v4/chat/completions",
                                         json.dumps({"model": "glm-4.6v-flash", "messages": [{"role": "user", "content": cont}]}).encode(),
                                         {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["GLM_API_KEY"].strip()})
            t = json.load(urllib.request.urlopen(req, timeout=150))["choices"][0]["message"]["content"]
            t = re.sub(r"<think>.*?</think>", "", t, flags=re.S); res = json.loads(t[t.find("["): t.rfind("]") + 1])
        except Exception as e: print("Etiquetas: GLM no respondió:", str(e)[:80])  # noqa: BLE001
    base = [w for w in re.sub(r"[^\w ]", " ", titulo.lower()).split() if len(w) > 3][:6]
    for i, c in enumerate(clips):
        e = res[i] if isinstance(res, list) and i < len(res) and isinstance(res[i], dict) else {}
        c["etiquetas"] = {x: e.get(x, "") for x in ("lugar", "accion", "objeto", "vehiculo", "hora")}
        c["palabras"] = [str(w).lower() for w in (e.get("palabras") or [])][:10] + base
        c["sirve"] = e.get("sirve", True) is not False
        c["ia"] = bool(e)


# ---------------------------------------------------------------- examen: ¿este pedacito pasaría el control del reel?
MOMENTOS = (0.7, 1.9, 3.1, 4.3)


def examinar(f):
    """1-ene: las mismas preguntas de fondos.elegir, pero al guardar: ¿se ve claro?, ¿tiene letras encima? Y guarda su huella,
    para no contar como libre una toma que ya salió (el mismo tráiler está en varias tiendas)."""
    import fondos
    luz = [fondos._luz(f, t) for t in MOMENTOS]
    if sum(1 for x in luz if x < 24) >= 2: return {"apto": False, "motivo": "oscuro"}
    if fondos._cartel(f, 1.9) and fondos._cartel(f, 4.3): return {"apto": False, "motivo": "letras"}
    return {"apto": True, "h": [fondos.huella(f, t) for t in MOMENTOS]}


def repasar(I, minutos=18):
    """Examina de a poco lo guardado antes del 1-ene (no tenía examen). Devuelve cuántos no servían."""
    t0, n, malos = time.time(), 0, 0
    for x in [x for x in I if "apto" not in x]:
        if time.time() - t0 > minutos * 60: break
        f = os.path.join(TRAB, "rep_" + x["id"] + ".mp4")
        try: bajar_pedacito(x, f); x.update(examinar(f)); n += 1; malos += not x["apto"]
        except Exception as e: print("No pude repasar un pedacito:", str(e)[:80])  # noqa: BLE001
        for g in (f, f + ".src.mp4"):
            if os.path.exists(g): os.remove(g)
    print(f"DESPENSA repaso: {n} examinados, {malos} no servían, faltan {sum(1 for x in I if 'apto' not in x)}")
    return malos


# ---------------------------------------------------------------- cortar
def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def cortar(fuente, f, ya, n=POR_FUENTE, propio=False, gastados=()):
    """Corta hasta n pedacitos de SEG segundos repartidos en los tramos buenos (sin logos, negro ni partes quietas)."""
    import fondos
    d = dur(f); tramos = fondos.partes(f, d, propio)
    cand = []
    for a, b in tramos:
        x = a
        while x + SEG <= b: cand.append(round(x, 1)); x += SEG * (1.0 if "archive.org/" in fuente else 1.5)  # 28-dic: pedacitos seguidos, sin pisarse
    random.Random(fuente).shuffle(cand)
    out = []
    for s in cand[: n * 3]:  # 28-dic: al azar por todo el tramo (al ordenarlos salía siempre el comienzo)
        if len(out) >= n: break
        if any(abs(s - y) < SEG for y in ya.get(fuente, [])): continue
        nombre = hashlib.md5(f"{fuente}|{s}".encode()).hexdigest()[:12]
        if nombre in gastados: continue  # ya salió en un reel y se borró: no se vuelve a guardar
        dst = os.path.join(TRAB, nombre + ".mp4")
        if propio:  # sus clips: no se vuelven a subir, solo se etiquetan
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s), "-i", f, "-t", str(SEG), "-vf", "scale=-2:360", "-c:a", "aac", dst], check=False)
        elif "archive.org/" in fuente:  # 23-dic: sin el sonido original y sin bordes (logos, nombres, minimapa)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s), "-i", f, "-t", str(SEG), "-vf", "crop=iw*0.80:ih*0.74:iw*0.10:ih*0.14,scale=-2:720,fps=30",
                            "-af", "volume=0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", dst], check=False)
        else:
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s), "-i", f, "-t", str(SEG), "-vf", "scale=-2:720,fps=30",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", dst], check=False)
        if os.path.exists(dst) and os.path.getsize(dst) > 20000:
            out.append({"id": nombre, "archivo": dst, "fuente": fuente, "a": s, "b": round(s + SEG, 1), "propio": propio})
    return out


# ---------------------------------------------------------------- de dónde sale cada trabajador
def juegos_pedidos():
    """Juegos de los guiones que esperan en la cola (lo que la fábrica va a necesitar los próximos días)."""
    return list(pedidos())


def pedidos():
    """28-dic: {juego: pedacitos que faltan para armar todos sus guiones}, contando por idioma (cada canal usa el clip una vez)."""
    import parecidos, stock
    J = {}
    for x in os.listdir(os.path.join(RAIZ, "reels", "cola")) if os.path.isdir(os.path.join(RAIZ, "reels", "cola")) else []:
        try: C = json.load(open(os.path.join(RAIZ, "reels", "cola", x)))
        except Exception: continue  # noqa: BLE001
        j = C.get("juego") or (GTA if "gta6" in x else "")
        if not j: continue
        yt = parecidos.es_youtube(C); k = (parecidos.idioma_de(C.get("clave", ""), C) if yt else "fb", yt)
        J.setdefault(j, {}); J[j][k] = J[j].get(k, 0) + stock.necesita(C)
    return {j: max(d.values()) for j, d in sorted(J.items(), key=lambda t: -max(t[1].values()))}


def clips_xbox():
    try:
        import candado
        return json.loads(candado.de_rama("clips-xbox", "clips.json") or "[]")
    except Exception: return []  # noqa: BLE001


def fuentes_de(grupo):
    """Lista de (url, juego, titulo, credito, propio) para este trabajador, de lo más valioso a lo menos."""
    import fuentes, temas_auto
    out = []
    es_gta = lambda j: "grand theft auto vi" in (j or "").lower() or "gta 6" in (j or "").lower() or (j or "").lower().strip() in ("gta vi", "gta6")
    if grupo in ("gta6", "varios"):
        for t in archive():  # 23-dic: gameplay con permiso de archive.org
            if es_gta(t[1]) == (grupo == "gta6"): out.append(t)
        for c in clips_xbox():  # sus clips primero
            if bool(es_gta(c.get("juego"))) == (grupo == "gta6") and c.get("juego"):
                out.append(("rama:clips-xbox/" + c["archivo"], c["juego"], c.get("titulo") or c["archivo"], "Gameplay propio grabado en Xbox", True))
        # 22-dic (el dueño: "no quiero más reels repetitivos"): además de los juegos de la cola, juegos conocidos en rotación
        populares = ["Grand Theft Auto V", "Red Dead Redemption 2", "Forza Horizon 5", "Halo Infinite", "Minecraft", "Elden Ring",
                     "Cyberpunk 2077", "Hogwarts Legacy", "Starfield", "Diablo IV", "Sea of Thieves", "Call of Duty: Black Ops 6",
                     "Gears of War: Reloaded", "Indiana Jones and the Great Circle", "Assassin's Creed Shadows", "Resident Evil 4",
                     "Baldur's Gate 3", "DOOM: The Dark Ages", "Fallout 4", "The Witcher 3: Wild Hunt", "Ghost of Tsushima",
                     "Forza Motorsport", "Microsoft Flight Simulator 2024", "South of Midnight", "Avowed", "Clair Obscur: Expedition 33"]
        dia = int(time.time() // 86400)
        rot = [populares[(dia * 5 + i) % len(populares)] for i in range(5)]
        juegos = [GTA] if grupo == "gta6" else list(dict.fromkeys([j for j in juegos_pedidos() if not es_gta(j)] + rot))
        for j in juegos:
            for cr in fuentes.creadores_de(j):
                try:
                    r = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-end", "15", "-J", cr["canal"]], capture_output=True, text=True, timeout=120)
                    for e in json.loads(r.stdout or "{}").get("entries", [])[:15]:
                        if e.get("id"): out.append(("https://www.youtube.com/watch?v=" + e["id"], j, e.get("title") or "", cr.get("credito", ""), False))
                except Exception as e: print("Creador sin respuesta:", cr.get("nombre"), str(e)[:60])  # noqa: BLE001
            if fuentes.trailers_ok(j):
                try:
                    extra = json.load(open(os.path.join(RAIZ, "temas", "fondos_extra.json"))).get(j, [])
                except Exception: extra = []  # noqa: BLE001
                for u in extra + (temas_auto.videos_xbox_todos(j) or []) + (temas_auto.videos_steam_todos(j) or []):
                    out.append((u, j, "tráiler oficial " + j, "Tráiler oficial", False))
        if grupo == "varios":  # creadores de juegos populares aunque no haya guion todavía (Fortnite, Minecraft, CoD...)
            for cr in [c for c in fuentes.datos().get("creadores", []) if c.get("verificado") and c.get("canal") and not c.get("no_usar")]:
                if any(es_gta(x) for x in cr.get("juegos", [])): continue
                try:
                    r = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-end", "10", "-J", cr["canal"]], capture_output=True, text=True, timeout=120)
                    for e in json.loads(r.stdout or "{}").get("entries", [])[:10]:
                        t = e.get("title") or ""
                        j = next((x for x in cr.get("juegos", []) if x.split()[0] in t.lower()), (cr.get("juegos") or ["varios"])[0])
                        if e.get("id"): out.append(("https://www.youtube.com/watch?v=" + e["id"], j.title(), t, cr.get("credito", ""), False))
                except Exception as e: print("Creador sin respuesta:", cr.get("nombre"), str(e)[:60])  # noqa: BLE001
    else:  # relleno, dormir y series
        q = random.choice(["gamer playing video games", "game controller", "neon city night", "rain window", "ocean waves", "galaxy stars", "forest"])
        k = os.environ.get("PEXELS_API_KEY", "").strip()
        if k:
            try:
                r = json.load(urllib.request.urlopen(urllib.request.Request("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                    {"query": q, "per_page": 8}), headers={"Authorization": k}), timeout=30))
                for v in r.get("videos", []):
                    f = sorted([x for x in v.get("video_files", []) if (x.get("height") or 0) <= 1080], key=lambda x: -(x.get("height") or 0))
                    if f: out.append((f[0]["link"], "relleno", q, "Video de Pexels", False))
            except Exception as e: print("Pexels:", str(e)[:60])  # noqa: BLE001
        k = os.environ.get("PIXABAY_API_KEY", "").strip()
        if k:
            try:
                r = json.load(urllib.request.urlopen("https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": k, "q": q, "per_page": 8}), timeout=30))
                for v in r.get("hits", []):
                    u = (v.get("videos", {}).get("medium") or {}).get("url")
                    if u: out.append((u, "relleno", q, "Video de Pixabay", False))
            except Exception as e: print("Pixabay:", str(e)[:60])  # noqa: BLE001
        try:  # NASA: sin llave; crédito obligatorio, sin logo
            qn = random.choice(["earth from space", "nebula", "aurora", "galaxy", "moon"])
            r = json.load(urllib.request.urlopen("https://images-api.nasa.gov/search?media_type=video&q=" + urllib.parse.quote(qn), timeout=30))
            for it in r.get("collection", {}).get("items", [])[:6]:
                try:
                    L = json.load(urllib.request.urlopen(it["href"], timeout=30))
                    u = next((x for x in L if x.endswith("~mobile.mp4") or x.endswith("~small.mp4")), None)
                    if u: out.append((u.replace("http://", "https://"), "dormir", qn, "Imágenes: NASA", False))
                except Exception: pass  # noqa: BLE001
        except Exception as e: print("NASA:", str(e)[:60])  # noqa: BLE001
        try:  # Internet Archive, colección Prelinger (películas viejas; cada una dice su licencia)
            r = json.load(urllib.request.urlopen("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
                {"q": "collection:prelinger AND mediatype:movies", "fl[]": "identifier", "rows": 40, "output": "json", "sort[]": "downloads desc"}), timeout=30))
            ids = [d["identifier"] for d in r.get("response", {}).get("docs", [])]
            for i in random.sample(ids, min(3, len(ids))):
                M = json.load(urllib.request.urlopen("https://archive.org/metadata/" + i, timeout=30))
                f = next((x["name"] for x in M.get("files", []) if x["name"].endswith(".mp4")), None)
                if f: out.append((f"https://archive.org/download/{i}/{urllib.parse.quote(f)}", "series", i, "Película: Internet Archive, colección Prelinger", False))
        except Exception as e: print("Prelinger:", str(e)[:60])  # noqa: BLE001
    return out


def bajar(u, f):
    import hacer_reel
    m = re.search(r"#ss=(\d+)$", u)
    if m:  # 23-dic: archive.org: solo un tramo de 10 min, sin bajar el archivo entero
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", m.group(1), "-i", u[:m.start()], "-t", "600", "-c", "copy", f], check=True, timeout=900)
        return
    if u.startswith("rama:") or u.lower().split("?")[0].endswith((".mp4", ".mov", ".webm", ".m3u8")):
        hacer_reel.bajar_video(u, f); return
    subprocess.run(["yt-dlp", "-q", "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
                    "--download-sections", "*0-600", "-o", f, u], check=True, timeout=900)


# ---------------------------------------------------------------- trabajo de un grupo
def usados_recientes():
    """Pedacitos que ya usó algún reel (fondos.py anota "despensa:<id>")."""
    U = {}
    d = os.path.join(RAIZ, "temas", "fondos_usados")
    for n in os.listdir(d) if os.path.isdir(d) else []:
        try:
            for r in json.load(open(os.path.join(d, n))):
                if str(r.get("id", "")).startswith("despensa:"): U[r["id"][9:]] = max(U.get(r["id"][9:], 0), r.get("ts", 0))
        except Exception: pass  # noqa: BLE001
    return U


def trabajar(grupo):
    t0 = time.time(); os.makedirs(TRAB, exist_ok=True)
    R = release(); I = leer_indice(grupo, R)
    U = usados_recientes(); ahora = time.time()
    # 1) limpiar: lo usado hace más de 3 días y, si se pasa del tope, lo más viejo
    assets = archivos()
    quitar = [x for x in I if x["id"] in U and ahora - U[x["id"]] > VIEJO_DIAS * 86400]
    peso = sum(assets.get(x["id"] + ".mp4", {}).get("size", 0) for x in I) / 1e6
    resto = sorted([x for x in I if x not in quitar], key=lambda x: (x.get("apto") is not False, x.get("creado", 0)))  # primero sale lo que no sirve
    while resto and peso > TOPE_MB[grupo] * 0.9:
        x = resto.pop(0); quitar.append(x); peso -= assets.get(x["id"] + ".mp4", {}).get("size", 0) / 1e6
    for x in quitar:
        a = assets.get(x["id"] + ".mp4")
        if a:
            try: api(a["url"], "DELETE")
            except Exception: pass  # noqa: BLE001
    I = [x for x in I if x not in quitar]
    if grupo != "relleno":
        repasar(I)
        try: guardar_indice(R, grupo, I)
        except Exception as e: print("Índice no guardado tras el repaso:", str(e)[:60])  # noqa: BLE001
    libres = [x for x in I if x["id"] not in U and x.get("apto") is not False]
    # 28-dic: "llena" con clips de juegos que nadie pide dejaba a la fábrica sin material. Se mira juego por juego.
    import fuentes as _fu
    es_gta = lambda j: _fu.mismo_juego(j, GTA)
    try: quiero = {j: min(n, 90) for j, n in pedidos().items() if es_gta(j) == (grupo == "gta6")} if grupo != "relleno" else {}
    except Exception as e: quiero = {}; print("Pedidos no disponibles:", str(e)[:80])  # noqa: BLE001
    _l = lambda j: sum(1 for x in candidatos(libres, j, "es", True))  # los que de verdad pasarían el control
    _base = {j: _l(j) for j in quiero}
    hay = lambda j, extra=(): _base.get(j, 0) + sum(1 for x in extra if x.get("apto") is not False and _fu.mismo_juego(x.get("juego"), j))
    faltan = {j: n for j, n in quiero.items() if hay(j) < n}
    print("DESPENSA", grupo, "juegos de la cola sin clips suficientes:", len(faltan), "de", len(quiero))
    print(f"DESPENSA {grupo}: {len(I)} pedacitos ({len(libres)} sin usar); borré {len(quitar)}; ~{round(peso)} MB")
    if len(libres) >= META[grupo] and not faltan and not (os.path.isdir(SOL) and os.listdir(SOL)):
        print("DESPENSA", grupo, "llena: no bajo más hoy."); guardar_indice(R, grupo, I); return
    # 2) bajar, cortar y etiquetar de las fuentes que menos se han usado
    ya = {}
    for x in I: ya.setdefault(x["fuente"], []).append(x["a"])
    F = fuentes_de(grupo)
    # orden: gameplay de creadores con permiso (lo que más se parece al truco real) > sus clips > tráileres oficiales;
    # dentro de cada tipo, lo que menos se ha usado. Sus clips: máximo 2 por vuelta para que entren las demás fuentes.
    F = [t if len(t) == 6 else t + (False,) for t in F]
    tipo = lambda t: 1 if t[4] else (2 if "tráiler" in t[2].lower() or t[3].startswith("Tráiler") else 0)
    F = [t for t in F if len(ya.get(t[0], [])) < POR_FUENTE * (6 if "archive.org/" in t[0] else 1)]
    pide = lambda t: any(_fu.mismo_juego(t[1], j) for j in faltan)
    F.sort(key=lambda t: (not pide(t), len(ya.get(t[0], [])) > 0, tipo(t), random.random()))  # 28-dic: primero lo que pide la cola
    vistos_p = 0; G = []
    for t in F:
        if t[4]:
            vistos_p += 1
            if vistos_p > PROPIOS_MAX: continue
        G.append(t)
    F = G
    F = a_pedido(grupo, F)  # lo que la fábrica pidió exacto va primero
    nuevos, hechas = [], 0
    por_juego = {}
    for u, juego, titulo, cred, propio, no_venta in [t if len(t) == 6 else t + (False,) for t in F]:
        urge = next((j for j in faltan if _fu.mismo_juego(juego, j) and hay(j, nuevos) < faltan[j]), None)
        if grupo == "varios" and por_juego.get(juego, 0) >= (8 if urge else 2): continue  # 22-dic: variedad de juegos
        if time.time() - t0 > 40 * 60: break
        if not urge and (hechas >= MAX_FUENTES or len(libres) + len(nuevos) >= META[grupo]): continue
        if len(ya.get(u, [])) >= POR_FUENTE * (6 if "archive.org/" in u else 2): continue
        f = os.path.join(TRAB, "src_" + hashlib.md5(u.encode()).hexdigest()[:10] + ".mp4")
        try: bajar(u, f)
        except BaseException as e: print("No bajó una fuente:", str(e)[:80]); continue  # noqa: BLE001
        try: P = cortar(u, f, ya, n=POR_FUENTE * 3 if "archive.org/" in u else POR_FUENTE * (2 if urge else 1), propio=propio, gastados=U)  # 24-dic: gameplay largo con permiso: más pedacitos
        except Exception as e: print("No pude cortar:", str(e)[:80]); continue  # noqa: BLE001
        P = [p for p in P if propio or os.path.getsize(p["archivo"]) < 15e6]
        if not propio: destino = release_libre()
        for p in P: p.update(examinar(p["archivo"]))
        for p in [p for p in P if not p["apto"]]:  # queda anotado sin archivo: así no se vuelve a bajar ese pedazo
            nuevos.append({"id": p["id"], "grupo": grupo, "juego": juego, "fuente": u, "a": p["a"], "b": p["b"], "apto": False, "motivo": p["motivo"], "creado": int(time.time())})
        P = [p for p in P if p["apto"]]
        for i in range(0, len(P), 8): etiquetar(P[i:i + 8], juego, titulo)
        for p in P:
            if not p.get("sirve", True): continue
            if not propio:
                try: subir_asset(destino, p["id"] + ".mp4", p["archivo"])
                except Exception as e: print("No subí un pedacito:", str(e)[:80]); continue  # noqa: BLE001
            nuevos.append({"id": p["id"], "grupo": grupo, "juego": juego, "fuente": u, "a": p["a"], "b": p["b"], "propio": propio,
                           "credito": cred, "titulo": titulo[:100], "etiquetas": p.get("etiquetas", {}), "palabras": p.get("palabras", []),
                           "ia": p.get("ia", False), "apto": True, "h": p.get("h", []), "creado": int(time.time()), **({"no_venta": True} if no_venta else {})})
        try: os.remove(f)
        except Exception: pass  # noqa: BLE001
        hechas += 1; por_juego[juego] = por_juego.get(juego, 0) + 1
        if hechas % 4 == 0 and nuevos:  # 28-dic: el índice se guarda en el camino: si la corrida se corta, lo bajado no se pierde y otra tanda ya lo ve
            try: guardar_indice(R, grupo, I + nuevos)
            except Exception as e: print("Índice a medias no guardado:", str(e)[:60])  # noqa: BLE001
    I += nuevos
    guardar_indice(R, grupo, I)
    print(f"DESPENSA {grupo}: +{len(nuevos)} pedacitos nuevos de {hechas} fuentes; quedan {len(libres) + len(nuevos)} sin usar; {round((time.time() - t0) / 60)} min")


def guardar_indice(R, grupo, I):
    f = os.path.join(TRAB, f"indice_{grupo}.json")
    json.dump(I, open(f, "w"), ensure_ascii=False)
    subir_asset(release(), f"indice_{grupo}.json", f, "application/json")


# ---------------------------------------------------------------- lo que usa fondos.py
def usados_en(idioma="es", youtube=True):
    """28-dic: lo ya usado, con la misma cuenta del control (fondos.elegir): en YouTube un clip sale UNA vez por idioma
    (22-dic, el dueño: "Sí, uno por idioma"); en Facebook cuenta todo. Antes un clip usado en árabe quedaba gastado para todos."""
    if not youtube: return usados_recientes()
    import parecidos
    k = ("yt", idioma)
    if k not in _US:
        U = set(); d = os.path.join(RAIZ, "temas", "fondos_usados")
        for n in os.listdir(d) if os.path.isdir(d) else []:
            try: L = json.load(open(os.path.join(d, n)))
            except Exception: continue  # noqa: BLE001
            for r in L:
                lg = r.get("juego", "").split("|")[1] if "|" in r.get("juego", "") else parecidos.idioma_de(r.get("clave", ""))
                if lg == idioma and str(r.get("id", "")).startswith("despensa:"): U.add(r["id"][9:])
        _US[k] = U
    return _US[k]


_US = {}


def huellas_en(idioma="es", youtube=True):
    """Huellas de imagen de lo ya usado, con la misma cuenta del control."""
    import parecidos
    k = ("h", idioma if youtube else "fb")
    if k not in _US:
        H = set(); d = os.path.join(RAIZ, "temas", "fondos_usados")
        for n in os.listdir(d) if os.path.isdir(d) else []:
            try: L = json.load(open(os.path.join(d, n)))
            except Exception: continue  # noqa: BLE001
            for r in L:
                lg = r.get("juego", "").split("|")[1] if "|" in r.get("juego", "") else parecidos.idioma_de(r.get("clave", ""))
                if not youtube or lg == idioma: H.update(h for h in r.get("h", []) if h is not None)
        _US[k] = H
    return _US[k]


def _ya_visto(x, H, quien):
    k = ("v", quien, x["id"])
    if k not in _US:
        h = [v for v in x["h"] if v is not None]
        _US[k] = bool(h) and sum(1 for v in h if any((v ^ u).bit_count() <= 6 for u in H)) * 2 >= len(h)
    return _US[k]


def candidatos(I, juego, idioma="es", youtube=True, pagina=""):
    """Pedacitos del MISMO juego que ese canal puede usar: sin usar en su idioma y permitidos en su página."""
    import fuentes
    U = usados_en(idioma, youtube); H = huellas_en(idioma, youtube)
    vende = pagina in fuentes.datos().get("paginas_que_venden", [])
    out = []
    for x in I:
        if x.get("apto") is False or x["id"] in U or not fuentes.mismo_juego(x.get("juego"), juego): continue
        if x.get("h") and _ya_visto(x, H, (idioma if youtube else "fb")): continue  # la misma toma, bajada de otra tienda
        if vende and (x.get("no_venta") or (not str(x.get("credito", "")).startswith("Tráiler") and not fuentes.puede_en_pagina(x.get("juego"), pagina))): continue
        out.append(x)
    return out


def para_reel(juego, texto, n=10, excluir=(), venta=False, idioma="es", youtube=False, pagina=""):
    """Pedacitos de la despensa para un reel: del mismo juego, sin usar, los que más coinciden con lo que dice el narrador."""
    import fuentes
    g = "gta6" if fuentes.mismo_juego(juego, GTA) else "varios"
    try: I = leer_indice(g)
    except Exception as e: print("Despensa no disponible:", str(e)[:80]); return []  # noqa: BLE001
    _US.clear()  # otra tanda pudo usar clips hace un momento
    norm = lambda t: set(re.sub(r"[^a-záéíóúñ0-9]+", " ", (t or "").lower()).split())
    W = norm(texto)
    cand = [x for x in candidatos(I, juego, idioma, youtube, pagina or ("nivelpro" if venta else "")) if x["id"] not in excluir]
    parte = os.environ.get("DESPENSA_PARTE", "")  # 22-dic: tandas en paralelo: cada una usa su parte de la despensa (no chocan)
    if re.match(r"^\d+/\d+$", parte) and len(cand) > 6 * n:  # 24-dic: solo se reparte si sobra material
        import zlib; pi, pn = map(int, parte.split("/")); cand = [x for x in cand if zlib.crc32(x["id"].encode()) % pn == pi]  # 24-dic: antes pisaba n y devolvía solo 3 pedacitos
    for x in cand:
        x["_puntos"] = len(W & norm(" ".join(x.get("palabras", []) + list(x.get("etiquetas", {}).values()))))
    cand.sort(key=lambda x: (-x["_puntos"], 0 if x.get("propio") else 1, random.random()))
    return cand[:n]


def bajar_pedacito(x, destino):
    if x.get("propio"):
        import hacer_reel
        tmp = destino + ".src.mp4"; hacer_reel.bajar_video(x["fuente"], tmp)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(x["a"]), "-i", tmp, "-t", str(x["b"] - x["a"]), "-c", "copy", destino], check=True)
        return
    bajar_asset(archivos()[x["id"] + ".mp4"], destino)


# ---------------------------------------------------------------- buscador a pedido (21-dic, idea del dueño)
SOL = os.path.join(RAIZ, "temas", "solicitudes_clips")
SIN_VIDEO = os.path.join(RAIZ, "temas", "trucos_sin_video.json")


def a_pedido(grupo, F):
    """La fábrica deja una solicitud cuando una frase del narrador no tiene toma que la muestre (fondos.py). Aquí se busca
    el video exacto: primero en los títulos de los videos de las fuentes permitidas (creadores con permiso, tráileres, sus
    clips); lo que coincide pasa al frente de la fila de este trabajador. Si nada coincide, el truco va a la lista
    temas/trucos_sin_video.json (para que él lo grabe y para el buscador de creadores) y la fábrica usa escenas con IA o el mapa."""
    if not os.path.isdir(SOL): return F
    norm = lambda t: set(w for w in re.sub(r"[^a-záéíóúñ0-9]+", " ", (t or "").lower()).split() if len(w) > 3)
    es_gta = lambda j: "vi" in (j or "").lower().split()[-1:] or "gta 6" in (j or "").lower()
    try: sin = json.load(open(SIN_VIDEO))
    except Exception: sin = []  # noqa: BLE001
    frente, hechas = [], 0
    for n in sorted(os.listdir(SOL)):
        try: S = json.load(open(os.path.join(SOL, n)))
        except Exception: continue  # noqa: BLE001
        if (grupo == "gta6") != bool(es_gta(S.get("juego"))): continue
        W = norm(S.get("titulo", "") + " " + " ".join(S.get("frases", [])))
        mejores = sorted([t for t in F if norm(t[2]) & W], key=lambda t: -len(norm(t[2]) & W))
        if mejores and len(norm(mejores[0][2]) & W) >= 2:
            frente += [t for t in mejores[:2] if t not in frente]; print("A PEDIDO: encontré video para", S.get("clave"))
        elif not any(x.get("clave") == S.get("clave") for x in sin):
            sin.append({"clave": S.get("clave"), "juego": S.get("juego"), "truco": S.get("titulo"), "frases": S.get("frases", [])[:4],
                        "fecha": time.strftime("%Y-%m-%d")}); print("A PEDIDO: sin video para", S.get("clave"), "(a la lista para grabar)")
        try: os.remove(os.path.join(SOL, n)); hechas += 1
        except Exception: pass  # noqa: BLE001
    if hechas:
        json.dump(sin[-200:], open(SIN_VIDEO, "w"), ensure_ascii=False, indent=1)
    return frente + [t for t in F if t not in frente]


if __name__ == "__main__":
    g = sys.argv[1] if len(sys.argv) > 1 else "gta6"
    if g not in TOPE_MB: sys.exit("Grupo desconocido: " + g)
    if not token(): sys.exit("Falta la llave para la Release privada.")
    trabajar(g)
