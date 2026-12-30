"""Rellena temas/temas.json cuando se acaban los temas con video (sin Claude, gratis).
Toma los juegos que llegan o llegaron hace poco a Game Pass y, para cada uno, busca su tráiler oficial
(catálogo de Microsoft; si no hay, la tienda de Steam) y su descripción oficial. Crea temas de tipo
"historia" (relato narrado sobre la cinemática). Solo usa datos de esas fuentes oficiales.
Uso: python3 motor/temas_auto.py [cuantos]   → agrega hasta 'cuantos' temas nuevos (por defecto 6)."""
import html, json, os, re, sys, urllib.parse, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMAS = os.path.join(RAIZ, "temas", "temas.json")
HECHOS = os.path.join(RAIZ, "reels", "hechos")
UA = {"User-Agent": "Mozilla/5.0 (fabrica de reels)"}
LISTAS = ["f13cf6b4-57e6-4459-89df-6aec18cf0538", "095bda36-f5cd-43f2-9ee1-0a72f371fb96"]  # agregados hace poco, próximamente


def bajar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.loads(r.read())


def limpio(t, n=900):
    t = re.sub(r"<[^>]+>", " ", html.unescape(t or ""))
    return re.sub(r"\s+", " ", t).strip()[:n]


def clave_de(nombre):
    t = nombre.lower()
    for a, b in zip("áéíóúñü", "aeiounu"): t = t.replace(a, b)
    return "hist_" + re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40]


def _uris(x):
    """Todas las direcciones de video dentro de un bloque del catálogo (CMSVideos cambia de forma)."""
    if isinstance(x, dict): return [u for v in x.values() for u in _uris(v)]
    if isinstance(x, list): return [u for v in x for u in _uris(v)]
    if isinstance(x, str):
        u = "https:" + x if x.startswith("//") else x
        if u.startswith("http") and any(k in u.lower() for k in (".mp4", ".m3u8", "manifest")): return [u]
    return []


def video_microsoft(lp):
    vids = lp.get("Videos") or []
    if not vids:  # 18-dic: GTA VI ya salió y la tienda movió sus tráilers a CMSVideos
        us = _uris(lp.get("CMSVideos"))
        us.sort(key=lambda u: (".mp4" not in u.lower(), "trailer" not in u.lower()))
        return us[0] if us else ""
    vids.sort(key=lambda v: (v.get("VideoPurpose") not in ("HeroTrailer", "Trailer"), -(v.get("Height") or 0)))
    for v in vids:
        u = v.get("Uri") or ""
        if u.startswith("//"): u = "https:" + u
        if u.startswith("http"): return u
    return ""


def _norm(t):
    t = t.lower()
    for a, b in zip("áéíóúñü", "aeiounu"): t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def steam(nombre, con_resenas=False, exacto=False):
    """Tráiler y descripción en Steam (respaldo). Con con_resenas=True devuelve también cuántas reseñas tiene (fama)."""
    try:
        r = bajar("https://store.steampowered.com/api/storesearch/?l=spanish&cc=CO&term=" + urllib.parse.quote(nombre))
        # 18-dic: la búsqueda de Steam devuelve el más parecido aunque sea OTRO juego (ej. "Halo: Campaign Evolved" -> MCC).
        # Solo sirve un resultado que tenga todas las palabras del nombre buscado.
        quiero = set(_norm(nombre).split())
        its = r.get("items") or []
        import fuentes
        it = next((i for i in its if _norm(i.get("name", "")) == _norm(nombre)), None) or \
             next((i for i in its if fuentes.mismo_juego(i.get("name", ""), nombre)), None) or \
             (None if exacto else next((i for i in its if quiero <= set(_norm(i.get("name", "")).split()) and len(_norm(i.get("name", "")).split()) <= len(quiero) + 2), None))
        if not it: print("Steam no tiene", nombre, "(o solo juegos con otro nombre)"); return ("", "", 0) if con_resenas else ("", "")
        d = bajar(f"https://store.steampowered.com/api/appdetails?l=spanish&cc=CO&appids={it['id']}")[str(it["id"])]["data"]
        if con_resenas:
            v, n = steam_video(d)
            return v, n, (d.get("recommendations") or {}).get("total", 0)
        return steam_video(d)
    except Exception as e:  # noqa: BLE001
        print("Steam no respondió para", nombre, str(e)[:80])
    return ("", "", 0) if con_resenas else ("", "")


