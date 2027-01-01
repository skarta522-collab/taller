"""20-dic (pedido del dueño: "No quiero videos de fondo repetidos. A menos que sean pedacitos muy pequeños.").
Reparte las tomas de fondo de cada reel entre VARIOS videos del juego (todos los tráilers oficiales de la tienda Xbox,
los de temas/fondos_extra.json y sus clips propios de Xbox) y evita los tramos que ya usaron los reels recientes.
Se tolera repetir solo pedacitos de 1 segundo o menos. Si no queda video libre, el reel se rechaza (sale otro juego)."""
import hashlib, json, os, random, re, subprocess, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(RAIZ, "temas", "fondos_usados")  # un archivo por reel: así el taller y la privada no chocan al guardar
CACHE = os.path.join(RAIZ, "trabajo", "_fondos")
EXTRA = os.path.join(RAIZ, "temas", "fondos_extra.json")
RECIENTES = int(os.environ.get("FONDOS_RECIENTES", "14"))   # cuántos reels anteriores del mismo juego se miran
TOLERA = float(os.environ.get("FONDOS_TOLERA", "1.0"))       # segundos repetidos que se aceptan por toma ("pedacitos")
GTA = "Grand Theft Auto VI"
_ETIQ = {}  # 21-dic: palabras de lo que se ve en cada pedacito de la despensa
_CRED = {}  # crédito de cada video de creador usado (lo pide su dueño)
_ESC = {}  # 22-dic: de qué video original y segundo sale cada pedacito (para no repetir la misma escena en un reel)
MAX_ESCENA = int(os.environ.get("FONDOS_MAX_ESCENA", "2"))  # tomas de una misma escena en un mismo reel (el coordinador: 2 como máximo)


def juego_de(C):
    j = C.get("juego") or ""
    k = (C.get("clave", "") + " " + str(C.get("serie", ""))).lower()
    if not j and ("gta6" in k or "gta 6" in k or "grand_theft_auto_vi" in k or "grand theft auto vi" in k): j = GTA
    return j


def fid(url):
    return re.sub(r"[?#].*$", "", str(url))


# 23-dic (el dueño: "de aquí en adelante no va a cometer más errores"): RESERVA DE TOMAS entre tandas que corren a la vez.
# Cada reel, al elegir sus tomas, las deja apartadas al instante en la rama privada "reservas" (un archivo por reel, así dos
# tandas nunca chocan). Antes de elegir, cada tanda lee lo apartado en las últimas 24 h por las otras. Si GitHub no responde,
# se sigue como antes (lo usado de la rama principal sigue contando).
REPO_PRIV = "skarta522-collab/fabrica-reels"


def _token():
    return (os.environ.get("DESPENSA_TOKEN") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()


def reservas():
    import base64, urllib.request
    t = _token()
    if not t: return []
    cab = {"Authorization": "Bearer " + t, "Accept": "application/vnd.github+json", "User-Agent": "fabrica"}
    try:
        arbol = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO_PRIV}/git/trees/reservas?recursive=1", headers=cab), timeout=30))
        out, lim = [], time.time() - 86400
        nuevos = [x for x in arbol.get("tree", []) if x.get("type") == "blob" and x["path"].startswith("r/")]
        for x in nuevos[-120:]:
            try:
                b = json.load(urllib.request.urlopen(urllib.request.Request(x["url"], headers=cab), timeout=20))
                out += [r for r in json.loads(base64.b64decode(b["content"])) if r.get("ts", 0) > lim]
            except Exception: pass  # noqa: BLE001
        return out
    except Exception as e:  # noqa: BLE001
        print("Reservas de tomas no disponibles:", str(e)[:80]); return []


def reservar(reg):
    import base64, urllib.request
    t = _token()
    if not t or not reg: return False
    cab = {"Authorization": "Bearer " + t, "Accept": "application/vnd.github+json", "User-Agent": "fabrica", "Content-Type": "application/json"}
    ruta = "r/" + str(int(time.time())) + "_" + re.sub(r"[^\w.-]", "_", reg[0]["clave"])[:100] + ".json"  # por fecha: lo más nuevo al final
    datos = json.dumps([{k: v for k, v in r.items()} for r in reg], ensure_ascii=False).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO_PRIV}/contents/{ruta}", method="PUT", headers=cab,
                               data=json.dumps({"message": "Reserva de tomas", "branch": "reservas", "content": base64.b64encode(datos).decode()}).encode()), timeout=30)
        print("Tomas reservadas para", reg[0]["clave"]); return True
    except Exception as e:  # noqa: BLE001
        print("No pude reservar las tomas:", str(e)[:80]); return False


