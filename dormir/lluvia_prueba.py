"""Video de prueba para dormir (19-dic-2026, pedido aprobado por el dueño: "Si a todo").
Arma las piezas de "Lluvia de noche en Vice City - 3 horas para dormir":
  1) imagen propia con IA (Cloudflare Workers AI, FLUX; gratis),
  2) bucle de video de 60 s sin cortes (acercamiento muy lento + lluvia que cae, sin destellos),
  3) sonido de lluvia libre de Openverse, SOLO dominio público (CC0/PDM), en bucle sin saltos,
  4) muestra de 1 minuto, miniatura y créditos.
No publica nada ni escribe en ningún otro repo: todo sale como artefacto de la corrida.
Con HORAS > 0 arma también el video largo (repite el bucle sin volver a procesar la imagen)."""
import base64, json, math, os, random, re, subprocess, sys, urllib.parse, urllib.request, uuid
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = os.path.abspath(os.environ.get("SALIDA", "salida")); os.makedirs(OUT, exist_ok=True)
W, H, FPS, SEG = 1920, 1080, 30, 60
HORAS = float(os.environ.get("HORAS", "0") or 0)
random.seed(19122026); np.random.seed(19122026)

PROMPT = os.environ.get("PROMPT") or (
    "Cinematic wide view through a large rain-covered window of a luxury penthouse at night, overlooking a tropical "
    "Miami-style coastal city with art deco hotels and palm trees, glowing pink, purple and teal neon signs reflected on "
    "wet streets far below, ocean on the horizon, heavy calm rain, cozy dim interior edge, soft moody lighting, "
    "highly detailed, 4k, peaceful atmosphere, no people, no text, no logos")

# Cola de videos para dormir (20-dic): con COLA=dormir/cola.json se toma el video del día (o COLA_ID) y su escena, partículas,
# sonidos, título y miniatura. Sin COLA queda el video de prueba de lluvia en Vice City.
ITEM, PARTICULAS, SONIDOS = None, "lluvia", []
if os.environ.get("COLA"):
    import datetime
    _c = json.load(open(os.environ["COLA"])); _v = _c["videos"]; _id = os.environ.get("COLA_ID", "").strip()
    if _id: ITEM = next(v for v in _v if v["id"] == _id)
    else:
        _d = (datetime.date.today() - datetime.date.fromisoformat(_c["inicio"])).days
        if not 0 <= _d < len(_v): print("Cola terminada: no hay video para hoy (agregar más a cola.json)."); sys.exit(0)
        ITEM = _v[_d]
    PROMPT, PARTICULAS, SONIDOS = ITEM["prompt"], ITEM.get("particulas", "lluvia"), ITEM.get("sonidos", [])
    print("Video de la cola:", ITEM["id"], "->", ITEM["canal"])

def run(c): subprocess.run(c, check=True)

