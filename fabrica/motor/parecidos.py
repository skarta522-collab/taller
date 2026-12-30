"""22-dic (el dueño: "No quiero ni un solo más reel que se parezca al otro ... Todos diferentes y originales").
CONTROL FINAL DE PARECIDOS sobre el video TERMINADO: compara el arranque (lo que Facebook usa de portada: 0,3 s,
1,2 s y 2,5 s) y 10 cuadros repartidos por todo el reel contra TODOS los reels hechos en los últimos 30 días, en todas
las páginas, canales e idiomas. Cubre lo que fondos.py no veía: el arranque fijo, los reels con momentos marcados,
los que no pasaban por el control de fondos y los hechos antes del 20-dic.
- parecido(k, video): (True/False, con qué reel, por qué). hacer_reel.py lo usa: si se parece, sale con código 7 y el
  guion se rehace con imágenes propias animadas.
- anotar(k, video): guarda las huellas en temas/huellas_reels/<k>.json.
- retenidos(): reels que no deben salir a ningún sitio más (temas/retenidos.json), porque se parecen a otros."""
import glob, json, os, re, subprocess, sys, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = os.path.join(RAIZ, "temas", "huellas_reels")
RET = os.path.join(RAIZ, "temas", "retenidos.json")
INI = (0.3, 0.8, 1.4, 2.0, 2.8)
CUERPO = 10
UMBRAL = int(os.environ.get("PARECIDO_BITS", "10"))


def _dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def _bandas(f, t):
    """22-dic: dos huellas por cuadro, de la franja de arriba (15-45 %) y la de abajo (60-88 %), sin el centro donde va el
    cartel "TRUCO PARA" y los textos: así la MISMA toma con otro cartel cuenta como repetida. También la luz del cuadro."""
    out = []
    for y0, y1 in ((0.15, 0.45), (0.60, 0.88)):
        b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1",
                            "-vf", f"crop=iw:ih*{y1 - y0:.2f}:0:ih*{y0:.2f},scale=9:8,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
        if len(b) < 72 or sum(b[:72]) / 72 < 30: out.append(None); continue  # franja casi negra: no sirve para comparar
        v = 0
        for y in range(8):
            for x in range(8): v = (v << 1) | (1 if b[y * 9 + x] > b[y * 9 + x + 1] else 0)
        n = bin(v).count("1")
        out.append(None if n < 6 or n > 58 else v)
    return out


def _luz(f, t):
    b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1", "-vf", "scale=32:56,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
    return round(sum(b) / max(len(b), 1), 1) if b else 0


def huellas(video):
    d = _dur(video)
    return {"ini": [_bandas(video, t) for t in INI], "cuerpo": [_bandas(video, d * (i + 0.5) / CUERPO) for i in range(CUERPO)],
            "luz": [_luz(video, t) for t in (0.3, 1.0, 2.0)], "dur": round(d, 1), "v": 2}


def arranque_flojo(H):
    """Arranque que no se entiende en el celular: casi sin luz (pantalla negra, letras de tráiler sobre negro)."""
    L = H.get("luz") or []
    if L and sum(1 for x in L if x < 38) >= 2: return f"arranque oscuro (luz {L})"
    return ""


def _todas():
    out, lim = {}, time.time() - 30 * 86400
    for f in glob.glob(os.path.join(REG, "*.json")):
        try:
            H = json.load(open(f))
            if H.get("ts", time.time()) > lim: out[os.path.basename(f)[:-5]] = H
        except Exception: pass  # noqa: BLE001
    return out


def _cerca(a, b):
    """a y b son pares [arriba, abajo] (o un número suelto en huellas viejas)."""
    if a is None or b is None: return False
    if isinstance(a, int) or isinstance(b, int):
        return isinstance(a, int) and isinstance(b, int) and bin(a ^ b).count("1") <= UMBRAL - 2
    ok = [bin(x ^ y).count("1") <= UMBRAL for x, y in zip(a, b) if x is not None and y is not None]
    return len(ok) >= 1 and all(ok)


