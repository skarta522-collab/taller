# Reels de Errocode: explica un código de error en ~35 segundos con tarjetas de texto, voz gratis y música suave,
# encima de VIDEO REAL de fondo (videos gratis y legales: Pexels si existe el secreto PEXELS_API_KEY; si no, Wikimedia Commons
# con licencia libre y crédito en la publicación). Si no encuentra video, sale como antes (solo láminas).
# No toca los reels de juegos: tiene su propia lista de temas (las páginas en español de errocode.com) y su propio diseño.
# Uso (lo corre GitHub): python3 motor/errocode_reel.py [cantidad]
# Necesita GEMINI_API_KEY (escribe el guion SOLO con lo que dice la página). Cada reel espera el botón Aprobar.
import asyncio, glob, html, json, os, random, re, subprocess, sys, urllib.parse, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
SITIO = "https://errocode.com"
HECHOS = os.path.join(RAIZ, "reels", "errocode_hechos.json")
SALIDA = os.path.join(RAIZ, "salida")
TRABAJO = os.path.join(RAIZ, "trabajo_errocode")
VOZ = ["es-MX-DaliaNeural", "-5%", "+0Hz"]
FUENTE = os.path.expanduser("~/.fonts/Montserrat-ExtraBold.ttf")
FUENTE2 = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONDO, ACENTO, BLANCO, GRIS = (15, 23, 42), (249, 115, 22), (255, 255, 255), (148, 163, 184)

REGLAS = """Eres el guionista de Errocode (sitio que explica códigos de error de aparatos, carros y servicios).
Escribe el guion de un reel vertical de 35 a 45 segundos (entre 80 y 110 palabras), narrado por una voz femenina mexicana.
Método (20-dic-2026, estudio de 750 shorts): la gente desliza cuando ya sabe la respuesta. Abre una pregunta en el primer
segundo, mantenla abierta con algo nuevo cada 10 a 15 segundos y deja la respuesta para el final.
Escribe al revés: primero piensa la respuesta final, luego el gancho, y lo demás en medio sin destripar el final.
Reglas:
- Usa SOLO lo que dice la PÁGINA de abajo. No inventes causas, pasos, números ni modelos.
- "gancho": UNA frase de máximo 14 palabras con la marca y el código, que muestre el momento raro o preocupante
  (ej. "Tu lavadora Samsung se frena a mitad del ciclo y en la pantalla aparece LC."). Que deje una pregunta en la cabeza.
  NO digas qué significa. Nada de "hola", "sabías que" ni presentaciones. Sin datos de enciclopedia.
- "giros": 3 tramos cortos (1 o 2 frases cada uno, unas 15 a 22 palabras). Cada uno trae algo NUEVO de la página que
  complica o sube lo que está en juego (qué pasa si lo ignoras, el error que casi todos cometen, una pista, qué NO es),
  sin revelar todavía qué significa el código ni cómo se arregla. El último giro abre la puerta: "pero lo que de verdad pasa es otra cosa..." o similar.
- "respuesta": al final, en palabras sencillas qué significa, uno o dos pasos que la persona puede hacer sola y cuándo llamar a un técnico.
- Nada de pasos peligrosos (abrir tableros con corriente, gas, alta tensión): para eso, técnico.
- Español latino neutro, frases cortas, tono amable. No escribas el cierre: se agrega solo.
Devuelve SOLO JSON: {"titulo": "pregunta corta sin la respuesta", "gancho": "...", "giros": ["...", "...", "..."], "respuesta": "...",
 "tarjetas": ["5 frases muy cortas, máx. 34 letras cada una, una por tramo en orden (gancho, 3 giros, respuesta), sin destripar la respuesta antes de la última"],
 "publicacion": "texto para Facebook e Instagram, 2 o 3 frases que dejen la pregunta abierta, sin enlaces (el programa agrega el de la página), con 3 a 5 hashtags",
 "videos": ["3 o 4 búsquedas cortas EN INGLÉS para encontrar videos de fondo del aparato o la situación, de lo más concreto a lo más general (ej. \"air conditioner indoor unit\", \"air conditioner remote control\", \"technician repairing air conditioner\")"]}"""
CIERRE = "Busca tu código en errocode punto com."