def cargar():
    R, lim = [], time.time() - 30 * 86400
    if os.path.isdir(REG):
        for n in os.listdir(REG):
            try: R += [r for r in json.load(open(os.path.join(REG, n))) if r.get("ts", 0) > lim]
            except Exception: pass  # noqa: BLE001
    if os.environ.get("RESERVAS", "si") == "si":
        vistos = {(r.get("clave"), r.get("id"), r.get("a")) for r in R}
        R += [r for r in reservas() if (r.get("clave"), r.get("id"), r.get("a")) not in vistos]
    return sorted(R, key=lambda r: r.get("ts", 0))


def guardar(reg):
    os.makedirs(REG, exist_ok=True)
    json.dump(reg, open(os.path.join(REG, re.sub(r"[^\w.-]", "_", reg[0]["clave"])[:120] + ".json"), "w"), ensure_ascii=False)
    if os.environ.get("RESERVAS", "si") == "si": reservar(reg)


def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def con_audio(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", f], capture_output=True, text=True)
    return bool(r.stdout.strip())


def partes(f, d, propio=False):
    """Tramos útiles del video: sin logos ni créditos (inicio y final) y, en clips propios, sin partes quietas o negras."""
    guardado = f + ".partes.json"
    if os.path.exists(guardado):
        try: return [tuple(x) for x in json.load(open(guardado))]
        except Exception: pass  # noqa: BLE001
    a0, b0 = (d * 0.06, d * 0.94) if not propio else (0.5, d - 0.5)
    malos = []
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "info", "-i", f, "-an", "-vf", "scale=320:-2,freezedetect=n=0.003:d=1.5,blackdetect=d=0.6:pix_th=0.12",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=300).stderr
        malos = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r)]
        ini = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r)]; fin = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", r)]
        malos += [(a, fin[i] if i < len(fin) else d) for i, a in enumerate(ini)]
    except Exception as e: print("Fondos: no pude revisar partes muertas:", str(e)[:80])  # noqa: BLE001
    buenos, t = [], a0
    for a, b in sorted(malos):
        if a > t + 1: buenos.append((t, min(a, b0)))
        t = max(t, b)
    if b0 > t + 1: buenos.append((t, b0))
    buenos = [(round(a, 2), round(b, 2)) for a, b in buenos if b - a >= 1.2]
    try: json.dump(buenos, open(guardado, "w"))
    except Exception: pass  # noqa: BLE001
    return buenos