def imagen(destino):
    tok, cta = os.environ.get("CLOUDFLARE_AI_TOKEN", "").strip(), os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not tok or not cta: sys.exit("Faltan CLOUDFLARE_AI_TOKEN o CLOUDFLARE_ACCOUNT_ID")
    base = f"https://api.cloudflare.com/client/v4/accounts/{cta}/ai/run/"
    intentos = [("@cf/black-forest-labs/flux-2-dev", "1920", "1088"), ("@cf/black-forest-labs/flux-2-dev", "1344", "768"),
                ("@cf/black-forest-labs/flux-1-schnell", None, None)]
    for modelo, w, h in intentos:
        try:
            if w:
                b = uuid.uuid4().hex; campos = {"prompt": PROMPT, "width": w, "height": h, "steps": "28"}
                cuerpo = "".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in campos.items()) + f"--{b}--\r\n"
                req = urllib.request.Request(base + modelo, cuerpo.encode(), {"Authorization": "Bearer " + tok, "Content-Type": f"multipart/form-data; boundary={b}"})
            else:
                req = urllib.request.Request(base + modelo, json.dumps({"prompt": PROMPT, "steps": 8}).encode(), {"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r: d, t = r.read(), r.headers.get("Content-Type", "")
            if "json" in t: d = base64.b64decode((json.loads(d).get("result") or {}).get("image") or "")
            if len(d) < 5000: print("Imagen muy pequeña con", modelo, w, h); continue
            open(destino, "wb").write(d); print("Imagen hecha con", modelo, w, "x", h); return
        except urllib.error.HTTPError as e:
            print("Cloudflare error", modelo, w, h, e.code, e.read().decode(errors="ignore")[:160].replace(tok, "***").replace(cta, "***"))
        except Exception as e:  # noqa: BLE001
            print("Cloudflare falló", modelo, str(e)[:120].replace(tok, "***"))
    sys.exit("No se pudo crear la imagen")

def fondo(ruta):
    im = Image.open(ruta).convert("RGB")
    esc = max(W * 1.12 / im.width, H * 1.12 / im.height)  # margen para el acercamiento
    im = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    return im

def bucle(img, destino):
    """60 s que empalman: el acercamiento va y vuelve (seno) y cada gota da un número entero de vueltas."""
    n = FPS * SEG
    gotas = []   # (x, y, largo, velocidad, alfa, grosor, fase)
    if PARTICULAS == "lluvia":
        for _ in range(950):
            largo = random.randint(18, 46); vueltas = random.choice([5, 6, 7, 8, 9])
            gotas.append((random.uniform(-80, W + 80), random.uniform(0, H + largo), largo, vueltas * (H + largo) / n,
                          random.randint(28, 85), random.choice([1, 1, 2]), 0))
    elif PARTICULAS == "nieve":
        for _ in range(420):
            r = random.choice([2, 2, 3, 3, 4, 5]); vueltas = random.choice([1, 2, 2, 3])
            gotas.append((random.uniform(0, W), random.uniform(0, H + 20), r, vueltas * (H + 20) / n, random.randint(90, 200), 0, random.uniform(0, 6.28)))
    elif PARTICULAS == "brasas":
        for _ in range(70):
            r = random.choice([1, 2, 2, 3]); vueltas = random.choice([1, 2])
            gotas.append((random.uniform(W * 0.15, W * 0.85), random.uniform(0, H + 20), r, vueltas * (H + 20) / n, random.randint(60, 150), 0, random.uniform(0, 6.28)))
    vin = Image.new("L", (W, H), 0); dv = ImageDraw.Draw(vin)
    for i in range(40): dv.ellipse([-W * 0.25 + i * 8, -H * 0.3 + i * 5, W * 1.25 - i * 8, H * 1.3 - i * 5], fill=int(i * 6.4))
    vin = vin.filter(ImageFilter.GaussianBlur(60))
    oscuro = Image.new("RGB", (W, H), (5, 5, 12))
    ff = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-maxrate", "2500k", "-bufsize", "5000k", "-tune", "film", "-pix_fmt", "yuv420p",
                           "-g", str(FPS * 2), "-movflags", "+faststart", destino], stdin=subprocess.PIPE)
    for f in range(n):
        z = 1.0 + 0.035 * (1 - math.cos(2 * math.pi * f / n)) / 2  # 1.0 -> 1.035 -> 1.0
        cw, ch = img.width / (1.12 * z) * 1.0, img.height / (1.12 * z)
        dx = 6 * math.sin(2 * math.pi * f / n)
        x0, y0 = (img.width - cw) / 2 + dx, (img.height - ch) / 2
        cuadro = img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        cuadro = Image.composite(cuadro, oscuro, vin)
        capa = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(capa)
        for (x, y, largo, v, a, g, fa) in gotas:
            if PARTICULAS == "lluvia":
                yy = (y + v * f) % (H + largo) - largo
                d.line([(x, yy), (x - largo * 0.12, yy + largo)], fill=(200, 210, 235, a), width=g)
            elif PARTICULAS == "nieve":   # cae despacio y se mece (seno con vueltas enteras: empalma)
                yy = (y + v * f) % (H + 20) - 10; xx = x + 18 * math.sin(2 * math.pi * 2 * f / n + fa)
                d.ellipse([xx - largo, yy - largo, xx + largo, yy + largo], fill=(240, 244, 255, a))
            else:   # brasas: suben despacio, naranjas
                yy = H + 10 - ((y + v * f) % (H + 20)); xx = x + 10 * math.sin(2 * math.pi * 3 * f / n + fa)
                al = int(a * max(0.0, min(1.0, yy / H)))
                d.ellipse([xx - largo, yy - largo, xx + largo, yy + largo], fill=(255, 150, 60, al))
        capa = capa.filter(ImageFilter.GaussianBlur(0.7))
        cuadro = Image.alpha_composite(cuadro.convert("RGBA"), capa).convert("RGB")
        ff.stdin.write(cuadro.tobytes())
        if f % 300 == 0: print("cuadro", f, "de", n, flush=True)
    ff.stdin.close(); ff.wait()
    if ff.returncode: sys.exit("ffmpeg falló armando el bucle")