UA = {"User-Agent": "fabrica-reels/1.0 (GitHub Actions; videos de fondo para reels)"}
LICENCIAS_LIBRES = ("cc0", "public domain", "dominio público", "cc by", "cc-by")  # sin "NC" ni "ND"


def _json(url, cab=None):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(cab or {})}), timeout=40))


def videos_pexels(q):
    """Videos de Pexels (licencia Pexels: gratis, uso comercial, sin crédito obligatorio). Necesita PEXELS_API_KEY."""
    clave = os.environ.get("PEXELS_API_KEY")
    if not clave: return []
    r = _json("https://api.pexels.com/videos/search?" + urllib.parse.urlencode({"query": q, "per_page": 10, "size": "medium"}), {"Authorization": clave})
    out = []
    for v in r.get("videos", []):
        fs = [f for f in v.get("video_files", []) if f.get("link") and (f.get("height") or 0) >= 720]
        if not fs or v.get("duration", 0) < 4: continue
        f = min(fs, key=lambda f: abs((f.get("height") or 0) - 1280) + (0 if (f.get("height") or 0) > (f.get("width") or 0) else 300))
        out.append({"url": f["link"], "dur": v["duration"], "credito": "Pexels / " + v.get("user", {}).get("name", "")})
    return out


def videos_commons(q):
    """Videos de Wikimedia Commons con licencia libre (CC0, dominio público, CC BY, CC BY-SA). Sin clave."""
    r = _json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q + " filetype:video", "gsrnamespace": 6,
        "gsrlimit": 20, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata"}))
    out, claves = [], [w for w in re.findall(r"[a-z]{4,}", q.lower()) if w not in ("repair", "technician", "with", "from")]
    for pg in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = (meta.get("LicenseShortName", {}).get("value") or "").lower()
        if not any(l in lic for l in LICENCIAS_LIBRES) or "nc" in lic.split() or "-nc" in lic or "nd" in lic.split() or "-nd" in lic: continue
        if not ii.get("url") or (ii.get("size") or 0) > 150_000_000 or (ii.get("duration") or 0) < 4: continue
        if min(ii.get("width") or 0, ii.get("height") or 0) < 700: continue  # nada borroso
        if claves and not any(w in pg.get("title", "").lower() for w in claves): continue  # que el video sea del aparato, no cualquier cosa
        autor = re.sub(r"<[^>]+>", "", html.unescape(meta.get("Artist", {}).get("value") or "")).strip()[:60] or "autor en Wikimedia Commons"
        out.append({"url": ii["url"], "dur": ii.get("duration") or 10,
                    "credito": f"{autor} / Wikimedia Commons ({meta.get('LicenseShortName', {}).get('value', '')})"})
    return out


TEMAS_EN = {"aire": "air conditioner", "lavadora": "washing machine", "nevera": "refrigerator", "refrigerador": "refrigerator",
            "secadora": "clothes dryer", "lavavajillas": "dishwasher", "horno": "oven", "microondas": "microwave oven",
            "estufa": "stove", "calentador": "water heater", "carro": "car dashboard", "auto": "car dashboard", "moto": "motorcycle",
            "impresora": "printer", "router": "wifi router", "televisor": "television", "tv": "television", "celular": "smartphone",
            "consola": "game console", "computador": "computer", "nevecon": "refrigerator"}


def buscar_videos(busquedas, tema, cuantos=4):
    """Hasta `cuantos` videos distintos; primero las búsquedas de Gemini, luego el tipo de aparato."""
    gen = [v for k, v in TEMAS_EN.items() if k in tema.lower()]
    qs = [q for q in (busquedas or []) if isinstance(q, str) and q.strip()][:4] + gen[:1] + [(gen[0] + " repair") if gen else "appliance repair"]
    vistos, out = set(), []
    for q in qs:
        for fuente in (videos_pexels, videos_commons):
            try:
                for v in fuente(q):
                    if v["url"] not in vistos and len(out) < cuantos:
                        vistos.add(v["url"]); out.append(v)
            except Exception as e:  # noqa: BLE001
                print("Búsqueda de video falló (", fuente.__name__, q, "):", str(e)[:120])
        if len(out) >= cuantos: break
    return out


