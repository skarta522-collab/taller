# Fábrica de reels Nivel Pro.
# Uso: python3 motor/hacer_reel.py reels/mi_reel.json   ->  salida/<clave>.mp4
# Todo lo que cambia de un reel a otro va en el archivo .json (ver reels/LEEME.md).
import json, sys, os, re, subprocess, asyncio, shutil, time, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUS = os.path.join(RAIZ, "musica")
MUSICAS = {  # pista de "construcción" (antes de la revelación): archivo, inicio, duración de un pulso
    "aventura": ["aventura.mp3", 20.02, 0.444],
    "suspenso": ["suspenso.mp3", 20.32, 0.638],
}
VOCES = {"dalia": ["es-MX-DaliaNeural", "-6%", "-3Hz"],  # 17-dic: "a veces suena robótica": menos cambio de tono (antes -10%, -10Hz)
         "jorge": ["es-MX-JorgeNeural", "+0%", "+0Hz"],  # 17-dic 7:15 pm: también elegido (ajuste de la muestra)
         # 17-dic 7:14 pm: el dueño eligió estas dos (mismo ajuste de las muestras que escuchó)
         "alonso": ["es-US-AlonsoNeural", "+0%", "+0Hz"], "paloma": ["es-US-PalomaNeural", "+0%", "+0Hz"],
         # 19-dic: canales por idioma (voces nativas más usadas en Shorts de gaming; se rotan y se mide cuál rinde)
         "en_andrew": ["en-US-AndrewNeural", "+0%", "+0Hz"], "en_brian": ["en-US-BrianNeural", "+0%", "+0Hz"], "en_ava": ["en-US-AvaNeural", "+0%", "+0Hz"],
         "de_conrad": ["de-DE-ConradNeural", "+0%", "+0Hz"], "de_florian": ["de-DE-FlorianMultilingualNeural", "+0%", "+0Hz"], "de_seraphina": ["de-DE-SeraphinaMultilingualNeural", "+0%", "+0Hz"],
         "ar_hamed": ["ar-SA-HamedNeural", "+0%", "+0Hz"], "ar_shakir": ["ar-EG-ShakirNeural", "+0%", "+0Hz"], "ar_zariyah": ["ar-SA-ZariyahNeural", "+0%", "+0Hz"]}
# Cierre y cartel por idioma (los de otros idiomas no llevan el WhatsApp de Colombia: invitan a suscribirse)
CIERRES = {"en": ["SUBSCRIBE FOR MORE", "GTA 6 SECRETS EVERY DAY", "SUBSCRIBE", "", "NEW TRICKS EVERY DAY"],
           "de": ["ABONNIEREN FÜR MEHR", "JEDEN TAG NEUE GTA 6 GEHEIMNISSE", "ABONNIEREN", "", "NEUE TRICKS JEDEN TAG"],
           "ar": ["اشترك للمزيد", "أسرار GTA 6 كل يوم", "اشترك", "", "خدع جديدة كل يوم"]}
PORTADA = {"en": "{j}\\NTRICK", "de": "{j}\\NTRICK", "ar": "خدعة في\\N{j}"}
CIERRE_DEFECTO = ["CIENTOS DE JUEGOS", "EN TU CONSOLA O PC", "ESCRÍBENOS AL WHATSAPP",
                  "320 279 9422", "ACTIVADO EN MINUTOS · GARANTÍA Y SOPORTE"]

CORTOS = {"grand theft auto vi": "GTA 6", "grand theft auto v": "GTA 5", "red dead redemption 2": "RDR 2", "call of duty: black ops 7": "BLACK OPS 7", "forza horizon 5": "FORZA HORIZON 5"}
def portada(C):  # 18-dic: "TRUCO PARA GTA 6" grande al arrancar (solo trucos)
    if C.get("tipo") != "truco" and not str(C.get("serie", "")).upper().startswith("TRUCO"): return ""
    j = str(C.get("juego", "")).strip(); c = CORTOS.get(j.lower(), j.upper())
    if len(c) > 18: c = c.split(":")[0][:18].strip()
    if C.get("idioma") in PORTADA: return PORTADA[C["idioma"]].format(j=c or "GTA 6")
    return ("TRUCO PARA\\N" + c) if c else "TRUCO"

def run(cmd): subprocess.run(cmd, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))

def momentos_auto(d):
    """Si el guion no marca los momentos, reparte el video fuente: gancho a 1/3, recorrido por todo,
    revelación en el último tercio y final cerca del cierre."""
    p = lambda f: round(max(0.3, min(d - 2.0, d * f)), 2)
    return {"gancho": p(0.33), "recorrido": [p(0.10 + i * 0.065) for i in range(12)],  # 18-dic: sin el arranque del tráiler (logos, clasificación, premios en negro)
            "revelacion": [p(0.70), p(0.75), p(0.80), p(0.85)], "final": [p(0.88), p(0.92), p(0.60)]}

