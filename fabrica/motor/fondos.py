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
_CRED = {}  # crédito de cada video de creador usado (lo pide su dueño)


def juego_de(C):
    j = C.get("juego") or ""
    k = (C.get("clave", "") + " " + str(C.get("serie", ""))).lower()
    if not j and ("gta6" in k or "gta 6" in k or "grand_theft_auto_vi" in k or "grand theft auto vi" in k): j = GTA
    return j


def fid(url):
    return re.sub(r"[?#].*$", "", str(url))


def cargar():
    R, lim = [], time.time() - 30 * 86400
    if os.path.isdir(REG):
        for n in os.listdir(REG):
            try: R += [r for r in json.load(open(os.path.join(REG, n))) if r.get("ts", 0) > lim]
            except Exception: pass  # noqa: BLE001
    return sorted(R, key=lambda r: r.get("ts", 0))


def guardar(reg):
    os.makedirs(REG, exist_ok=True)
    json.dump(reg, open(os.path.join(REG, re.sub(r"[^\w.-]", "_", reg[0]["clave"])[:120] + ".json"), "w"), ensure_ascii=False)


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
            norm = lambda t: set(re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split()) - {"the", "of", "de", "la", "el"}
            nj = norm(juego.replace("VI", "vi"))
            propios = ["rama:clips-xbox/" + c["archivo"] for c in idx if norm(c.get("juego")) and (nj <= norm(c.get("juego")) or norm(c.get("juego")) <= nj)]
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
        if fid(u) in vistos or n >= int(os.environ.get("FONDOS_MAX", "8")): continue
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


def elegir(C, clips, fuentes, clave):
    """Cambia la fuente y el segundo de inicio de cada toma para no repetir lo de los reels recientes.
    Devuelve (clips nuevos, segundos repetidos, registro de lo usado)."""
    juego = (juego_de(C) or "?") + ("|" + C["idioma"] if C.get("idioma") else "")
    R = cargar(); previas = [r for r in R if r.get("juego") == juego and r.get("clave") != clave]
    claves = []
    for r in reversed(previas):
        if r["clave"] not in claves: claves.append(r["clave"])
    usar = set(claves[:RECIENTES])
    usado = {}
    for r in previas:
        if r["clave"] in usar: usado.setdefault(r["id"], []).append((r["a"], r["b"]))
    rnd = random.Random(clave); nuevos, repetido, mio = [], 0.0, []
    vez = 0
    for _src, _s0, L in clips:
        mejor = None
        orden = list(range(len(fuentes))); rnd.shuffle(orden)
        stock = lambda i: 1 if ("pexels" in fuentes[i][0] or "pixabay" in fuentes[i][0]) else 0  # relleno: al final
        orden.sort(key=lambda i: (stock(i), sum(1 for m in mio if m[0] == fuentes[i][0]), 0 if fuentes[i][0].startswith("rama:") else 1))  # sus clips primero
        for i in orden:
            fid_, f, tramos = fuentes[i]
            cand = []
            for a, b in tramos:
                x = a
                while x + L <= b: cand.append(round(x, 2)); x += 0.5
            rnd.shuffle(cand)
            for s in cand:
                c = _cruce(s, s + L, usado.get(fid_, []) + [(m[1], m[2]) for m in mio if m[0] == fid_])
                if mejor is None or c < mejor[0]: mejor = (c, fid_, f, s)
                if c <= TOLERA: break
            if mejor and mejor[0] <= TOLERA: break
        if not mejor: return clips, 999.0, []
        c, fid_, f, s = mejor
        if c > TOLERA: repetido += c
        nuevos.append([f, s, L]); mio.append((fid_, s, s + L)); vez += 1
    reg = [{"juego": juego, "clave": clave, "id": m[0], "a": m[1], "b": m[2], "ts": time.time()} for m in mio]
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
