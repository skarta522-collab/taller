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
INI = (0.3, 1.2, 2.5)
CUERPO = 10
UMBRAL = int(os.environ.get("PARECIDO_BITS", "8"))


def _dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))


def _h(f, t):
    b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1",
                        "-vf", "crop=iw:ih*0.6:0:ih*0.2,scale=9:8,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
    if len(b) < 72: return None
    v = 0
    for y in range(8):
        for x in range(8): v = (v << 1) | (1 if b[y * 9 + x] > b[y * 9 + x + 1] else 0)
    n = bin(v).count("1")
    return None if n < 6 or n > 58 else v  # cuadro casi plano (negro): no dice nada


def huellas(video):
    d = _dur(video)
    return {"ini": [_h(video, t) for t in INI], "cuerpo": [_h(video, d * (i + 0.5) / CUERPO) for i in range(CUERPO)], "dur": round(d, 1)}


def _todas():
    out, lim = {}, time.time() - 30 * 86400
    for f in glob.glob(os.path.join(REG, "*.json")):
        try:
            H = json.load(open(f))
            if H.get("ts", time.time()) > lim: out[os.path.basename(f)[:-5]] = H
        except Exception: pass  # noqa: BLE001
    return out


def _cerca(a, b): return a is not None and b is not None and bin(a ^ b).count("1") <= UMBRAL


def comparar(H, O):
    """¿H se parece a O? Arranque: 2 de 3 cuadros iguales. Cuerpo: 4 o más de 10 cuadros con un gemelo en el otro."""
    ini = sum(1 for a, b in zip(H["ini"], O["ini"]) if _cerca(a, b))
    if ini >= 2: return "mismo arranque (portada)"
    cu = sum(1 for a in H["cuerpo"] if any(_cerca(a, b) for b in O["cuerpo"] + O["ini"]))
    if cu >= 4: return f"{cu} de {CUERPO} tomas iguales"
    return ""


def parecido(k, video, H=None):
    H = H or huellas(video)
    base = re.sub(r"_v\d+$", "", k)
    for otro, O in _todas().items():
        if otro == k: continue
        m = comparar(H, O)
        if m: return True, otro, m
    return False, "", ""


def anotar(k, video, H=None):
    os.makedirs(REG, exist_ok=True)
    H = H or huellas(video); H["ts"] = time.time()
    json.dump(H, open(os.path.join(REG, re.sub(r"[^\w.-]", "_", k)[:120] + ".json"), "w"))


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