def leer_json(url, intentos=4):
    import time
    for i in range(intentos):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fabrica-reels/1.0 (videos para dormir)"}), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == intentos - 1: raise
            print("Demasiadas consultas, espero", 20 * (i + 1), "s"); time.sleep(20 * (i + 1))

def openverse(q, minimo, maximo):
    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode({"q": q, "license": "cc0,pdm", "page_size": 40})
    r = leer_json(url)
    ok = [x for x in r.get("results", []) if minimo <= (x.get("duration") or 0) <= maximo and str(x.get("license", "")).lower() in ("cc0", "pdm")
          and str(x.get("url", "")).lower().split("?")[0].endswith((".mp3", ".ogg", ".wav", ".flac"))
          and not any(p in (x.get("title") or "").lower() for p in ("music", "song", "voice", "speech", "talk", "bird", "dog", "car horn"))]
    ok.sort(key=lambda x: -(x.get("duration") or 0)); return ok

MUSICA = ("music", "song", "voice", "speech", "bird", "dog", "op.", "étude", "etude", "sonata", "piano", "symphony", "concerto",
          "nocturne", "prelude", "waltz", "chopin", "bach", "mozart", "beethoven", "vivaldi", "orchestra", "choir", "sing", "(19", "(18", "ain't", "blues", "jazz", "foxtrot", "vocal", "lyric", "firework", "explosion", "gun", "shot", "traffic", "crowd", "party")

def commons(q):
    """Wikimedia Commons: solo CC0, dominio público o CC BY (con crédito en la descripción). Nunca SA, NC ni ND.
    El título debe tener la palabra principal buscada (fire, rain, wind, purr...) y nada que suene a música o voz."""
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search",
          "gsrsearch": q + " filetype:audio", "gsrnamespace": 6, "gsrlimit": 50, "prop": "imageinfo", "iiprop": "url|extmetadata|size"})
    r = leer_json(url); ok = []
    clave = [w for w in re.findall(r"[a-z]+", q.lower()) if w not in ("on", "of", "the", "for", "light", "heavy", "distant", "sound", "sounds", "winter")]
    for pg in (r.get("query") or {}).get("pages", {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata") or {}
        lic = ((m.get("LicenseShortName") or {}).get("value") or "").lower().replace("-", " "); dur = float(ii.get("duration") or 0)
        libre = "cc0" in lic or "public domain" in lic or lic == "pd"
        cc_by = lic.startswith("cc by") and not any(x in lic for x in (" sa", " nc", " nd"))
        if not (libre or cc_by): continue
        if dur and dur < 60: continue
        t = pg.get("title", "").replace("File:", "")
        if any(p in t.lower() for p in MUSICA): continue
        if clave and not any(re.search(r"\b" + w[:4], t.lower()) for w in clave): continue
        ok.append({"id": "commons:" + str(pg.get("pageid")), "title": t, "creator": re.sub("<[^>]+>", "", (m.get("Artist") or {}).get("value") or "")[:80],
                   "license": "cc0" if "cc0" in lic else ("pdm" if libre else lic.upper()), "url": ii.get("url"),
                   "foreign_landing_url": ii.get("descriptionurl"), "duration": dur * 1000})
    ok.sort(key=lambda x: (0 if x["license"] in ("cc0", "pdm") else 1, -(x.get("duration") or 0))); return ok

def bajar_pista(x, nombre):
    ext = os.path.splitext(x["url"].split("?")[0])[1].lower(); crudo = os.path.join(OUT, "_" + nombre + ext)
    with urllib.request.urlopen(urllib.request.Request(x["url"], headers={"User-Agent": "fabrica-reels/1.0 (videos para dormir)"}), timeout=120) as r, open(crudo, "wb") as f:
        f.write(r.read())
    wav = os.path.join(OUT, "_" + nombre + ".f32")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", crudo, "-ac", "2", "-ar", "48000", "-af",
         "highpass=f=40,lowpass=f=14000", "-f", "f32le", wav])
    a = np.fromfile(wav, dtype=np.float32).reshape(-1, 2); os.remove(wav); os.remove(crudo)
    return a