def fondo_video(clave, videos, d):
    """Une los videos en un fondo vertical 1080x1920 de d segundos, un poco oscurecido para que se lean las letras."""
    partes, L = [], d / len(videos)
    for i, v in enumerate(videos):
        src = os.path.join(TRABAJO, f"{clave}_src{i}")
        try:
            with open(src, "wb") as o:
                o.write(urllib.request.urlopen(urllib.request.Request(v["url"], headers=UA), timeout=120).read())
            seg = os.path.join(TRABAJO, f"{clave}_seg{i}.mp4")
            ini = max(0.0, min(2.0, (v.get("dur") or 0) - L - 0.5))
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-stream_loop", "-1", "-ss", f"{ini:.2f}", "-i", src, "-t", f"{L:.2f}", "-an",
                            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=brightness=-0.10:saturation=1.1,format=yuv420p",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", seg], check=True, timeout=300)
            partes.append(seg)
        except Exception as e:  # noqa: BLE001
            print("Video de fondo no sirvió:", v["url"][:80], str(e)[:120])
    if not partes: return None
    while sum(1 for _ in partes) * L < d - 0.05 and len(partes) < 12: partes += partes[:1]  # si alguno falló, repetir
    lista = os.path.join(TRABAJO, clave + "_fondos.txt")
    with open(lista, "w") as o: o.write("".join(f"file '{p}'\n" for p in partes))
    fondo = os.path.join(TRABAJO, clave + "_fondo.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-t", f"{d:.2f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", fondo], check=True)
    return fondo


def bajar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (fabrica-reels)"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")


def paginas():
    """Direcciones del sitemap (con sitemaps anidados)."""
    xml = bajar(SITIO + "/sitemap.xml")
    locs = re.findall(r"<loc>([^<]+)</loc>", xml)
    if any(l.endswith(".xml") for l in locs):
        todas = []
        for l in locs:
            todas += re.findall(r"<loc>([^<]+)</loc>", bajar(l)) if l.endswith(".xml") else [l]
        locs = todas
    return [l for l in locs if l.rstrip("/").count("/") >= 5]  # solo páginas de un código (categoría/marca/código)


def leer_pagina(url):
    s = bajar(url)
    if not re.search(r'<html[^>]*lang="es', s): return None
    titulo = html.unescape(re.search(r"<title>(.*?)</title>", s, re.S).group(1)).strip()
    cuerpo = re.sub(r"<(script|style|nav|header|footer)[\s\S]*?</\1>", " ", s)
    texto = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cuerpo))).strip()
    return titulo, texto[:5000]


def armar(g, codigo=""):
    """Junta gancho + giros + respuesta + cierre y revisa el método: pregunta al inicio, respuesta al final, giros en medio."""
    gancho, giros, resp = (g.get("gancho") or "").strip(), [x.strip() for x in g.get("giros") or [] if isinstance(x, str) and x.strip()], (g.get("respuesta") or "").strip()
    if not gancho or len(giros) < 2 or not resp: return None, "faltan partes (gancho, giros o respuesta)"
    if len(gancho.split()) > 16: return None, "el gancho es largo"
    if re.match(r"(hola|sab[ií]as|¿sab[ií]as|hoy te|en este)", gancho.lower()): return None, "el gancho empieza con presentación o dato"
    if codigo and len(codigo) <= 6 and " " not in codigo and codigo.lower().replace("-", " ") not in gancho.lower().replace("-", " ") and codigo.lower() not in gancho.lower().replace(" ", "-"):
        return None, "el gancho no nombra el código"
    t = " ".join([gancho] + giros + [resp, CIERRE])
    n = len(t.split())
    if not 65 <= n <= 125: return None, f"{n} palabras"
    if len(resp.split()) > 0.45 * n: return None, "la respuesta se come el reel"
    return t, ""


def guion(titulo, texto, codigo=""):
    from piloto import gemini  # el mismo cliente gratis de la fábrica (elige modelo solo, reintenta, salta los que ya no existen)
    for _ in range(3):
        g = gemini(REGLAS + "\n\nTÍTULO DE LA PÁGINA: " + titulo + "\n\nCÓDIGO: " + codigo + "\n\nPÁGINA:\n" + texto)
        if not g: return None
        t, motivo = armar(g, codigo)
        if t and len(g.get("tarjetas", [])) >= 3:
            g["texto"] = t
            g["tarjetas"] = [c[:40] for c in g["tarjetas"][:5]]
            return g
        print("Guion no cumplió el método (", motivo or "tarjetas", "), otra vez")
    return None