def comparar(H, O):
    """¿H se parece a O? Arranque: 2 cuadros de los primeros 3 s iguales a CUALQUIER cuadro del otro (misma toma aunque
    salga un poco más tarde o con otro cartel). Cuerpo: 3 o más de 10 tomas con gemelo en el otro."""
    todo_o = (O.get("ini") or []) + (O.get("cuerpo") or [])
    ini = sum(1 for a in H["ini"] if any(_cerca(a, b) for b in todo_o))
    if ini >= 2: return "mismo arranque (misma toma)"
    cu = sum(1 for a in H["cuerpo"] if any(_cerca(a, b) for b in todo_o))
    if cu >= 3: return f"{cu} de {CUERPO} tomas iguales"
    return ""


YT = ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es")


def idioma_de(k, C=None):
    """22-dic: idioma del reel (es, en, de, ar): por su guion o por el prefijo de la clave."""
    if C and C.get("idioma"): return C["idioma"]
    m = re.match(r"^(ar|en|de)_", k or "")
    return m.group(1) if m else "es"


def es_youtube(C):
    return bool(C) and (C.get("pagina") in YT or idioma_de(C.get("clave", ""), C) != "es")


def parecido(k, video, H=None, idioma=None, youtube=False):
    """22-dic (el dueño: "Sí, uno por idioma"): en YouTube el mismo video puede salir UNA vez por idioma, cada uno en su
    canal. Si el reel va a YouTube, solo se compara con los reels de su mismo idioma (español = Secretos Gamer y Secretos
    de GTA 6 juntos, que no comparten). Facebook, Instagram y TikTok siguen comparando con todo."""
    H = H or huellas(video)
    flojo = arranque_flojo(H)
    if flojo: return True, "", flojo
    for otro, O in _todas().items():
        if otro == k: continue  # la versión nueva (_v2) SÍ se compara con su original: debe verse distinta
        if youtube and idioma and (O.get("idioma") or idioma_de(otro)) != idioma: continue
        m = comparar(H, O)
        if m: return True, otro, m
    return False, "", ""


def anotar(k, video, H=None, idioma=None):
    os.makedirs(REG, exist_ok=True)
    H = H or huellas(video); H["ts"] = time.time(); H["idioma"] = idioma or idioma_de(k)
    json.dump(H, open(os.path.join(REG, re.sub(r"[^\w.-]", "_", k)[:120] + ".json"), "w"))


# 30-dic: el mismo guion rehecho con otras tomas (_yt, _yt2, _v3) pasaba como si fuera otro video: la mitad de los "listos" eran repetidos.
def base_de(k): return re.sub(r"(_yt\d*|_v\d+)+$", "", k)


def grupo_de(ruta): return "es" if ruta in ("yt_es", "yt_gamer") else ruta  # los dos canales en español no comparten guion


def salidos(R):
    """Guiones que ya salieron o tienen fecha, por canal. Los dos canales en español cuentan como uno. Lo solo apartado para el PC no cuenta."""
    try: S = json.load(open(os.environ.get("SUBIDOS", "shorts_subidos.json"), encoding="utf-8"))
    except Exception: S = {}  # noqa: BLE001
    P = [(v.get("k", k), v.get("ruta") or "") for k, v in S.items()]
    P += [tuple(k.split("#")[:2]) for k, v in R.items() if "#yt" in k and not k.startswith("_") and isinstance(v, dict)
          and (v.get("video") or v.get("api") or v.get("manual") or (v.get("buffer") and not v.get("buffer_fallido")))]
    return {(base_de(k), grupo_de(r)) for k, r in P}