def momentos_vivos(src, d):
    """19-dic (idea tomada de ClippedAI/OpenShorts: elegir los mejores momentos de un video largo): en clips propios de
    Xbox se saltan las partes muertas (pantalla negra, menú quieto como "Control desconectado") y se reparten los cortes
    solo por la parte con acción. Usa ffmpeg (freezedetect y blackdetect), sin nada que instalar."""
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "info", "-i", src, "-an", "-vf", "scale=320:-2,freezedetect=n=0.003:d=1.5,blackdetect=d=0.8:pix_th=0.12",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=300).stderr
        malos = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r)]
        ini = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r)]; fin = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", r)]
        malos += [(a, fin[i] if i < len(fin) else d) for i, a in enumerate(ini)]
        buenos, t = [], 0.0
        for a, b in sorted(malos):
            if a > t + 1: buenos.append((t, a))
            t = max(t, b)
        if d > t + 1: buenos.append((t, d))
        total = sum(b - a for a, b in buenos)
        if not buenos or total < 8: return momentos_auto(d)
        def p(fr):
            x = fr * total
            for a, b in buenos:
                if x <= b - a: return round(max(a + 0.3, min(b - 1.0, a + x)), 2)
                x -= b - a
            return round(buenos[-1][1] - 1.0, 2)
        print("Clip propio: uso", round(total), "s con acción de", round(d), "s (salto", round(d - total), "s muertos)")
        return {"gancho": p(0.33), "recorrido": [p(0.04 + i * 0.075) for i in range(12)],
                "revelacion": [p(0.70), p(0.75), p(0.80), p(0.85)], "final": [p(0.88), p(0.92), p(0.60)]}
    except Exception as e:  # noqa: BLE001
        print("No pude buscar partes muertas:", str(e)[:80]); return momentos_auto(d)

def bajar_video(url, destino):
    if os.path.exists(destino): return
    if url.startswith("despensa:"):  # 28-dic: juego sin tráiler en las tiendas (Fortnite, Minecraft...): un pedacito de la despensa de apoyo
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import despensa_clips
        for x in despensa_clips.para_reel(url[9:], "", 3, idioma="es", youtube=True): despensa_clips.bajar_pedacito(x, destino); return
        sys.exit("No hay pedacitos de " + url[9:])
    if url.startswith("rama:"):  # 18-dic: clip propio de Xbox guardado en una rama privada (rama:clips-xbox/archivo.mp4)
        rama, ruta = url[5:].split("/", 1)
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import candado
        try: candado.de_rama(rama, ruta, destino); return  # 1-ene: por la API, sin git (un candado viejo frenaba todos los clips propios)
        except Exception as e: print("La API no dio el clip propio, pruebo con git:", str(e)[:60]); candado.libre()  # noqa: BLE001
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", rama], cwd=RAIZ, check=True)
        with open(destino, "wb") as o: subprocess.run(["git", "show", "FETCH_HEAD:" + ruta], cwd=RAIZ, stdout=o, check=True)
        return
    if os.path.exists(os.path.join(RAIZ, url)):
        shutil.copy(os.path.join(RAIZ, url), destino); return
    if url.lower().split("?")[0].endswith((".mp4", ".mov", ".webm")):
        urllib.request.urlretrieve(url, destino); return
    # enlaces de X / TikTok / otras redes: yt-dlp, sin cuentas ni cookies
    if ".m3u8" in url.lower():  # 1-ene: yt-dlp no arma las listas de la tienda Xbox ("Initialization fragment..."): primero ffmpeg
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", url, "-t", "600", "-c", "copy", destino], capture_output=True, timeout=600)
        if r.returncode == 0 and os.path.exists(destino) and os.path.getsize(destino) > 200000: return
        if os.path.exists(destino): os.remove(destino)
    run(["yt-dlp", "-q", "-f", "bv*+ba/b", "--merge-output-format", "mp4", "-o", destino, url])

async def voz(texto, nombre, salida, palabras):
    import edge_tts
    v, rate, pitch = VOCES.get(nombre, VOCES["dalia"])
    c = edge_tts.Communicate(texto, v, rate=rate, pitch=pitch, boundary="WordBoundary")
    W = []
    with open(salida, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7; W.append([ch["text"], round(s, 2), round(s + ch["duration"] / 1e7, 2)])
    json.dump(W, open(palabras, "w"), ensure_ascii=False)

def musica_libre():
    """19-dic (aprobado por el dueño): pista nueva de Openverse (sin llave), SOLO de dominio público (CC0 o PDM): se puede usar
    en reels con anuncios sin dar crédito ni pagar. Si no hay o no baja, el reel sigue con la música de siempre."""
    import random, urllib.parse
    try:
        q = random.choice(["epic cinematic", "action trailer", "suspense cinematic", "adventure orchestral", "electronic action"])
        url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode({"q": q, "license": "cc0,pdm", "page_size": 20})
        r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "fabrica-reels"}), timeout=40))
        ok = [x for x in r.get("results", []) if 60000 <= (x.get("duration") or 0) <= 400000 and str(x.get("license", "")).lower() in ("cc0", "pdm")
              and str(x.get("url", "")).lower().split("?")[0].endswith((".mp3", ".ogg", ".wav", ".flac"))]
        if not ok: print("Openverse sin pista libre para", q); return ""
        x = random.choice(ok); destino = "libre" + os.path.splitext(x["url"].split("?")[0])[1].lower()
        urllib.request.urlretrieve(x["url"], destino); run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", destino, "-ac", "2", "-ar", "44100", "libre.mp3"])
        print("Música libre:", x.get("title"), "-", x.get("creator"), "(", x.get("license"), ")"); return "libre.mp3"
    except Exception as e:  # noqa: BLE001
        print("Openverse no dio música:", str(e)[:100]); return ""