async def _voz(texto, salida):
    import edge_tts
    c = edge_tts.Communicate(texto, VOZ[0], rate=VOZ[1], pitch=VOZ[2])
    await c.save(salida)


def partir(texto, fuente, ancho, draw):
    lineas, linea = [], ""
    for w in texto.split():
        prueba = (linea + " " + w).strip()
        if draw.textlength(prueba, font=fuente) <= ancho: linea = prueba
        else: lineas.append(linea); linea = w
    return lineas + ([linea] if linea else [])


def lamina(ruta, arriba, grande, abajo, n, total, sobre_video=False):
    from PIL import Image, ImageDraw, ImageFont
    f = FUENTE if os.path.exists(FUENTE) else FUENTE2
    im = Image.new("RGBA" if sobre_video else "RGB", (1080, 1920), (0, 0, 0, 0) if sobre_video else FONDO)
    d = ImageDraw.Draw(im)
    if sobre_video:  # franjas oscuras semitransparentes para que el texto se lea encima del video
        d.rectangle([0, 0, 1080, 380], fill=FONDO + (200,))
        d.rounded_rectangle([50, 700, 1030, 1260], radius=36, fill=FONDO + (175,))
        if abajo: d.rounded_rectangle([70, 1420, 1010, 1640], radius=28, fill=FONDO + (175,))
        d.rectangle([0, 1660, 1080, 1920], fill=FONDO + (200,))
    d.rectangle([0, 0, 1080, 14], fill=ACENTO)
    d.text((540, 230), "ERROCODE", font=ImageFont.truetype(f, 64), fill=ACENTO, anchor="mm")
    d.text((540, 320), arriba.upper()[:40], font=ImageFont.truetype(FUENTE2, 40), fill=GRIS, anchor="mm")
    tam = 150 if len(grande) <= 8 else 96 if len(grande) <= 18 else 78
    fg = ImageFont.truetype(f, tam)
    ls = partir(grande, fg, 940, d)[:6]
    y = 960 - (len(ls) * tam * 1.2) / 2
    for l in ls:
        d.text((540, y), l, font=fg, fill=BLANCO, anchor="ma"); y += tam * 1.2
    if abajo:
        fa = ImageFont.truetype(FUENTE2, 44)
        y = 1460
        for l in partir(abajo, fa, 900, d)[:3]:
            d.text((540, y), l, font=fa, fill=GRIS, anchor="ma"); y += 58
    for i in range(total):  # puntos de avance
        x = 540 + (i - (total - 1) / 2) * 44
        d.ellipse([x - 10, 1690, x + 10, 1710], fill=ACENTO if i <= n else (51, 65, 85))
    d.text((540, 1790), "errocode.com", font=ImageFont.truetype(f, 54), fill=BLANCO, anchor="mm")
    im.save(ruta)