def traer_fuentes(C, principal, bajar):
    """Lista de (id, archivo local, tramos útiles). La principal ya está bajada; las demás se bajan si se puede."""
    out = []
    # 21-dic: DESPENSA DE CLIPS (pedido del dueño): pedacitos ya bajados, cortados y etiquetados por los trabajadores de la
    # despensa; van primero y en orden de lo que más coincide con lo que dice el narrador.
    if os.environ.get("FONDOS_DESPENSA", "si") == "si" and juego_de(C):
        try:
            import despensa_clips, parecidos as _P
            for x in despensa_clips.para_reel(juego_de(C).split("|")[0], C.get("texto", "") + " " + C.get("titulo", ""), int(os.environ.get("FONDOS_DESPENSA_N", "40")),
                                                venta=C.get("pagina") in ("nivelpro", "gamepassbogota", "kratox", "gpultimate", "nexseller", "mitienda"),
                                                idioma=_P.idioma_de(C.get("clave", ""), C), youtube=_P.es_youtube(C), pagina=C.get("pagina", "")):
                os.makedirs(CACHE, exist_ok=True); f = os.path.join(CACHE, "desp_" + x["id"] + ".mp4")
                try:
                    if not os.path.exists(f): despensa_clips.bajar_pedacito(x, f)
                    if con_audio(f):
                        out.append(("despensa:" + x["id"], f, [(0.0, round(dur(f) - 0.05, 2))]))
                        _ESC["despensa:" + x["id"]] = (x.get("fuente", x["id"]), float(x.get("a", 0)))
                        _CRED["despensa:" + x["id"]] = x.get("credito", ""); _ETIQ["despensa:" + x["id"]] = " ".join(x.get("palabras", []) + list(x.get("etiquetas", {}).values()))
                except Exception as e: print("Despensa: no bajó un pedacito:", str(e)[:80])  # noqa: BLE001
            print("Despensa: pedacitos para este reel:", len(out))
        except Exception as e: print("Despensa no disponible:", str(e)[:80])  # noqa: BLE001
    if not str(C.get("video", "")).startswith("despensa:"):  # 28-dic: juegos sin tráiler en tiendas: todo sale de la despensa
      try:
        d = dur(principal)
        if con_audio(principal): out.append((fid(C["video"]), principal, partes(principal, d, str(C["video"]).startswith("rama:"))))
      except Exception as e: print("Fondos: la principal no sirve:", str(e)[:80])  # noqa: BLE001
    juego = juego_de(C); urls = list(C.get("fondos") or [])
    juego = juego.split("|")[0]
    try: urls += json.load(open(EXTRA)).get(juego, [])
    except Exception: pass  # noqa: BLE001
    propios = []
    if juego and os.environ.get("FONDOS_CLIPS", "si") == "si":  # 20-dic: sus clips propios de CUALQUIER juego, primero
        try:
            subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "clips-xbox"], cwd=RAIZ, check=True, timeout=120)
            idx = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:clips.json"], cwd=RAIZ, capture_output=True, text=True).stdout or "[]")
            import fuentes
            propios = ["rama:clips-xbox/" + c["archivo"] for c in idx if fuentes.mismo_juego(c.get("juego"), juego)]  # 28-dic: el mismo juego, no uno parecido
        except Exception as e: print("Fondos: sin clips propios:", str(e)[:80])  # noqa: BLE001
    # 20-dic: los juegos de editoras con reglas de uso (Microsoft, EA, Ubisoft, Nintendo, Capcom, Epic, Riot...) no dejan
    # uso comercial: sus clips propios no van en páginas que venden (Game Pass, Kratox, tiendas); sí en los canales de trucos.
    import fuentes  # 20-dic: lista central de fuentes (temas/fuentes.json)
    if not fuentes.puede_en_pagina(juego, C.get("pagina")): propios = []
    urls = propios + urls
    if juego and fuentes.puede_en_pagina(juego, C.get("pagina")):  # gameplay de creadores que dejan usarlo (con su crédito)
        for cr in fuentes.creadores_de(juego):
            try:
                r = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-end", "8", "-J", cr["canal"]], capture_output=True, text=True, timeout=120)
                vids = [e.get("url") or ("https://www.youtube.com/watch?v=" + e["id"]) for e in json.loads(r.stdout or "{}").get("entries", []) if e.get("id")]
                random.Random(C.get("clave", "")).shuffle(vids)
                for u in vids[:2]: urls.append(u); _CRED[fid(u)] = cr.get("credito", "")
            except Exception as e: print("Creador", cr.get("nombre"), "no respondió:", str(e)[:80])  # noqa: BLE001
    if juego:
        try:
            import temas_auto
            if fuentes.trailers_ok(juego):  # Blizzard no deja usar sus tráilers
                urls += temas_auto.videos_xbox_todos(juego) or []
                urls += temas_auto.videos_steam_todos(juego)  # 20-dic: todos los tráilers oficiales de Steam
        except Exception as e: print("Fondos: las tiendas no dieron más tráilers:", str(e)[:80])  # noqa: BLE001
    urls += relleno()  # 20-dic: videos libres de Pexels y Pixabay, solo de relleno cuando no queda video del juego
    vistos = {o[0] for o in out}; n = 0
    for u in urls:
        tope = int(os.environ.get("FONDOS_MAX", "8")) if len([o for o in out if o[0].startswith("despensa:")]) < 8 else 3  # con despensa llena, baja menos
        if fid(u) in vistos or n >= tope: continue
        vistos.add(fid(u)); os.makedirs(CACHE, exist_ok=True)
        f = os.path.join(CACHE, "fondo_%s.mp4" % hashlib.md5(fid(u).encode()).hexdigest()[:8])  # se baja una vez por corrida
        try:
            bajar(u, f); d = dur(f)
            if not con_audio(f): print("Fondos: sin sonido, no lo uso:", fid(u)[-60:]); continue
            out.append((fid(u), f, partes(f, d, u.startswith("rama:")))); n += 1
        except BaseException as e: print("Fondos: no bajó", fid(u)[-60:], str(e)[:80])  # noqa: BLE001
    print("Fondos disponibles:", [(o[0][-40:], round(sum(b - a for a, b in o[2]))) for o in out])
    return out