def steam_video(d):
    try:
        for m in d.get("movies") or []:
            for k in ("mp4", "webm"):
                u = (m.get(k) or {}).get("max") or (m.get(k) or {}).get("480")
                if u: return u.replace("http://", "https://"), limpio(d.get("short_description"))
            for k in ("hls_h264", "dash_h264"):
                if m.get(k): return m[k], limpio(d.get("short_description"))
    except Exception:  # noqa: BLE001
        pass
    return "", ""


# Juegos grandes que no están en Steam: su tráiler sale de la tienda Xbox (id del producto en xbox.com).
XBOX_IDS = {"Grand Theft Auto VI": "9NL3WWNZLZZN,9NP019G7NZXT,9PN8DW2WTFF8"}  # 18-dic: el juego salió y la tienda tiene varias fichas


def video_xbox(nombre):
    """Tráiler y descripción desde la tienda Xbox, para juegos que no están en Steam."""
    if nombre not in XBOX_IDS: return "", ""
    try:
        ps = bajar("https://displaycatalog.mp.microsoft.com/v7.0/products?bigIds=" + XBOX_IDS[nombre]
                   + "&market=CO&languages=es-co,es-mx,en-us")["Products"]
        video, notas = "", ""
        for p in ps:  # la primera ficha con tráiler
            for lp in p.get("LocalizedProperties") or [{}]:
                notas = notas or limpio(lp.get("ProductDescription") or lp.get("ShortDescription"))
                video = video or video_microsoft(lp)
        if not video: print("La tienda Xbox no tiene tráiler para", nombre)
        return video, notas
    except Exception as e:  # noqa: BLE001
        print("Tienda Xbox no respondió para", nombre, str(e)[:80]); return "", ""


def videos_xbox_todos(nombre):
    """20-dic: TODOS los tráilers de todas las fichas del juego en la tienda Xbox (para variar el video de fondo)."""
    if nombre not in XBOX_IDS: return []
    ps = bajar("https://displaycatalog.mp.microsoft.com/v7.0/products?bigIds=" + XBOX_IDS[nombre]
               + "&market=CO&languages=es-co,es-mx,en-us")["Products"]
    out = []
    for p in ps:
        for lp in p.get("LocalizedProperties") or [{}]:
            for v in lp.get("Videos") or []:
                u = v.get("Uri") or ""
                if u.startswith("//"): u = "https:" + u
                if u.startswith("http"): out.append(u)
            out += _uris(lp.get("CMSVideos"))
    return list(dict.fromkeys(out))


def videos_steam_todos(nombre):
    """20-dic: TODOS los tráilers oficiales del juego en Steam (varios videos = fondos que no se repiten)."""
    if _norm(nombre) in SIN_TIENDA: return []
    r = bajar("https://store.steampowered.com/api/storesearch/?l=spanish&cc=CO&term=" + urllib.parse.quote(nombre))
    quiero = set(_norm(nombre).split())
    import fuentes
    its = r.get("items") or []  # 28-dic: "Ghost of Tsushima DIRECTOR'S CUT" en español es "VERSIÓN DEL DIRECTOR": mismo juego
    it = next((i for i in its if fuentes.mismo_juego(i.get("name", ""), nombre)), None) or \
        next((i for i in its if quiero <= set(_norm(i.get("name", "")).split())), None)
    if not it: return []
    d = bajar(f"https://store.steampowered.com/api/appdetails?l=spanish&cc=CO&appids={it['id']}")[str(it["id"])]["data"]
    out = []
    for m in (d.get("movies") or [])[:8]:
        u = next(((m.get(k) or {}).get("max") or (m.get(k) or {}).get("480") for k in ("mp4", "webm") if (m.get(k) or {}).get("max") or (m.get(k) or {}).get("480")), None) \
            or m.get("hls_h264") or m.get("dash_h264")
        if u: out.append(u.replace("http://", "https://"))
    # 28-dic: también los tráileres de las expansiones del mismo juego (misma tienda, misma ficha oficial)
    for i in [i for i in its if i is not it and not re.search(r"soundtrack|artbook|pack\b|kit\b|suscripci|bonus|mod\b", i.get("name", ""), re.I)][:4]:
        try:
            x = bajar(f"https://store.steampowered.com/api/appdetails?l=spanish&cc=CO&appids={i['id']}")[str(i["id"])]["data"]
            if x.get("type") != "dlc" or str((x.get("fullgame") or {}).get("appid")) != str(it["id"]): continue
            for m in (x.get("movies") or [])[:3]:
                u = m.get("hls_h264") or m.get("dash_h264")
                if u: out.append(u.replace("http://", "https://"))
        except Exception: pass  # noqa: BLE001
    return list(dict.fromkeys(out))