def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def hacer(clave, g, codigo, tema):
    os.makedirs(TRABAJO, exist_ok=True); os.makedirs(SALIDA, exist_ok=True)
    vo = os.path.join(TRABAJO, clave + "_voz.mp3")
    if os.environ.get("ERROCODE_SIN_VOZ"):  # solo para pruebas sin internet
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "30", vo], check=True)
    else:
        asyncio.run(_voz(g["texto"], vo))
    d = dur(vo) + 1.2
    laminas = [(tema, codigo, g["titulo"])] + [(tema, t, "") for t in g["tarjetas"]] + [(tema, "Busca tu código", "errocode.com")]
    paso = d / len(laminas)
    videos = buscar_videos(g.get("videos"), tema)
    fondo = fondo_video(clave, videos, d) if videos else None
    print("Fondo:", f"video real ({len(videos)} clips)" if fondo else "solo láminas (no encontré video)")
    lista = os.path.join(TRABAJO, clave + "_lista.txt")
    with open(lista, "w") as o:
        for i, (a, gr, ab) in enumerate(laminas):
            p = os.path.join(TRABAJO, f"{clave}_{i}.png"); lamina(p, a, gr, ab, i, len(laminas), sobre_video=bool(fondo))
            o.write(f"file '{p}'\nduration {paso:.2f}\n")
        o.write(f"file '{p}'\n")
    musica = os.path.join(RAIZ, "musica", random.choice(["suspenso.mp3", "aventura.mp3"]))
    salida = os.path.join(SALIDA, clave + ".mp4")
    # antes amix normalizaba (la voz quedaba a la mitad): ahora voz arriba y música abajo, sin normalizar
    audio = "[2:a]volume=0.08[m];[1:a]volume=1.5[a];[a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,alimiter=limit=0.95[au]"
    if fondo:
        entradas = ["-i", fondo, "-f", "concat", "-safe", "0", "-i", lista, "-i", vo, "-stream_loop", "-1", "-i", musica]
        fc = ("[1:v]fps=30,format=rgba[ov];[0:v][ov]overlay=0:0:shortest=0[vv];[vv]format=yuv420p[v];"
              + audio.replace("[2:a]", "[3:a]").replace("[1:a]", "[2:a]"))
    else:
        entradas = ["-f", "concat", "-safe", "0", "-i", lista, "-i", vo, "-stream_loop", "-1", "-i", musica]
        fc = "[0:v]fps=30,format=yuv420p,zoompan=z='min(zoom+0.0004,1.04)':d=1:s=1080x1920:fps=30[v];" + audio
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *entradas, "-filter_complex", fc,
                    "-map", "[v]", "-map", "[au]", "-t", f"{d:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", salida], check=True)
    pub = g.get("publicacion", g["titulo"]).strip()
    creditos = sorted({v["credito"] for v in videos if "Commons" in v["credito"]}) if fondo else []
    if creditos: pub += "\n\n🎥 Video: " + "; ".join(creditos)  # las licencias CC BY piden dar crédito
    with open(os.path.join(SALIDA, clave + "_publicacion.txt"), "w") as o: o.write(pub + "\n")
    with open(os.path.join(SALIDA, clave + "_pagina.txt"), "w") as o: o.write("errocode\n")
    return salida


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("REELS_ERROCODE", "1"))
    prueba = os.environ.get("ERROCODE_PRUEBA", "").lower() in ("1", "true", "si", "sí")  # reel de prueba: nunca se publica
    hechos = json.load(open(HECHOS)) if os.path.exists(HECHOS) else []
    urls = [u for u in paginas() if u not in hechos]
    random.shuffle(urls)
    rf = os.path.join(RAIZ, "reels", "errocode_rehacer.json")  # páginas a rehacer primero (luego se vacía)
    rehacer = [u for u in (json.load(open(rf)) if os.path.exists(rf) else []) if u not in hechos]
    urls = rehacer + [u for u in urls if u not in rehacer]
    if os.path.exists(rf): json.dump([], open(rf, "w"))
    claves = []
    for url in urls[: n * 6]:
        if len(claves) >= n: break
        try:
            leido = leer_pagina(url)
            if not leido: continue
            titulo, texto = leido
            partes = url.rstrip("/").split("/")
            g = guion(titulo, texto, partes[-1].replace("error-", "").replace("-", " ").upper())
            if not g: hechos.append(url); continue
            clave = ("prueba_" if prueba else "") + "errocode_" + re.sub(r"[^a-z0-9]+", "_", "_".join(partes[-2:]).lower()).strip("_")
            if url in rehacer: clave += "_v2"  # nombre nuevo: el viejo quedó retirado
            tema = " ".join(partes[-3:-1]).replace("-", " ")
            hacer(clave, g, partes[-1].upper(), tema)
            # 21-dic (plan de indexación aprobado por el dueño): cada reel lleva el enlace a la página de su código,
            # para llevarle visitas reales (Google vuelve antes a lo que la gente visita)
            fp = os.path.join(SALIDA, clave + "_publicacion.txt")
            if os.path.exists(fp) and url.startswith(SITIO + "/"):
                t = open(fp).read().rstrip("\n")
                if url not in t: open(fp, "w").write(t + "\n\n👉 Respuesta completa: " + url + "\n📚 Los códigos más buscados: " + SITIO + "/mas-buscados/\n")  # 22-dic: también la página madre
            if not prueba: hechos.append(url)
            claves.append(clave); print("HECHO", clave, url)
        except Exception as e:  # noqa: BLE001  (una página que falla no detiene las demás)
            print("No salió", url, str(e)[:200])
    os.makedirs(os.path.dirname(HECHOS), exist_ok=True)
    json.dump(hechos, open(HECHOS, "w"), indent=0)
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as o:
        o.write("claves=" + " ".join(claves) + "\n")


if __name__ == "__main__":
    main()