def sin_saltos(a, xf=8):
    """Bucle que empalma: el final se funde con el principio en xf segundos."""
    n = int(48000 * xf)
    if len(a) < 3 * n: raise ValueError("pista corta")
    sal = a[:len(a) - n].copy(); t = np.linspace(0, 1, n)[:, None]
    sal[:n] = a[:n] * np.sqrt(t) + a[len(a) - n:] * np.sqrt(1 - t)
    return sal

def guardar(a, ruta):
    tmp = ruta + ".f32"; a.astype(np.float32).tofile(tmp)
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", "48000", "-ac", "2", "-i", tmp, "-c:a", "aac", "-b:a", "160k", ruta])
    os.remove(tmp)

def _filtro(x, lo, hi):
    """Pasa-banda por FFT (sin librerías extra)."""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / 48000)
    X[(f < lo) | (f > hi)] = 0; return np.fft.irfft(X, len(x)).astype(np.float32)

def sintetico(tipo, seg=180):
    """Sonidos hechos por nosotros (100 % propios, sin licencias): fuego de chimenea, viento suave, ronroneo de gato y lluvia."""
    n = 48000 * seg; rng = np.random.default_rng(seg + len(tipo)); t = np.arange(n) / 48000
    if tipo == "fuego":
        base = _filtro(np.cumsum(rng.standard_normal(n)).astype(np.float32), 30, 350)
        base = base / (np.abs(base).max() + 1e-9) * (0.25 + 0.08 * np.sin(2 * np.pi * t / 9.0))
        cr = np.zeros(n, np.float32)
        for _ in range(int(seg * 7)):
            i = rng.integers(0, n - 2000); L = int(rng.integers(40, 900)); amp = float(min(1.0, rng.lognormal(-2.2, 0.8)))
            cr[i:i + L] += (rng.standard_normal(L) * np.exp(-np.arange(L) / (L / 4)) * amp).astype(np.float32)
        cr = np.diff(cr, prepend=0).astype(np.float32)   # realza los agudos de cada chasquido sin "eco" del filtro
        hiss = _filtro(rng.standard_normal(n).astype(np.float32), 3000, 9000) * 0.0015
        a = base * 3.0 + cr * 0.5 + hiss
    elif tipo == "viento":
        a = _filtro(rng.standard_normal(n).astype(np.float32), 120, 900)
        mod = 0.55 + 0.25 * np.sin(2 * np.pi * t / 17) + 0.15 * np.sin(2 * np.pi * t / 7.3 + 1) + 0.05 * np.sin(2 * np.pi * t / 3.1)
        a = a / (np.abs(a).max() + 1e-9) * mod * 0.5
    elif tipo == "ronroneo":
        ruido = _filtro(rng.standard_normal(n).astype(np.float32), 40, 450)
        pulso = (0.5 + 0.5 * np.sin(2 * np.pi * 26 * t)) ** 3          # ~26 golpes por segundo
        resp = np.clip(np.sin(2 * np.pi * t / 3.4), 0, 1) * 0.9 + 0.25      # inhala y exhala cada ~3,4 s
        a = ruido / (np.abs(ruido).max() + 1e-9) * pulso * resp * 0.8
    elif tipo == "lluvia":   # 24-dic: lluvia propia (Commons trajo una canción de 1923 en vez de lluvia)
        cama = _filtro(rng.standard_normal(n).astype(np.float32), 500, 7000)
        cama = cama / (np.abs(cama).max() + 1e-9) * (0.8 + 0.12 * np.sin(2 * np.pi * t / 23) + 0.06 * np.sin(2 * np.pi * t / 6.1))
        fondo = _filtro(rng.standard_normal(n).astype(np.float32), 80, 400); fondo = fondo / (np.abs(fondo).max() + 1e-9) * 0.35
        gotas = np.zeros(n, np.float32)
        for _ in range(int(seg * 60)):    # ~60 gotitas por segundo contra el vidrio
            i = rng.integers(0, n - 400); L = int(rng.integers(30, 240)); amp = float(min(1.0, rng.lognormal(-2.6, 0.6)))
            gotas[i:i + L] += (rng.standard_normal(L) * np.exp(-np.arange(L) / (L / 5)) * amp).astype(np.float32)
        gotas = np.diff(gotas, prepend=0).astype(np.float32)
        a = cama * 0.5 + fondo + gotas * 0.35
    else: raise ValueError(tipo)
    a = a / (float(np.sqrt((a ** 2).mean())) + 1e-9) * 0.12      # volumen por energía, no por el pico más alto
    a = (np.tanh(a * 2.2) / 2.2).astype(np.float32)               # recorta suave los chasquidos fuertes
    return np.stack([a, np.roll(a, 240)], axis=1)   # estéreo leve