def relleno():
    """Pexels y Pixabay (gratis con llave PEXELS_API_KEY / PIXABAY_API_KEY): gente jugando, controles, pantallas.
    Nunca son la imagen del truco: solo se usan si ya no queda video libre del juego."""
    import urllib.parse, urllib.request
    q = random.choice(["gamer playing video games", "game controller", "esports", "gaming setup neon"])
    out = []
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if k:
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                {"query": q, "per_page": 5, "orientation": "landscape"}), headers={"Authorization": k}), timeout=30))
            for v in r.get("videos", [])[:2]:
                f = sorted([x for x in v.get("video_files", []) if (x.get("height") or 0) <= 1080], key=lambda x: -(x.get("height") or 0))
                if f: out.append(f[0]["link"])
        except Exception as e: print("Pexels no respondió:", str(e)[:60])  # noqa: BLE001
    k = os.environ.get("PIXABAY_API_KEY", "").strip()
    if k:
        try:
            r = json.load(urllib.request.urlopen("https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": k, "q": q, "per_page": 5}), timeout=30))
            for v in r.get("hits", [])[:2]:
                u = (v.get("videos", {}).get("medium") or {}).get("url")
                if u: out.append(u)
        except Exception as e: print("Pixabay no respondió:", str(e)[:60])  # noqa: BLE001
    return out


def _cruce(a, b, tramos):
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in tramos)


def huella(f, t):
    """21-dic: huella de imagen (dHash de 64 bits) de un cuadro. Sirve para ver que es la MISMA toma aunque venga de otra
    dirección (el mismo tráiler está en Steam, Xbox y YouTube). None si el cuadro es casi plano (negro, blanco)."""
    try:
        b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % max(0, t), "-i", f, "-frames:v", "1", "-vf", "scale=9:8,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, timeout=30).stdout
        if len(b) < 72: return None
        v = 0
        for y in range(8):
            for x in range(8): v = (v << 1) | (1 if b[y * 9 + x] > b[y * 9 + x + 1] else 0)
        n = bin(v).count("1")
        return None if n < 6 or n > 58 else v
    except Exception: return None  # noqa: BLE001


def _luz(f, t):
    try:
        b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % max(0, t), "-i", f, "-frames:v", "1", "-vf", "scale=32:18,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, timeout=30).stdout
        return sum(b) / max(len(b), 1)
    except Exception: return 255  # noqa: BLE001


def _parecida(h, H):
    return h is not None and any(bin(h ^ x).count("1") <= int(os.environ.get("FONDOS_HUELLA", "6")) for x in H)


PRENSA = re.compile(r"EUROGAMER|\bIGN\b|GAMESPOT|PC ?GAMER|POLYGON|GAME ?INFORMER|DESTRUCTOID|VG247|GAMESRADAR|KOTAKU|\bTHE ?VERGE|"
                    r"\d ?/ ?10\b|\d ?/ ?5\b|GAME OF THE YEAR|\bGOTY\b|AWARD|NOMINEE|ESRB|PEGI|RATED|PRE-?ORDER|WISHLIST|AVAILABLE NOW|"
                    r"COMING SOON|OUT NOW|\bWWW\.|\.COM\b|©|®|™|ALL RIGHTS RESERVED|“|”", re.I)


ESPANOL = re.compile(r"\b(los|las|con|tus|una|del|para|que|nuevos?|nuevas?|este|esta|todos|todas|más|trucos?|juego|gráficos|pantalla|mejor|también|como|dinero|aquel|consigues?|ciudad|noche|vida|muerte|nadie|siempre|puedes?|tienes?|juega|venta|disponible|reserva)\b", re.I)


def _cartel(f, t, otro_idioma=False):
    """22-dic: cartel de prensa, logo o texto del tráiler en la toma (lee el texto con tesseract si está instalado)."""
    import shutil as _sh
    if not _sh.which("tesseract"): return False
    try:
        png = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % max(0, t), "-i", f, "-frames:v", "1", "-vf", "scale=960:-2,format=gray",
                              "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=30).stdout
        txt = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11"], input=png, capture_output=True, timeout=30).stdout.decode("utf-8", "ignore")
        palabras = re.findall(r"[A-Za-z]{4,}", txt)
        if otro_idioma and (ESPANOL.search(txt) or len(palabras) >= 2): return True  # 30-dic: letreros en español del tráiler salían en los canales en inglés, alemán y árabe
        return bool(PRENSA.search(txt)) or len(palabras) >= 3  # 23-dic: texto escrito (cartel, subtítulos quemados, redes) = no sirve
    except Exception: return False  # noqa: BLE001