# 28-dic: no están en Steam con ese nombre y la búsqueda devolvía OTRO juego (Minecraft -> Minecraft Dungeons): sus clips salen de la despensa
SIN_TIENDA = {"minecraft", "fortnite", "overwatch", "pubg"}


def video_de(nombre, con_resenas=False):
    """Juegos de XBOX_IDS: tienda Xbox (la búsqueda de Steam devolvería otro juego, ej. GTA V). Los demás: Steam."""
    if _norm(nombre) in SIN_TIENDA: return ("", "", 0) if con_resenas else ("", "")
    if nombre not in XBOX_IDS: return steam(nombre, con_resenas)
    v, n = video_xbox(nombre)
    return (v, n, 10 ** 6) if con_resenas else (v, n)


GRANDES = os.path.join(RAIZ, "temas", "juegos_grandes.txt")
PROXIMOS = os.path.join(RAIZ, "temas", "proximos.txt")  # 18-dic: juegos por salir (nombre | fecha | fecha dicha | plataformas | fuente)
MIN_RESENAS = 20000  # un juego de la lista de novedades solo entra si es conocido (reseñas en Steam o calificaciones en Xbox)


def fama_xbox(p):
    try: return max((u.get("RatingCount") or 0) for u in p["MarketProperties"][0]["UsageData"])
    except Exception: return 0  # noqa: BLE001


def tema(nombre, video, notas, credito):
    return {"clave": clave_de(nombre), "juego": nombre, "tipo": "historia", "tema": f"La historia de {nombre}",
            "notas": notas + " (Fuente: descripción oficial del juego.)", "credito": credito, "video": video,
            "musica": "aventura", "auto": True}