def sonido():
    creditos, pistas = [], []
    if SONIDOS:   # de la cola: una pista por búsqueda ("a|b" = alternativas; "sint:x" = sonido hecho por nosotros)
        for q in SONIDOS:
            listo = False
            for alt in q.split("|"):
                if alt.startswith("sint:"):
                    a = sin_saltos(sintetico(alt[5:])); pistas.append(a); listo = True
                    creditos.append({"id": alt, "titulo": {"fuego": "Fuego de chimenea", "viento": "Viento suave", "ronroneo": "Ronroneo de gato", "lluvia": "Lluvia suave"}.get(alt[5:], alt[5:]),
                                     "autor": "creado por el canal", "licencia": "propio", "fuente": "sonido sintetizado", "segundos": round(len(a) / 48000)})
                    print("Pista propia (sintetizada):", alt[5:]); break
                try:
                    for x in commons(alt)[:8]:
                        if any(x["id"] == c["id"] for c in creditos): continue
                        try: a = sin_saltos(bajar_pista(x, f"p{len(pistas)}"))
                        except Exception as e: print("Pista descartada:", str(e)[:80]); continue  # noqa: BLE001
                        pistas.append(a); creditos.append({"id": x["id"], "titulo": x.get("title"), "autor": x.get("creator"), "licencia": x.get("license"),
                                                            "fuente": x.get("foreign_landing_url"), "segundos": round(len(a) / 48000)})
                        print("Pista (Commons):", alt, "->", x.get("title"), x.get("license"), round(len(a) / 48000), "s"); listo = True; break
                except Exception as e: print("Commons falló con", alt, str(e)[:100])  # noqa: BLE001
                if listo: break
        if not pistas: sys.exit("Commons no dio sonido libre para " + ", ".join(SONIDOS))
        for i, a in enumerate(pistas): guardar(a, os.path.join(OUT, f"lluvia_{i + 1}.m4a"))
        json.dump(creditos, open(os.path.join(OUT, "creditos.json"), "w"), ensure_ascii=False, indent=1)
        return creditos
    for q, mn, mx in [("heavy rain", 90000, 1800000), ("rain on window", 90000, 1800000), ("rain", 60000, 1800000), ("thunder distant rain", 60000, 1800000)]:
        try:
            for x in openverse(q, mn, mx)[:6]:
                if any(x["id"] == c["id"] for c in creditos): continue
                try: a = sin_saltos(bajar_pista(x, f"p{len(pistas)}"))
                except Exception as e: print("Pista descartada:", str(e)[:80]); continue  # noqa: BLE001
                pistas.append(a); creditos.append({"id": x["id"], "titulo": x.get("title"), "autor": x.get("creator"), "licencia": x.get("license"),
                                                    "fuente": x.get("foreign_landing_url") or x.get("url"), "segundos": round(len(a) / 48000)})
                print("Pista:", x.get("title"), "-", x.get("creator"), x.get("license"), round(len(a) / 48000), "s")
                break
        except Exception as e: print("Openverse falló con", q, str(e)[:100])  # noqa: BLE001
        if len(pistas) >= 2: break
    if len(pistas) < 2:
        for q in ["heavy rain", "rain sound", "rain"]:
            try:
                for x in commons(q)[:8]:
                    if any(x["id"] == c["id"] for c in creditos): continue
                    try: a = sin_saltos(bajar_pista(x, f"p{len(pistas)}"))
                    except Exception as e: print("Pista descartada:", str(e)[:80]); continue  # noqa: BLE001
                    pistas.append(a); creditos.append({"id": x["id"], "titulo": x.get("title"), "autor": x.get("creator"), "licencia": x.get("license"),
                                                        "fuente": x.get("foreign_landing_url"), "segundos": round(len(a) / 48000)})
                    print("Pista (Commons):", x.get("title"), "-", x.get("creator"), x.get("license"), round(len(a) / 48000), "s")
                    if len(pistas) >= 2: break
            except Exception as e: print("Commons falló con", q, str(e)[:100])  # noqa: BLE001
            if len(pistas) >= 2: break
    if not pistas: sys.exit("No hubo lluvia libre en Openverse ni en Commons")
    for i, a in enumerate(pistas): guardar(a, os.path.join(OUT, f"lluvia_{i + 1}.m4a"))
    json.dump(creditos, open(os.path.join(OUT, "creditos.json"), "w"), ensure_ascii=False, indent=1)
    return creditos