RUTA_DE = {"secretosgamer": "yt_gamer", "gta6es": "yt_es", "gta6ar": "yt_gta6ar", "gta6secrets": "yt_gta6secrets", "gta6de": "yt_gta6de"}
def ya_salio(C):
    """30-dic: ¿este guion ya salió, tiene fecha o está listo en su canal? Una tanda gastaba su hora en repetirlo."""
    r = RUTA_DE.get(C.get("pagina"))
    if not r: return False
    try: return [base_de(C.get("clave", "")), grupo_de(r)] in json.load(open(os.path.join(os.path.dirname(RET), "ya_salieron.json"), encoding="utf-8"))
    except Exception: return False  # noqa: BLE001


def retenidos():
    try: return set(json.load(open(RET)).get("claves", []))
    except Exception: return set()  # noqa: BLE001


if __name__ == "__main__":  # python3 motor/parecidos.py revisar <carpeta con *_vista.mp4 o *.mp4>
    carpeta = sys.argv[2] if len(sys.argv) > 2 else "."
    vids = {}
    for f in sorted(glob.glob(os.path.join(carpeta, "*.mp4"))):
        k = re.sub(r"_(vista|liviano)$", "", os.path.basename(f)[:-4])
        if k not in vids or f.endswith("_vista.mp4"): vids[k] = f
    H = {k: huellas(f) for k, f in vids.items()}
    grupos = []
    for k in H:
        for g in grupos:
            if comparar(H[k], H[g[0]]): g.append(k); break
        else: grupos.append([k])
    print(json.dumps([g for g in grupos if len(g) > 1], ensure_ascii=False, indent=1))
    if "--anotar" in sys.argv:
        for k, f in vids.items(): anotar(k, f, H[k])


def bloqueo_publicar(k, youtube=False):
    """23-dic: el mismo control de la entrega, antes de que Facebook o Buffer programen un reel ya hecho.
    Devuelve el motivo por el que NO sale (o "" si puede salir). Los reels viejos que fallen se saltan; no se borra nada."""
    import json as _j, os as _o, re as _r
    base = _r.sub(r"@.*$", "", k)
    if base in retenidos(): return "retenido por parecerse a otro"
    f = _o.path.join(REG, _r.sub(r"[^\w.-]", "_", base)[:120] + ".json")
    if _o.path.exists(f):
        try:
            m = arranque_flojo(_j.load(open(f)))
            if m: return m
        except Exception: pass  # noqa: BLE001
    if not youtube: return ""
    raiz = _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))
    try:
        C = _j.load(open(_o.path.join(raiz, "reels", "hechos", base + ".json")))
        if C.get("logo", "logo_np.png") != "vacio.png": return "cierre con logo de Nivel Pro"
        if C.get("animado"): return "ilustraciones quietas"
        import revisor_texto
        t = revisor_texto.problemas(_r.sub(r"\.\.+", ".", C.get("texto", "")), C.get("idioma") or "es", True)
        if t: return "texto: " + "; ".join(t)
    except FileNotFoundError: pass
    except Exception: pass  # noqa: BLE001
    fu = _o.path.join(raiz, "temas", "fondos_usados", base + ".json")
    if _o.path.exists(fu):
        try:
            grupos = []
            for x in _j.load(open(fu)):
                for g in grupos:
                    if g[0] == x["id"] and (x["id"].startswith("rama:") or abs(g[1] - x["a"]) < 10): g[2] += 1; break
                else: grupos.append([x["id"], x["a"], 1])
            if grupos and max(g[2] for g in grupos) > 2: return "misma escena repetida"
        except Exception: pass  # noqa: BLE001
    return ""


def _luz(f, t, franja=False):
    import subprocess as _s
    vf = ("crop=iw:ih*0.5:0:ih*0.25," if franja else "") + "scale=32:18,format=gray"
    b = _s.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1", "-vf", vf, "-f", "rawvideo", "-"], capture_output=True).stdout
    return sum(b) / max(len(b), 1) if b else 0.0