def _misma_escena(fid_, s, hs, mio):
    """Cuántas tomas ya elegidas en este reel son de la misma escena: mismo clip propio (cada clip de Xbox es una escena),
    mismo tráiler a menos de 10 s (sus escenas cambian cada pocos segundos), o imagen
    muy parecida (misma fiesta, mismo lugar aunque cambie el encuadre)."""
    o, t = _ESC.get(fid_, (fid_, 0.0)); t += s; n = 0
    for m in mio:
        o2, t2 = _ESC.get(m[0], (m[0], 0.0)); t2 += m[1]
        if (o == o2 and (str(o).startswith("rama:") or abs(t - t2) < 10)) or any(a is not None and b is not None and bin(a ^ b).count("1") <= 14 for a in hs for b in m[3]): n += 1
    return n


def _palabras(t):
    return set(re.sub(r"[^a-záéíóúñ0-9]+", " ", (t or "").lower()).split()) - {"de", "la", "el", "en", "y", "a", "que", "los", "las", "un", "una", "con", "por", "para", "del", "al", "se", "tu", "te", "es", "lo"}


def elegir(C, clips, fuentes, clave):
    """Cambia la fuente y el segundo de inicio de cada toma. 21-dic (el dueño: "nada repetitivo"): BLOQUEO DURO.
    - Compara con TODO lo usado en los últimos 30 días en TODAS las páginas, canales e idiomas (no solo el mismo juego).
    - Además compara la huella de imagen de cada toma: así no se cuela el mismo tráiler bajado de otra tienda.
    - Un reel traducido (árabe, inglés, alemán) no puede repetir el fondo de su reel original.
    - Solo se toleran pedacitos de FONDOS_TOLERA (1 s). Si no alcanza el material, el reel se rechaza y sale otro tema.
    - Sincronía: cada toma toma el pedacito de la despensa que más coincide con lo que dice el narrador en ese momento;
      si ninguno coincide, deja una solicitud al buscador a pedido (temas/solicitudes_clips/).
    Devuelve (clips nuevos, segundos repetidos, registro de lo usado)."""
    juego = (juego_de(C) or "?") + ("|" + C["idioma"] if C.get("idioma") else "")
    R = cargar()
    usado, H = {}, []
    # 22-dic (el dueño: "Sí, uno por idioma"): un reel para YouTube puede usar tomas que ya usó un reel de OTRO idioma
    # (una vez por idioma, cada uno en su canal). Dentro del mismo idioma sigue el bloqueo duro. Facebook igual que antes.
    import sys as _sis; _sis.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import parecidos as _P
    mi_idioma, yt = _P.idioma_de(clave, C), _P.es_youtube(dict(C, clave=clave))
    for r in R:
        if r.get("clave") == clave and not os.environ.get("FONDOS_OTRAS"): continue  # 23-dic: en el reintento, evita también sus tomas anteriores
        if yt and (r.get("juego", "").split("|")[1] if "|" in r.get("juego", "") else _P.idioma_de(r.get("clave", ""))) != mi_idioma: continue
        usado.setdefault(r["id"], []).append((r["a"], r["b"]))
        H += [x for x in r.get("h", []) if x is not None]
    rnd = random.Random(clave + os.environ.get("FONDOS_OTRAS", "")); nuevos, repetido, mio, mios_h = [], 0.0, [], []
    # texto que dice el narrador durante cada toma (reparto proporcional a la duración de las tomas)
    palabras = (C.get("texto") or "").split(); total = sum(L for _s, _a, L in clips) or 1; pos = 0.0; trozos = []
    for _s, _a, L in clips:
        i0 = int(len(palabras) * pos / total); pos += L; trozos.append(_palabras(" ".join(palabras[i0:int(len(palabras) * pos / total) + 1])))
    pedidos = []
    for n_toma, (_src, _s0, L) in enumerate(clips):
        mejor = None
        orden = list(range(len(fuentes))); rnd.shuffle(orden)
        stock = lambda i: 1 if ("pexels" in fuentes[i][0] or "pixabay" in fuentes[i][0]) else 0  # relleno: al final
        coincide = lambda i: len(trozos[n_toma] & _palabras(_ETIQ.get(fuentes[i][0], "")))
        orden.sort(key=lambda i: (stock(i), -coincide(i), sum(1 for m in mio if m[0] == fuentes[i][0]), 0 if fuentes[i][0].startswith(("rama:", "despensa:")) else 1))
        if orden and coincide(orden[0]) == 0 and trozos[n_toma]: pedidos.append(" ".join(sorted(trozos[n_toma]))[:120])
        intentos, por_fuente = 0, {}
        for i in orden:
            fid_, f, tramos = fuentes[i]
            cand = []
            for a, b in tramos:
                x = a
                while x + L <= b: cand.append(round(x, 2)); x += 0.5
            rnd.shuffle(cand)
            for s in cand:
                c = _cruce(s, s + L, usado.get(fid_, []) + [(m[1], m[2]) for m in mio if m[0] == fid_])
                # 28-dic: un mismo pedacito malo (oscuro, con letras o ya visto) se comía los 25 intentos y los demás ni se miraban:
                # máximo 3 miradas por pedacito y más intentos en total. Las reglas para aceptar una toma son las mismas.
                if c <= TOLERA and str(fid_).startswith("despensa:") and por_fuente.get(fid_, 0) >= 3: c = L
                if c <= TOLERA and intentos >= int(os.environ.get("FONDOS_INTENTOS", "60")): c = L  # 22-dic: sin revisar la imagen no se acepta (antes pasaba sin control)
                elif c <= TOLERA:  # huella de imagen: misma toma desde otra dirección = repetida
                    intentos += 1; por_fuente[fid_] = por_fuente.get(fid_, 0) + 1
                    hs = [huella(f, s + 0.4), huella(f, s + L / 2)]
                    if any(_parecida(h, H + mios_h) for h in hs): c = L
                    elif n_toma == 0 and _luz(f, s + 0.3) < 45: c = L  # 22-dic: el arranque tiene que verse claro en el celular
                    elif _misma_escena(fid_, s, hs, mio) >= MAX_ESCENA: c = L  # 22-dic: máximo 2 tomas de la misma escena por reel
                    elif min(_luz(f, s + L / 2), _luz(f, s + max(L - 0.3, 0.1))) < 24: c = L  # 22-dic: nada casi negro (fundidos, carteles de prensa y logos del tráiler)
                    elif not str(fid_).startswith("rama:") and (_cartel(f, s + L / 2, bool(C.get("idioma"))) or _cartel(f, s + 0.3, bool(C.get("idioma")))): c = L  # 22-dic: sin carteles de prensa ni logos
                    else:
                        mejor = (c, fid_, f, s, hs); break
                if mejor is None or c < mejor[0]: mejor = (c, fid_, f, s, [])
            if mejor and mejor[0] <= TOLERA: break
        if not mejor: return clips, 999.0, []
        c, fid_, f, s, hs = mejor
        if c > TOLERA: repetido += c
        nuevos.append([f, s, L]); mio.append((fid_, s, s + L, hs)); mios_h += [h for h in hs if h is not None]
    reg = [{"juego": juego, "clave": clave, "id": m[0], "a": m[1], "b": m[2], "h": m[3], "ts": time.time()} for m in mio]
    if pedidos and juego_de(C):
        try:
            d = os.path.join(RAIZ, "temas", "solicitudes_clips"); os.makedirs(d, exist_ok=True)
            json.dump({"clave": clave, "juego": juego_de(C), "titulo": C.get("titulo", ""), "frases": pedidos[:8], "ts": int(time.time())},
                      open(os.path.join(d, re.sub(r"[^\w.-]", "_", clave)[:100] + ".json"), "w"), ensure_ascii=False)
        except Exception: pass  # noqa: BLE001
    return nuevos, round(repetido, 1), reg


def anotar(reg):
    if reg: guardar(reg)


def creditos(reg):
    """20-dic: crédito de cada fuente usada en el fondo, para la descripción."""
    out = []
    for i in dict.fromkeys(r["id"] for r in reg):
        if _CRED.get(i): t = _CRED[i]
        elif i.startswith("rama:"): t = "Gameplay propio grabado en Xbox"
        elif "youtube.com" in i or "youtu.be" in i: t = "Tráiler oficial (canal oficial del juego en YouTube)"
        elif "steamstatic" in i or "steampowered" in i or "akamaihd" in i: t = "Tráiler oficial (tienda Steam)"
        elif "xboxservices" in i or "microsoft" in i: t = "Tráiler oficial (tienda Xbox)"
        elif "pexels" in i: t = "Video de Pexels"
        elif "pixabay" in i: t = "Video de Pixabay"
        else: t = "Tráiler oficial"
        if t not in out: out.append(t)
    return out