def mezcla(segundos, destino_audio):
    """Mezcla las pistas en bucle (largos distintos = casi no se repite) con volumen bajo y parejo para dormir."""
    ent, filtros = [], []
    pistas = sorted(p for p in os.listdir(OUT) if p.startswith("lluvia_") and p.endswith(".m4a"))
    for i, p in enumerate(pistas):
        ent += ["-stream_loop", "-1", "-i", os.path.join(OUT, p)]
        filtros.append(f"[{i}:a]volume={1.0 if i == 0 else 0.55}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(pistas))) + f"amix=inputs={len(pistas)}:normalize=0[m];" if len(pistas) > 1 else "[a0]anull[m];"
    cad = ";".join(filtros) + ";" + mix + f"[m]acompressor=threshold=-32dB:ratio=6:attack=20:release=1500:makeup=1,loudnorm=I=-26:TP=-3:LRA=4,afade=t=in:d=4[s]"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *ent, "-filter_complex", cad, "-map", "[s]", "-t", str(segundos),
         "-ar", "48000", "-c:a", "aac", "-b:a", "160k", destino_audio])

def miniatura(ruta_img, destino):
    im = Image.open(ruta_img).convert("RGB")
    esc = max(1280 / im.width, 720 / im.height); im = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS)
    x0, y0 = (im.width - 1280) // 2, (im.height - 720) // 2; im = im.crop((x0, y0, x0 + 1280, y0 + 720))
    som = Image.new("RGBA", im.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(som)
    for i in range(260): ds.line([(0, 720 - i), (1280, 720 - i)], fill=(0, 0, 0, int(190 * (1 - i / 260))))
    im = Image.alpha_composite(im.convert("RGBA"), som)
    try:
        f1 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 88)
        f2 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 52)
    except OSError: f1 = f2 = ImageFont.load_default()
    d = ImageDraw.Draw(im)
    t1, t2 = (ITEM.get("miniatura") or ["", ""]) if ITEM else ("LLUVIA EN VICE CITY", "3 HORAS PARA DORMIR")
    for txt, fnt, y, col in [(t1, f1, 520, (255, 255, 255)), (t2, f2, 625, (120, 230, 255))]:
        if not txt: continue
        while d.textlength(txt, font=fnt) > 1220 and fnt.size > 24: fnt = ImageFont.truetype(fnt.path, fnt.size - 4)
        w = d.textlength(txt, font=fnt); x = (1280 - w) / 2
        d.text((x + 4, y + 4), txt, font=fnt, fill=(0, 0, 0, 220)); d.text((x, y), txt, font=fnt, fill=col)
    im.convert("RGB").save(destino, quality=92)