KOKORO_VOCES = {"es": ("em_alex", "ef_dora", "es"), "en": ("am_michael", "af_heart", "en-us")}  # Kokoro no tiene alemán ni árabe
def voz_kokoro(texto, nombre, salida, palabras):
    """19-dic (aprobado por el dueño): voz de respaldo Kokoro (modelo libre Apache 2.0, uso comercial permitido) cuando la voz
    de Microsoft no responde. Corre en la máquina, sin cuenta ni llave. Kokoro no da el tiempo de cada palabra: se reparte
    la duración según el largo de cada palabra (los subtítulos quedan casi exactos)."""
    lg = nombre.split("_")[0] if nombre[:3] in ("en_", "de_", "ar_") else "es"
    if lg not in KOKORO_VOCES: raise RuntimeError("Kokoro no tiene voz en " + lg)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "kokoro-onnx", "soundfile"], check=True)
    os.makedirs(os.path.expanduser("~/.kokoro"), exist_ok=True)
    rel = json.load(urllib.request.urlopen("https://api.github.com/repos/thewh1teagle/kokoro-onnx/releases/tags/model-files-v1.0", timeout=60))
    archivos = {}
    for a in rel.get("assets", []):
        if a["name"] in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
            p = os.path.expanduser("~/.kokoro/" + a["name"]); archivos[a["name"]] = p
            if not os.path.exists(p): urllib.request.urlretrieve(a["browser_download_url"], p)
    from kokoro_onnx import Kokoro
    import soundfile as sf
    k = Kokoro(archivos["kokoro-v1.0.int8.onnx"], archivos["voices-v1.0.bin"])
    hombre = not any(x in nombre for x in ("paloma", "dalia", "ava", "seraphina", "zariyah", "salome"))
    v = KOKORO_VOCES[lg][0 if hombre else 1]
    audio, sr = k.create(texto, voice=v, speed=1.05, lang=KOKORO_VOCES[lg][2])
    sf.write("kokoro.wav", audio, sr); run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", "kokoro.wav", "-b:a", "192k", salida])
    total = len(audio) / sr; ws = texto.split(); peso = [len(w) + 2 + (4 if w[-1:] in ".,;:?!" else 0) for w in ws]
    t, W = 0.15, []
    for w, p in zip(ws, peso):
        d = (total - 0.3) * p / sum(peso); W.append([w.strip("¿¡\"«»"), round(t, 2), round(t + d * 0.85, 2)]); t += d
    json.dump(W, open(palabras, "w"), ensure_ascii=False); print("Voz de respaldo Kokoro:", v)