def arranque_oscuro_video(f):
    """23-dic: Facebook y YouTube toman la portada del comienzo. Mide el video ya armado (no el registro): primer cuadro
    y los primeros 1,5 s. Devuelve el brillo medio (0-255) si es oscuro, o 0 si está bien."""
    try:
        m = [_luz(f, t) for t in (0, 0.5, 1.0, 1.5)]
        return round(sum(m) / len(m), 1) if (m[0] < 30 or sum(m) / len(m) < 35) else 0
    except Exception: return 0  # noqa: BLE001


def aclarar_arranque(f, salida=None):
    """23-dic: repara el arranque oscuro sin rehacer el reel: los primeros 0,6 s muestran quieto el primer cuadro claro
    del propio reel (busca hasta el segundo 8). La voz, la música y el resto no cambian. Si no hay cuadro claro o ffmpeg
    falla, devuelve None (el reel no sale con portada negra)."""
    import os as _o, subprocess as _s, tempfile as _t
    if not arranque_oscuro_video(f): return f
    t = 0.5
    while t <= 8 and _luz(f, t) < 45: t += 0.5
    if t > 8: return None
    salida = salida or _o.path.splitext(f)[0] + "_claro.mp4"
    png = _t.mktemp(suffix=".png")
    try:
        _s.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1", png], check=True)
        _s.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f, "-loop", "1", "-t", "0.6", "-i", png, "-filter_complex",
                "[1:v][0:v]scale2ref[p][v];[v][p]overlay=0:0:enable='lt(t,0.6)'[o]", "-map", "[o]", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", salida], check=True)
        if arranque_oscuro_video(salida): return None
        print("Arranque oscuro reparado: portada del segundo", t, "->", _o.path.basename(salida)); return salida
    except Exception as e:  # noqa: BLE001
        print("No pude aclarar el arranque:", str(e)[:120]); return None
    finally:
        if _o.path.exists(png): _o.remove(png)


def _fam(k):
    return re.sub(r"(_v\d+|_yt\d*)+$", "", re.sub(r"^(ar|en|de)_", "", str(k or "")))


def _pal(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"\w+", t) if len(w) >= 4}


def guion_parecido(C, dias=30):
    """23-dic (el dueño: "no va a hacer reels parecidos"): revisión ANTES de armar. Compara el guion con lo hecho en los
    últimos 30 días y con lo que espera en la cola, en el mismo idioma y del mismo juego: si el título o la primera frase
    (el gancho) comparten 60 % o más de sus palabras, devuelve la clave del otro. La familia del mismo video (versiones,
    rehechos y traducciones) no cuenta."""
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mi_id, juego, fam = (C.get("idioma") or "es"), str(C.get("juego") or "").lower(), _fam(C.get("clave"))
    yt = es_youtube(C)
    if not juego: return ""
    def gancho(t): return re.split(r"(?<=[.!?؟])\s+", str(t or "").strip())[0] if t else ""
    mt, mg = _pal(C.get("titulo")), _pal(gancho(C.get("texto")))
    sim = lambda a, b: len(a & b) / max(len(a | b), 1) if a and b else 0
    lim = time.time() - dias * 86400
    for d in ("hechos", "cola"):
        for f in glob.glob(os.path.join(raiz, "reels", d, "*.json")):
            n = os.path.basename(f)
            if n.count(".") > 1 or (d == "hechos" and os.path.getmtime(f) < lim): continue
            try: O = json.load(open(f))
            except Exception: continue  # noqa: BLE001
            k = O.get("clave") or n[:-5]
            if k == C.get("clave") or _fam(k) == fam or _fam(O.get("rehecho_de")) == fam or _fam(O.get("origen")) == fam: continue
            if (O.get("idioma") or "es") != mi_id or str(O.get("juego") or "").lower() != juego: continue
            # mismo tema en otra red sí se permite (Facebook y YouTube); en Facebook solo cuenta la misma página
            if es_youtube(dict(O, clave=k)) != yt or (not yt and O.get("pagina") != C.get("pagina")): continue
            if sim(mt, _pal(O.get("titulo"))) >= 0.6 or sim(mg, _pal(gancho(O.get("texto")))) >= 0.6: return k
    return ""