def main():
    img = os.path.join(OUT, "imagen.png"); loop = os.path.join(OUT, "bucle_60s.mp4")
    if os.environ.get("REUSAR") == "si" and os.path.exists(img) and os.path.exists(loop):
        # Usa la imagen, el bucle y la lluvia ya aprobados de otra corrida (no se vuelve a crear nada).
        creditos = json.load(open(os.path.join(OUT, "creditos.json"))); print("Reuso piezas aprobadas:", sorted(os.listdir(OUT)))
        liviano = os.path.join(OUT, "_bucle_liviano.mp4")
        # 24-dic: tope de video (VIDEO_KBPS) para que 3 h quepan en menos de 2 GB (límite de la ruta de subida)
        kb = int(os.environ.get("VIDEO_KBPS", "2500") or 2500)
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", loop, "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-maxrate", f"{kb}k",
             "-bufsize", f"{kb * 2}k", "-tune", "film", "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-movflags", "+faststart", liviano])
        loop = liviano
    else:
        imagen(img)
        creditos = sonido()
        miniatura(img, os.path.join(OUT, "miniatura.jpg"))
        bucle(fondo(img), loop)
        mezcla(60, os.path.join(OUT, "_muestra.m4a"))
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", loop, "-i", os.path.join(OUT, "_muestra.m4a"), "-map", "0:v", "-map", "1:a",
             "-vf", "fade=t=in:d=3", "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "copy",
             "-shortest", "-movflags", "+faststart", os.path.join(OUT, "muestra_1min.mp4")])
        os.remove(os.path.join(OUT, "_muestra.m4a"))
    if HORAS > 0:
        seg = int(HORAS * 3600); vueltas = math.ceil(seg / SEG)
        mezcla(seg, os.path.join(OUT, "_largo.m4a"))
        final = os.path.join(OUT, f"video_{HORAS:g}h.mp4")
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-stream_loop", str(vueltas), "-i", loop, "-i", os.path.join(OUT, "_largo.m4a"),
             "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", str(seg), "-movflags", "+faststart", final])
        os.remove(os.path.join(OUT, "_largo.m4a"))
        if loop.endswith("_bucle_liviano.mp4"): os.remove(loop)
        dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format=size", "-of", "json", final], capture_output=True, text=True).stdout
        print("Video largo:", dur.replace("\n", " "))
        if os.path.getsize(final) > 1_950_000_000: sys.exit("El video largo pesa más de 1,95 GB: bajar VIDEO_KBPS")
        # Revisión: volumen parejo en tres partes (inicio, mitad, final) para que nada despierte.
        for ini in (0, seg // 2, seg - 300):
            r = subprocess.run(["ffmpeg", "-nostdin", "-nostats", "-ss", str(ini), "-t", "300", "-i", final, "-vn", "-af", "ebur128", "-f", "null", "-"],
                               capture_output=True, text=True).stderr
            m = re.findall(r"M:\s*(-?[0-9.]+)", r); vals = [float(x) for x in m if float(x) > -70]
            print(f"Volumen desde {ini // 60} min: promedio {sum(vals) / max(len(vals), 1):.1f}, máximo {max(vals, default=0):.1f} (LUFS momentáneo)")
    cred = "\n".join(f"- {c['titulo']}: creado por el canal" if c.get("licencia") == "propio" else
                     f"- \"{c['titulo']}\" de {c['autor']} ({str(c['licencia']).upper()}), {c['fuente']}" for c in creditos)
    # Regla de títulos (19-dic, pedido del dueño: "un nombre que la gente los encuentre"): primero la frase que la gente
    # busca ("Lluvia Relajante para Dormir", "Sonido de Lluvia"), después el juego, y al final horas y "Sin Anuncios
    # Durante el Video" (lo usan los más vistos en español). Árabe: "أصوات المطر للنوم" + horas + "الأرق". Máx. ~100 letras.
    if ITEM:
        open(os.path.join(OUT, "titulo_y_descripcion.txt"), "w").write(
            f"CANAL: {ITEM['canal']}\n\nTÍTULO:\n{ITEM['titulo']}\n\nDESCRIPCIÓN:\n{ITEM['descripcion']}\n\n"
            "Imagen creada con IA. No es material oficial de ningún juego.\n\nSonidos libres (dominio público o CC BY, con su crédito):\n" + cred +
            f"\n\n{ITEM.get('etiquetas', '')}\n\nMARCA AL SUBIR: No es contenido creado para niños. Visibilidad: Privado.\n")
        print("Listo:", sorted(os.listdir(OUT))); return
    open(os.path.join(OUT, "titulo_y_descripcion.txt"), "w").write(
        "TÍTULO:\nLluvia Relajante para Dormir en Vice City 🌧️ GTA 6 | 3 Horas, Sin Anuncios Durante el Video\n\nDESCRIPCIÓN:\n"
        "Sonido de lluvia relajante para dormir profundamente: llueve de noche sobre Vice City y las luces de neón se reflejan "
        "en las calles mojadas. 3 horas de lluvia suave con truenos lejanos para dormir, descansar, estudiar o calmar el insomnio, "
        "sin música y sin anuncios durante el video.\n\nImagen creada con IA, inspirada en GTA 6. "
        "No es material oficial de Rockstar Games.\n\nSonido de lluvia libre (dominio público):\n" + cred +
        "\n\n#LluviaParaDormir #SonidoDeLluvia #GTA6 #ViceCity #DormirProfundamente\n")
    print("Listo:", sorted(os.listdir(OUT)))

if __name__ == "__main__": main()