def main():
    cuantos = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    temas = json.load(open(TEMAS)) if os.path.exists(TEMAS) else []
    usados = {t["clave"] for t in temas} | {os.path.basename(f).split(".")[0] for f in os.listdir(HECHOS)} if os.path.isdir(HECHOS) else {t["clave"] for t in temas}
    # Pedido del dueño: los juegos grandes y conocidos van PRIMERO. Se sacan de la cola los temas automáticos
    # aún sin hacer que no sean de la lista de grandes (juegos poco conocidos).
    grandes = [l.strip() for l in open(GRANDES) if l.strip() and not l.startswith("#")] if os.path.exists(GRANDES) else []
    claves_grandes = {clave_de(g) for g in grandes}
    hechos = {os.path.basename(f).split(".")[0] for f in os.listdir(HECHOS)} if os.path.isdir(HECHOS) else set()
    temas = [t for t in temas if not t.get("auto") or t["clave"] in hechos or t["clave"] in claves_grandes]
    usados = {t["clave"] for t in temas} | hechos
    pendientes = sum(1 for t in temas if t.get("video") and t.get("tipo") == "historia" and t["clave"] not in hechos)  # los trucos van aparte
    cuantos = max(0, cuantos - pendientes)  # solo rellenar lo que falta
    nuevos, delante = 0, []
    for g in grandes:
        if nuevos >= cuantos: break
        if clave_de(g) in usados: continue
        video, notas, _ = video_de(g, con_resenas=True)
        if not video or len(notas) < 80: print("Sin tráiler o descripción en Steam ni Xbox:", g); continue
        delante.append(tema(g, video, notas, f"Tráiler oficial de {g}")); usados.add(clave_de(g)); nuevos += 1
        print("Tema nuevo (juego grande):", g)
    ids = []
    for sigl in LISTAS:
        if nuevos >= cuantos: break
        try: ids += [x["id"] for x in bajar(f"https://catalog.gamepass.com/sigls/v2?id={sigl}&language=es-co&market=CO") if "id" in x]
        except Exception as e: print("Lista de Game Pass no respondió:", str(e)[:80])  # noqa: BLE001
    candidatos = []
    for i in range(0, len(ids), 20):
        if nuevos >= cuantos: break
        url = ("https://displaycatalog.mp.microsoft.com/v7.0/products?bigIds=" + ",".join(ids[i:i + 20])
               + "&market=CO&languages=es-co,es-mx,en-us")
        try: candidatos += bajar(url).get("Products", [])
        except Exception as e: print("Catálogo no respondió:", str(e)[:80])  # noqa: BLE001
    candidatos.sort(key=fama_xbox, reverse=True)  # los más calificados (más conocidos) primero
    for p in candidatos:
        if nuevos >= cuantos: break
        lp = (p.get("LocalizedProperties") or [{}])[0]
        nombre = (lp.get("ProductTitle") or "").strip()
        if not nombre or clave_de(nombre) in usados: continue
        video = video_microsoft(lp); notas = limpio(lp.get("ProductDescription") or lp.get("ShortDescription"))
        sv, sn, resenas = steam(nombre, con_resenas=True)
        if max(fama_xbox(p), resenas) < MIN_RESENAS: print("Poco conocido, no entra:", nombre); continue
        video, notas = video or sv, notas or sn
        if not video or len(notas) < 80: continue
        temas.append(tema(nombre, video, notas, f"Tráiler oficial de {lp.get('PublisherName') or nombre}"))
        usados.add(clave_de(nombre)); nuevos += 1
        print("Tema nuevo (novedad conocida):", nombre)
    # 18-dic: juegos PRÓXIMOS a salir (temas/proximos.txt): un tema por corrida, delante, hasta su fecha.
    # Los pocos conocidos de la lista "próximamente" de Game Pass no entran (aún no tienen calificaciones).
    import datetime
    hoy = datetime.date.today().isoformat()
    proximos = [[x.strip() for x in l.split("|")] for l in open(PROXIMOS) if l.strip() and not l.startswith("#")] if os.path.exists(PROXIMOS) else []
    for nombre, fecha, dicha, plataformas, fuente in [x for x in proximos if len(x) == 5]:
        clave = clave_de(nombre).replace("hist_", "prox_", 1)
        if fecha < hoy or clave in usados: continue
        video, notas, _ = video_de(nombre, con_resenas=True) if nombre in XBOX_IDS else steam(nombre, True, exacto=True)
        if not video or len(notas) < 80: print("Próximo sin tráiler o descripción todavía:", nombre); continue
        delante.insert(0, {"clave": clave, "juego": nombre, "tipo": "historia", "proximo": True, "fecha": fecha,
                           "tema": f"{nombre} llega el {dicha}: lo que ya sabemos",
                           "notas": f"JUEGO PRÓXIMO, TODAVÍA NO HA SALIDO. Sale el {dicha} en {plataformas} (fuente: {fuente}). "
                                    "El gancho dice cuándo sale o hace una pregunta que se responde al final con la fecha. "
                                    "Nunca digas que ya salió ni que ya se puede jugar. " + notas + " (Fuente: descripción oficial del juego.)",
                           "credito": f"Tráiler oficial de {nombre}", "video": video, "musica": "aventura"})
        usados.add(clave); print("Tema nuevo (juego próximo):", nombre, fecha); break
    # 18-dic: clips PROPIOS del dueño (Xbox -> OneDrive). Juega de todo: si el clip es de un juego famoso que no está en la lista,
    # se arma un reel de historia de ese juego con su clip (1 por corrida). Juegos poco conocidos se saltan.
    try:
        import subprocess
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "clips-xbox"], cwd=raiz, capture_output=True, timeout=120, check=True)
        indice = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:clips.json"], cwd=raiz, capture_output=True, text=True, check=True).stdout)
    except Exception: indice = []  # noqa: BLE001
    usados_f = os.path.join(os.path.dirname(TEMAS), "clips_usados.txt")
    clips_usados = set(open(usados_f).read().split()) if os.path.exists(usados_f) else set()
    for c in indice:
        nombre = c.get("juego") or ""
        if c["archivo"] in clips_usados or not nombre or clave_de(nombre) in claves_grandes: continue  # los de la lista los toma piloto
        clave = clave_de(nombre).replace("hist_", "clip_", 1)
        if clave in usados: continue
        _, notas, fama = video_de(nombre, con_resenas=True) if nombre in XBOX_IDS else steam(nombre, True, exacto=True)
        if nombre not in XBOX_IDS and fama < 20000: print("Clip de un juego poco conocido, se salta:", nombre, fama); continue
        if len(notas) < 80: print("Clip sin descripción oficial del juego:", nombre); continue
        delante.insert(0, {"clave": clave, "juego": nombre, "tipo": "historia", "tema": f"La historia que no te han contado de {nombre}",
                           "notas": notas + " (Fuente: descripción oficial del juego.) El video es una partida real del dueño en su Xbox.",
                           "credito": "", "video": "rama:clips-xbox/" + c["archivo"], "musica": "aventura"})
        open(usados_f, "a").write(c["archivo"] + "\n"); usados.add(clave); print("Tema nuevo con clip propio de Xbox:", nombre); break
    temas = delante + temas
    os.makedirs(os.path.dirname(TEMAS), exist_ok=True)
    json.dump(temas, open(TEMAS, "w"), ensure_ascii=False, indent=1)
    print(f"{nuevos} temas nuevos.")
    return nuevos


if __name__ == "__main__":
    main()