def main():
    C = json.load(open(sys.argv[1]))
    C["titulo"] = re.sub(r"\s*#\d+\b", "", C.get("titulo", "")).strip()  # 22-dic: sin "#8" sin sentido en el título
    # 19-dic (pedido del dueño): todos los reels cierran invitando a seguir/suscribirse, antes del cierre de siempre
    if not C.get("idioma") and C.get("palabra_cierre", "Juega") in C["texto"] and "Síguenos" not in C["texto"]:
        pc = C.get("palabra_cierre", "Juega"); i = C["texto"].rfind(pc)
        C["texto"] = C["texto"][:i] + "Síguenos para más trucos. " + C["texto"][i:]
    k = C["clave"]
    trabajo = os.path.join(RAIZ, "trabajo", k); os.makedirs(trabajo, exist_ok=True)
    os.makedirs(os.path.join(RAIZ, "salida"), exist_ok=True)
    os.chdir(trabajo)
    for f in os.listdir(MUS):
        if not os.path.exists(f): os.symlink(os.path.join(MUS, f), f)
    LOGO = C.get("logo", "logo_np.png")  # vacio.png = sin logo (páginas que no son Nivel Pro)
    if C.get("pagina") in ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es") or C.get("idioma"):
        LOGO = os.path.join(os.path.dirname(LOGO), "vacio.png") if os.sep in LOGO else "vacio.png"  # 22-dic: YouTube nunca lleva el logo de Nivel Pro
    shutil.copy(os.path.join(RAIZ, "assets", LOGO), LOGO)

    # 1) video fuente
    src = "fuente.mp4"; bajar_video(C["video"], src)
    # 1b) mejorador de imagen: si el clip llega pequeño o borroso lo agranda y le da nitidez (si está bien, no lo toca)
    if C.get("mejorar", True):
        run(["python3", os.path.join(RAIZ, "calidad", "mejorar_clip.py"), src, "fuente_mejor.mp4"]); src = "fuente_mejor.mp4"

    # 2) voz gratis (edge-tts) + realce
    # 21-dic: la voz de Microsoft a veces corta la conexión un momento (pasó con el árabe). Antes de Kokoro (que no tiene
    # árabe ni alemán) se reintenta con espera y luego con otra voz nativa del mismo idioma.
    vz = C.get("voz", "dalia"); pref = vz.split("_")[0] + "_" if vz[:3] in ("en_", "de_", "ar_") else None
    idioma = C.get("idioma") or "es"
    # 22-dic (hilo de voces): el texto se limpia antes de la voz (nombres en inglés escritos como suenan, "Crátox", sin
    # puntuación doble, español latino); los subtítulos siguen mostrando las palabras originales.
    dicho, mapa_voz = C["texto"], {}
    try:
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import voz_limpia
        malos = voz_limpia.problemas(C["texto"], idioma)
        if idioma == "ar" and malos: sys.exit("GUION ÁRABE RECHAZADO: " + "; ".join(malos))
        import revisor_texto  # 22-dic: instrucciones coladas, idiomas mezclados, frases cortadas, venta en YouTube
        YT_PAG = ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es")
        malos_t = revisor_texto.problemas(re.sub(r"\.\.+", ".", C["texto"]), idioma, C.get("pagina") in YT_PAG)
        if malos_t: print("GUION CON TEXTO DAÑADO:", "; ".join(malos_t)); sys.exit(8)
        C["texto"] = re.sub(r"(?<!\.)\.\.(?!\.)", ".", C["texto"])
        dicho, mapa_voz = voz_limpia.preparar(C["texto"], idioma)
        if idioma == "es" and re.search(r"\bKratox\b", dicho):
            dicho = re.sub(r"\bKratox\b", "Crátox", dicho); mapa_voz["Crátox"] = "Kratox"
    except SystemExit: raise
    except Exception as e: print("Limpieza de voz no aplicada:", str(e)[:80])  # noqa: BLE001
    del_idioma = [x for x in VOCES if (x.startswith(pref) if pref else not x[:3] in ("en_", "de_", "ar_")) and x != vz and x != "dalia"]
    intentos = [vz, vz] + del_idioma[:2]
    hecho = False
    insp = None
    try:
        import importlib.util as _iu
        if _iu.find_spec("faster_whisper"): sys.path.insert(0, os.path.join(RAIZ, "calidad")); import inspector_voz as insp
    except Exception: insp = None  # noqa: BLE001
    for n_i, v in enumerate(intentos):
        try:
            asyncio.run(voz(dicho, v, "vo_raw.mp3", f"vo_{k}_words.json"))
            if os.path.getsize("vo_raw.mp3") < 2000: raise RuntimeError("la voz salió vacía")
        except Exception as e:  # noqa: BLE001
            print("Voz de Microsoft falló (", v, "):", str(e)[:80]); time.sleep(15 * (n_i + 1)); continue
        if insp and os.environ.get("INSPECTOR_VOZ", "si") == "si":  # 22-dic: Whisper revisa que no repita ni se coma palabras
            try:
                ok, inf = insp.revisar("vo_raw.mp3", dicho, idioma)
                print("Inspector de voz:", "bien" if ok else "MAL", inf.get("error_pct"), "%", inf.get("problemas", [])[:3])
                if not ok: continue
            except Exception as e: print("Inspector de voz no corrió:", str(e)[:80])  # noqa: BLE001
        if v != vz: print("Voz de respaldo del mismo idioma:", v)
        hecho = True; break
    if not hecho and idioma == "en":  # 22-dic: Kokoro solo en inglés (en español suena extranjera)
        print("Uso Kokoro"); voz_kokoro(dicho, vz, "vo_raw.mp3", f"vo_{k}_words.json"); hecho = True
    if not hecho: sys.exit("LA VOZ NO PASÓ: ninguna voz del idioma salió bien")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", "vo_raw.mp3", "-af",
         "highpass=f=80,lowshelf=g=2:f=180,equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-20dB:ratio=3:attack=5:release=80,volume=1.4", f"vo_{k}_fx.mp3"])
    W = json.load(open(f"vo_{k}_words.json"))
    if mapa_voz:
        try: W = voz_limpia.devolver(W, mapa_voz)
        except Exception: pass  # noqa: BLE001

    def wt(word, n=1):
        if isinstance(word, list): word, n = word
        c = 0
        for w in W:
            if w[0].strip("¿?¡!.,:;…؟،؛\"«»") == word:
                c += 1
                if c == n: return w[1] + 0.4
        raise SystemExit(f"La palabra '{word}' (vez {n}) no está en el texto narrado.")

    # 3) mapa opcional
    inserts = []
    m = C.get("mapa")
    if m:
        img = "mapa.png"
        if m.get("imagen_lista"):
            shutil.copy(os.path.join(RAIZ, m["imagen_lista"]), img)
        else:
            base = os.path.join(RAIZ, m["base"])
            run(["python3", os.path.join(RAIZ, "motor", "mapa.py"), base, img, *map(str, m["recorte"] + m["marca"])])
        inserts.append({"img": img, "start": wt(m["desde"]), "end": wt(m["hasta"]), "y": m.get("y", 300), "w": m.get("ancho", 680)})

    # 4) música que cambia en el momento exacto
    vo = f"vo_{k}_fx.mp3"; vod = dur(vo); princ = vod + 0.8; total = princ + 4.5
    sin_guarda = False
    try:
        hook = wt(C.get("palabra_guarda", "Guarda")) - 0.2
    except SystemExit:
        if "palabra_guarda" in C: raise
        # los reels de historia no dicen "Guarda este video": la música cambia al terminar la primera frase
        n = len(re.split(r"(?<=[.?!…])\s+", C["texto"].strip())[0].split())
        hook = (W[n][1] if n < len(W) else 3.0) - 0.2; sin_guarda = True
    rev = wt(C["palabra_revelacion"]) + C.get("ajuste_revelacion", 0)
    if sin_guarda or hook > rev - 2.0:  # 19-dic: si "Guarda" queda después de "Mira", la música se cortaba en negativo y el reel fallaba
        hook = max(1.0, min(hook, rev - 2.0))
        print(f"Sin 'Guarda': la música cambia al final de la primera frase ({hook:.1f} s).")
    close = wt(C.get("palabra_cierre", "Juega")) - 0.3
    if C.get("musica") == "libre":
        pista = musica_libre()
        if pista: MUSICAS["libre"] = [pista, 8.0, 0.5]
    if C.get("musica", "aventura") not in MUSICAS:  # música sin pulso medido: usar la de aventura en vez de caerse
        print("Música", C["musica"], "sin pulso medido: uso aventura."); C["musica"] = "aventura"
    B = MUSICAS[C.get("musica", "aventura")]; vol0 = C.get("volumen_musica", 0.16 if C.get("musica", "aventura") == "aventura" else 0.14)  # 17-dic: música más baja, que se oiga la voz
    bl = rev - 0.8 - hook; rl = princ - rev; ms = lambda t: int(t * 1000)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y",
           "-ss", "20.17", "-t", f"{hook:.3f}", "-i", "burnt.mp3",
           "-ss", str(B[1]), "-t", f"{bl:.3f}", "-i", B[0],
           "-ss", "30.456", "-t", f"{rl:.3f}", "-i", "burnt.mp3",
           "-ss", "10.525", "-t", f"{total - princ:.3f}", "-i", "titans.mp3",
           "-f", "lavfi", "-t", "1.6", "-i", "aevalsrc='0.9*sin(2*PI*(55-25*t)*t)*exp(-3*t)':s=44100",
           "-f", "lavfi", "-t", "1.4", "-i", "anoisesrc=d=1.4:c=pink:r=44100:a=0.5"]
    fc = (f"[0:a]aresample=44100,volume=0.22,afade=t=out:st={hook - 0.3:.3f}:d=0.3[a];"
          f"[1:a]aresample=44100,volume='{vol0}+0.10*t/{bl:.3f}':eval=frame,afade=t=out:st={bl - 0.15:.3f}:d=0.15,adelay={ms(hook)}|{ms(hook)}[b];"
          f"[2:a]aresample=44100,volume='if(lt(t,2.8),0.12,if(lt(t,{close - rev:.3f}),0.15,0.09))':eval=frame,afade=t=out:st={rl - 0.3:.3f}:d=0.3,adelay={ms(rev)}|{ms(rev)}[c];"
          f"[3:a]aresample=44100,volume=0.22,afade=t=in:d=0.05,adelay={ms(princ)}|{ms(princ)}[d];"
          f"[4:a]asplit=3[k1][k2][k3];[k1]volume=0.9[k1v];[k2]volume=0.7,adelay={ms(rev)}|{ms(rev)}[k2v];[k3]volume=0.5,adelay={ms(princ)}|{ms(princ)}[k3v];"
          f"[5:a]highpass=f=400,volume='0.05+0.25*t/1.4':eval=frame,adelay={ms(rev - 2.2)}|{ms(rev - 2.2)}[r];"
          f"[a][b][c][d][k1v][k2v][k3v][r]amix=inputs=8:normalize=0:duration=longest,apad,atrim=end={total:.3f},alimiter=limit=0.9[o]")
    run(cmd + ["-filter_complex", fc, "-map", "[o]", "-ac", "2", "-ar", "44100", f"mus_{k}.wav"])

    # 4b) 17-dic: lo que dice la voz se ve en pantalla. Cada escena (el arma, el vehículo, el nivel...) sale con su foto y su
    # nombre justo cuando la voz la nombra, hasta la siguiente. Si una foto no baja, el reel no se hace (no se muestra algo que no es).
    def foto(u, i, etiqueta, recreada, marca=False):
        crudo = f"foto{i}_raw"
        if os.path.exists(os.path.join(RAIZ, u)): shutil.copy(os.path.join(RAIZ, u), crudo)
        else:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r: open(crudo, "wb").write(r.read())
        ilus = {"en": "ILLUSTRATION", "de": "ILLUSTRATION", "ar": "رسم توضيحي"}.get(C.get("idioma"), "ILUSTRACIÓN")
        open(f"etq{i}.txt", "w").write(etiqueta.upper() + (f"  ({ilus})" if recreada == "lugar" else ""))
        # 19-dic: Montserrat no tiene letras árabes; en árabe va DejaVu y las letras se unen bien (text_shaping, con harfbuzz)
        fuentes = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",) if C.get("idioma") == "ar" else (os.path.expanduser("~/.fonts/Montserrat-ExtraBold.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
        fuente = next((f for f in fuentes if os.path.exists(f)), "")
        tam = 30  # 22-dic: el rótulo se achica hasta caber en el ancho (antes salía cortado: "ÜDEN VON VICE COUNTY · ROTES GEBÄUD")
        try:
            from PIL import ImageFont
            txt = open(f"etq{i}.txt").read()
            while tam > 16 and ImageFont.truetype(fuente, tam).getlength(txt) > 650: tam -= 1
            if ImageFont.truetype(fuente, tam).getlength(txt) > 650:  # ni así cabe: se acorta por palabras
                pal = txt.split()
                while pal and ImageFont.truetype(fuente, tam).getlength(" ".join(pal) + "…") > 650: pal.pop()
                open(f"etq{i}.txt", "w").write(" ".join(pal).rstrip(" ·,") + "…")
        except Exception as e: print("Rótulo sin medir:", str(e)[:60])  # noqa: BLE001
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", crudo, "-vf",
             "scale=680:500:force_original_aspect_ratio=increase,crop=680:500,"
             f"drawbox=x=0:y=440:w=680:h=60:color=black@0.72:t=fill,drawtext=fontfile={fuente}:textfile=etq{i}.txt:fontsize={tam}:fontcolor=0x39FF88:x=(w-tw)/2:y=(470-th/2)" + (":text_shaping=1," if C.get("idioma") == "ar" else ",") +
             "pad=692:512:6:6:white", "-frames:v", "1", f"foto{i}.png"])
        if marca:  # 18-dic: mapa de una guía: el punto queda en el centro; se marca grande para que se vea en el celular
            from PIL import Image, ImageDraw
            im = Image.open(f"foto{i}.png").convert("RGB"); d = ImageDraw.Draw(im); x, y = 346, 256
            for r, w, col in [(46, 12, (0, 0, 0)), (46, 7, (255, 40, 40))]: d.ellipse((x - r, y - r, x + r, y + r), outline=col, width=w)
            im.save(f"foto{i}.png")
        return f"foto{i}.png"
    if C.get("escenas"):
        E = []
        for x in C["escenas"]:
            try: E.append((wt(x["palabra"]) - 0.25, x))
            except SystemExit: print("La voz no dijo", x["palabra"], "- quito esa escena")
        E.sort(key=lambda z: z[0])
        for i, (a, x) in enumerate(E):
            img = foto(x["img"], i, x.get("etiqueta", ""), "lugar" if x.get("recreada") and x.get("tipo") in ("nivel", "lugar") else "", x.get("marca", False))  # si falla, el reel se cae: mejor que mostrar otra cosa
            sig = E[i + 1][0] - 0.1 if i + 1 < len(E) else close
            b = min(max(a + 2.5, sig), a + 6.0, close)
            if b - a >= 1.0: inserts.append({"img": img, "start": round(a, 2), "end": round(b, 2), "y": 374, "w": 692})
        print("Escenas en pantalla:", [(x.get("etiqueta"), round(a, 1)) for a, x in E])
    elif C.get("imagenes"):  # trucos viejos: fotos sueltas que se turnan
        fotos = []
        for i, u in enumerate(C["imagenes"][:4]):
            try: fotos.append(foto(u, i, "", False))
            except Exception as e: print("No bajó la imagen del truco", i, str(e)[:80])  # noqa: BLE001
        t, j = hook + 1.0, 0
        while fotos and t + 2.0 < close:
            inserts.append({"img": fotos[j % len(fotos)], "start": round(t, 2), "end": round(min(close, t + 4.0), 2), "y": 374, "w": 692}); t += 5.5; j += 1

    # 5) cortes al ritmo
    T = C.get("momentos") or (momentos_vivos(src, dur(src)) if str(C.get("video", "")).startswith("rama:") else momentos_auto(dur(src)))  # segundos del video fuente
    def fill(t0, t1, step, srcs):
        out = []; t = t0; i = 0
        while t < t1 - 0.05:
            d = min(step, t1 - t); out.append([src, srcs[i % len(srcs)], round(d, 3)]); t += d; i += 1
        return out
    fin_bg = [src, T["final"][0]]
    clips = [[src, T["gancho"], round(hook, 3)]] + fill(hook, rev, B[2] * 4, T["recorrido"]) + \
            fill(rev, close, 1.714, T["revelacion"]) + fill(close, princ, 3.43, T["final"])

    # 20-dic (prueba aprobada por el dueño): "imágenes animadas": el fondo son ilustraciones nuevas que se mueven
    # (zoom que entra o sale, paneo a un lado) y cambian en la palabra que dice la voz. Sin tráiler.
    try: os.remove(os.path.join(RAIZ, "salida", k + "_creditos.txt"))  # 22-dic: créditos solo de lo que de verdad se usa en ESTE intento
    except OSError: pass
    if C.get("animado"):
        A = []
        for x in C["animado"]:
            try: A.append((max(0.0, wt(x["palabra"]) - 0.15), x["img"] if os.path.isabs(x["img"]) else os.path.join(RAIZ, x["img"])))
            except SystemExit: pass
        A.sort()
        if not A: sys.exit("Reel animado sin ilustraciones")
        A[0] = (0.0, A[0][1])
        largo = princ + 5.0; partes_anim = []
        for i, (a, img) in enumerate(A):
            b = A[i + 1][0] if i + 1 < len(A) else largo
            d = max(0.6, b - a); fr = int(d * 30) + 1
            mov = ["z='min(zoom+0.0016,1.3)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
                   "z='if(eq(on,0),1.3,max(zoom-0.0016,1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
                   "z=1.2:x='(iw-iw/zoom)*on/%d':y='ih/2-(ih/zoom/2)'" % fr,
                   "z=1.2:x='(iw-iw/zoom)*(1-on/%d)':y='ih/2-(ih/zoom/2)'" % fr][i % 4]
            fn = f"anim{i}.mp4"
            prof = img.rsplit(".", 1)[0] + "_prof.png"
            wan = os.path.join(RAIZ, C["wan"]) if i == 0 and C.get("wan") else ""
            if wan and os.path.exists(wan):  # 20-dic: clip de IA (Wan) en la escena del gancho, luego sigue la imagen con 3D
                try:
                    dw = min(d, dur(wan))
                    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", wan, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dw:.3f}",
                         "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                         "-c:a", "aac", "-shortest", "wan0.mp4"])
                    partes_anim.append("wan0.mp4"); d -= dw; fr = int(d * 30) + 1
                    if d < 0.4: continue
                except Exception as e: print("Clip Wan no se pudo usar:", str(e)[:80])  # noqa: BLE001
            if os.path.exists(prof):  # 20-dic: movimiento de cámara 3D con la profundidad (parece video)
                try:
                    run(["python3", os.path.join(RAIZ, "motor", "paralaje.py"), img, prof, f"{d:.3f}", fn, str(i)])
                    partes_anim.append(fn); continue
                except Exception as e: print("Paralaje falló, uso zoom:", str(e)[:80])  # noqa: BLE001
            run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", img, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                 "-t", f"{d:.3f}", "-vf", f"scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,zoompan={mov}:d={fr}:s=1280x720:fps=30,"
                 "eq=saturation=1.15:contrast=1.05,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-shortest", fn])
            partes_anim.append(fn)
        open("anim.txt", "w").write("".join(f"file '{p}'\n" for p in partes_anim))
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "anim.txt", "-c", "copy", "animado.mp4"])
        clips = [["animado.mp4", 0, round(princ, 3)]]; fin_bg = ["animado.mp4", max(0.0, dur("animado.mp4") - 4.6)]
        print("Reel animado:", len(partes_anim), "escenas propias con movimiento")
        try: open(os.path.join(RAIZ, "salida", k + "_creditos.txt"), "w").write("Ilustraciones propias hechas con IA")
        except Exception: pass  # noqa: BLE001
    # 20-dic (pedido del dueño: "No quiero videos de fondo repetidos. A menos que sean pedacitos muy pequeños."):
    # las tomas de fondo se reparten entre todos los videos del juego y no repiten lo de los reels recientes.
    # Cada idioma lleva su propia cuenta (son canales distintos). Si no queda video libre: rechazado.
    if not C.get("animado"):  # 22-dic: también los reels con momentos marcados pasan por el control de fondos
        import fondos
        fuentes = fondos.traer_fuentes(C, src, bajar_video)
        if not fuentes and C.get("juego") and not k.startswith("errocode_"):
            print("RECHAZADO: no hay material libre para el fondo (no uso las tomas fijas del tráiler)"); sys.exit(7)
        if fuentes:
            todo = clips + [[src, T["final"][0], 4.5]]
            nuevos, repetido, reg = fondos.elegir(C, todo, fuentes, k)
            print("Fondo: segundos repetidos con reels recientes:", repetido)
            if repetido > float(os.environ.get("FONDOS_MAX_REPETIDO", "3")):
                print("RECHAZADO: el video de fondo repite %s s de reels recientes (no queda video libre de este juego)" % repetido); sys.exit(7)
            clips, fin_bg = nuevos[:-1], nuevos[-1]
            fondos.anotar(reg)
            try: open(os.path.join(RAIZ, "salida", k + "_creditos.txt"), "w").write("\n".join(fondos.creditos(reg)))
            except Exception: pass  # noqa: BLE001
    def tarjeta(c):
        fin = princ if c["hasta"] == "cierre" else wt(c["hasta"])
        return [c["texto"].upper(), wt(c["desde"]), fin, c.get("altura", 820)]
    S = {"key": k, "vo": vo, "words": f"vo_{k}_words.json", "logo": LOGO, "logo_w": 520, "bed": C.get("sonido_juego", 0.2),
         "music": f"mus_{k}.wav", "music_flat": True, "music_start": 0, "series": C.get("serie", "SECRETOS DE GTA 6"), "portada": portada(C), "rtl": C.get("idioma") == "ar",
         "title": C["titulo"].upper(), "clips": clips, "end_bg": fin_bg[:2], "end": C.get("cierre", CIERRES.get(C.get("idioma"), CIERRE_DEFECTO)),
         "text": C["texto"], "gamma": C.get("brillo"), "blackout": [rev - 0.8, rev] if C.get("apagon", False) else None,
         "inserts": inserts, "cards": [tarjeta(c) for c in C.get("tarjetas", [])],
         # 17-dic: encuadre variado (completo/acercado) y 1 de cada 3 reels con el sonido del tráiler de fondo en vez de música
         "encuadre": C.get("encuadre", "mixto"),
         "sonido": C.get("sonido") or os.environ.get("FORZAR_SONIDO") or ("trailer" if sum(map(ord, k)) % 3 == 0 else "musica")}
    print("Encuadre:", S["encuadre"], "| Fondo:", S["sonido"], "| Narrador:", C.get("voz", "dalia"))
    json.dump(S, open(f"s_{k}.json", "w"), ensure_ascii=False)
    salida = os.path.join(RAIZ, "salida", f"{k}.mp4")
    run(["python3", os.path.join(RAIZ, "motor", "render.py"), f"s_{k}.json", salida])
    try:  # 23-dic: portada clara desde el primer cuadro (Facebook y YouTube toman la portada del comienzo)
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import parecidos
        _c = parecidos.aclarar_arranque(salida)
        if _c is None: print("ARRANQUE OSCURO: el reel no tiene cuadro claro en los primeros 8 s; no sale"); sys.exit(9)
        if _c != salida: os.replace(_c, salida)
    except SystemExit: raise
    except Exception as e: print("No pude revisar el arranque:", str(e)[:100])  # noqa: BLE001
    # 22-dic (el dueño: "No quiero ni un solo más reel que se parezca al otro"): control final sobre el video terminado.
    if not k.startswith(("errocode_", "prueba_errocode")) and os.environ.get("CONTROL_PARECIDOS", "si") == "si":
        try:
            import parecidos
            H = parecidos.huellas(salida); mi_id = parecidos.idioma_de(k, C)
            igual, otro, motivo = parecidos.parecido(k, salida, H, mi_id, parecidos.es_youtube(dict(C, clave=k)))
            if igual:
                print("RECHAZADO: se parece a", otro, "-", motivo); os.remove(salida); sys.exit(10)  # 23-dic: 10 = terminado y parecido
            parecidos.anotar(k, salida, H, mi_id)
        except SystemExit: raise
        except Exception as e: print("Control de parecidos no corrió:", str(e)[:100])  # noqa: BLE001
    # copia liviana (< 7 MB) para Drive / WhatsApp
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", salida, "-c:v", "libx264", "-b:v", "1050k", "-maxrate", "1300k",
         "-bufsize", "2000k", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", os.path.join(RAIZ, "salida", f"{k}_liviano.mp4")])
    # 7) revisor automático: cortes negros, sonido, voz sobre la música y letras tapadas por los botones
    subprocess.run(["python3", os.path.join(RAIZ, "calidad", "revisar_reel.py"), salida, "--trabajo", trabajo])
    # 8) juez con Gemini (gratis): nota 1-10 e ideas. Solo corre si existe el secreto GEMINI_API_KEY.
    try:  # máximo 90 s (JUEZ_SEGUNDOS): si Gemini tarda, el reel sale igual (cuida los minutos gratis de GitHub)
        subprocess.run(["python3", os.path.join(RAIZ, "calidad", "juez_gemini.py"), salida, "--reel", os.path.abspath(sys.argv[1])
                        if os.path.isabs(sys.argv[1]) else os.path.join(RAIZ, sys.argv[1])], timeout=int(os.environ.get("JUEZ_SEGUNDOS", "90")))
    except subprocess.TimeoutExpired:
        print("Juez sin respuesta (se pasó del tiempo): el reel sale igual.")
    print("LISTO", salida, round(total, 1), "s")

if __name__ == "__main__":
    main()
