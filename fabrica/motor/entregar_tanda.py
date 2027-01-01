"""22-dic: entrega una tanda para YouTube Studio a partir de la lista.json que arma lote_noche.py.
Baja cada video de su Release privada, revisa tramos negros (más de 1 s) y volumen, escribe lista.md y hace la hoja con
arranque, mitad y final de cada Short. Lo que tenga tramo negro o no baje se saca de la lista (queda en "fuera").
Uso: python3 motor/entregar_tanda.py <carpeta con lista.json> <carpeta rama videos (json/txt)> [repo dueño/nombre]"""
import json, os, re, subprocess, sys

DEST, V = sys.argv[1], sys.argv[2]
REPO = sys.argv[3] if len(sys.argv) > 3 else "skarta522-collab/fabrica-reels"


def bajar(k, out):
    tag, asset = open(os.path.join(V, k + "_release.txt")).read().split()[:2]
    url = subprocess.run(["gh", "api", f"repos/{REPO}/releases/tags/{tag}", "--jq",
                          f'.assets[]|select(.name=="{asset}")|.url'], capture_output=True, text=True).stdout.strip()
    if not url: return False
    with open(out, "wb") as o:
        subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream", url], stdout=o, check=True)
    return os.path.getsize(out) > 100000


def duracion(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                                capture_output=True, text=True).stdout.strip() or 0)


def negros(f):
    r = subprocess.run(["ffmpeg", "-i", f, "-vf", "blackdetect=d=1.0:pix_th=0.10", "-an", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r)]


def escena_por_registro(k):
    """Cuenta las tomas de cada escena según el registro de fondos usados (clip propio entero = una escena; tráiler: 10 s)."""
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temas", "fondos_usados", k + ".json")
    if not os.path.exists(f): return ""
    R = json.load(open(f)); grupos = []
    for r in R:
        for g in grupos:
            if g[0] == r["id"] and (r["id"].startswith("rama:") or abs(g[1] - r["a"]) < 10): g[2] += 1; break
        else: grupos.append([r["id"], r["a"], 1])
    peor = max(grupos, key=lambda g: g[2]) if grupos else None
    return f"{peor[2]} tomas de la misma escena" if peor and peor[2] > 2 else ""


def escena_repetida(f):
    """22-dic (el coordinador: "casi la mitad de las tomas son la misma fiesta en el agua"): mira un cuadro cada 2 s (sin
    el cierre) y agrupa los que se parecen. Si un mismo grupo ocupa más del 35 % del video, la escena se repite demasiado."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fondos
    d = duracion(f); hs = [fondos.huella(f, t) for t in [x * 2.0 + 1 for x in range(int((d - 6) / 2))]]
    hs = [h for h in hs if h is not None]
    if len(hs) < 6: return ""
    mejor = max(sum(1 for b in hs if bin(a ^ b).count("1") <= 12) for a in hs)
    return f"misma escena en {mejor} de {len(hs)} cuadros" if mejor / len(hs) > 0.35 else ""


def oscuros(f):
    """22-dic: tramos casi negros DENTRO del cuerpo (fundidos, carteles de prensa del tráiler), mirando solo la franja del
    fondo (48-66 % del alto, donde no hay letreros propios). Un cuadro cada 0,5 s; 1 s seguido o más = problema."""
    d = duracion(f); malos, racha, ini = [], 0, 0.0
    t = 1.5
    while t < d - 6.5:
        b = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "%.2f" % t, "-i", f, "-frames:v", "1", "-vf",
                            "crop=iw:ih*0.18:0:ih*0.48,scale=32:8,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        luz = sum(b) / max(len(b), 1)
        if luz < 15:
            if racha == 0: ini = t
            racha += 1
            if racha == 2: malos.append(round(ini, 1))
        else: racha = 0
        t += 0.5
    return malos


def letras_espanol(f):
    """30-dic: letreros en español del tráiler ("NUEVOS TRUCOS CON MOTOS") en un Short en inglés, alemán o árabe. Un cuadro cada 4 s."""
    import shutil
    if not shutil.which("tesseract"): return ""
    from concurrent.futures import ThreadPoolExecutor
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fondos
    def lee(t):
        p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", "scale=960:-2,format=gray",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
        x = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11"], input=p, capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode("utf-8", "ignore")
        return fondos.ESPANOL.search(x)
    T = [1] + list(range(3, int(duracion(f)) - 6, 4))
    with ThreadPoolExecutor(4) as e: malos = [t for t, x in zip(T, e.map(lee, T)) if x]
    return f"letrero en español en el segundo {malos[0]}" if malos else ""


def hoja(items, out):
    fotos = []
    for i, (k, f) in enumerate(items):
        d = duracion(f)
        for j, t in enumerate((1.0, d / 2, max(d - 2.5, 0))):
            p = f"/tmp/_hoja_{i}_{j}.jpg"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf",
                            f"scale=240:-2,drawtext=text='{i + 1}':x=8:y=8:fontsize=28:fontcolor=yellow:box=1:boxcolor=black", p])
            fotos.append(p)
    if not fotos: return
    ins = sum((["-i", p] for p in fotos), [])
    filas = len(items)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex",
                    "".join(f"[{n}:v]" for n in range(len(fotos))) + f"xstack=inputs={len(fotos)}:layout=" +
                    "|".join(f"{c * 240}_{'+'.join(['h0'] * r) or 0}" for r in range(filas) for c in range(3)), out])


def main():
    L = json.load(open(os.path.join(DEST, "lista.json")))
    buenos, fuera = [], list(L.get("fuera", []))
    for x in L["lista"]:
        f = os.path.join(DEST, x["archivo"])
        try:
            if not os.path.exists(f) and not bajar(x["clave"], f): fuera.append((x["clave"], "no bajó")); continue
        except Exception as e:  # noqa: BLE001
            fuera.append((x["clave"], "no bajó: " + str(e)[:60])); continue
        try:  # 23-dic: oscuros() empieza en el segundo 1,5; el arranque (la portada) se revisa y se aclara aquí
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import parecidos
            c = parecidos.aclarar_arranque(f)
            if not c: fuera.append((x["clave"], "arranque oscuro sin cuadro claro")); os.remove(f); continue
            if c != f: os.replace(c, f)
        except Exception as e: print("No pude revisar el arranque de", x["clave"], str(e)[:80])  # noqa: BLE001
        dd = duracion(f); n = [z for z in negros(f) if z[0] < dd - 6.5]  # el cierre (fondo oscuro con letras) no cuenta
        if n:
            fuera.append((x["clave"], f"tramo negro {n[0][0]:.1f}-{n[0][1]:.1f} s")); os.remove(f); continue
        e = escena_por_registro(x["clave"]) or escena_repetida(f)
        o = oscuros(f)
        if os.environ.get("REVISION") == "flexible":  # 23-dic: tramo oscuro corto o 3-4 tomas de una escena = aviso;
            # la misma escena en la mitad del video o más, o 5 tomas o más de una escena (parece congelado), sigue fuera
            m = re.search(r"misma escena en (\d+) de (\d+) cuadros", e or ""); n = re.search(r"(\d+) tomas de la misma escena", e or "")
            grave = (m and int(m.group(1)) / int(m.group(2)) >= 0.5) or (n and int(n.group(1)) >= 5)
            if e and not grave: x.setdefault("aviso", []).append(e); e = ""
            if o: x.setdefault("aviso", []).append(f"tramo casi negro corto hacia el segundo {o[0]}"); o = []
        if o: e = (e + "; " if e else "") + f"tramo casi negro hacia el segundo {o[0]}"
        if not e and not x.get("letras_vistas") and x["ruta"] in ("yt_gta6secrets", "yt_gta6de", "yt_gta6ar"): e = letras_espanol(f)
        if not e and os.environ.get("REVISION") != "flexible":  # 1-ene: la subida diaria pasa también la revisión de voz, volumen y subtítulos
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from revisar_reel import revisar
            lee = lambda s: open(os.path.join(V, x["clave"] + s), encoding="utf-8").read().strip() if os.path.exists(os.path.join(V, x["clave"] + s)) else ""
            try: e = "; ".join(revisar(f, lee("_pagina.txt") or "secretosgamer", lee("_publicacion.txt"))[0])
            except Exception as z: e = "no pude revisarlo: " + str(z)[:60]  # noqa: BLE001
        if e:
            fuera.append((x["clave"], e)); os.remove(f); continue
        x["duracion"] = round(duracion(f), 1); buenos.append(x)
    L["lista"], L["fuera"] = buenos, fuera
    json.dump(L, open(os.path.join(DEST, "lista.json"), "w"), ensure_ascii=False, indent=1)
    md = [f"# Tanda para YouTube Studio ({len(buenos)} Shorts)", "Subir como Short, programado a la fecha y hora de cada uno (hora Colombia).", ""]
    for i, x in enumerate(sorted(buenos, key=lambda x: (x["fecha"], x["ruta"])), 1):
        md += [f"## {i}. {x['canal']} · {x['fecha']} {x['hora']}", f"Archivo: {x['archivo']} ({x['duracion']} s)",
               f"Título: {x['titulo']}", "Descripción:", x["descripcion"], ""]
    open(os.path.join(DEST, "lista.md"), "w").write("\n".join(md))
    orden = sorted(buenos, key=lambda x: (x["fecha"], x["ruta"]))
    hoja([(x["clave"], os.path.join(DEST, x["archivo"])) for x in orden], os.path.join(DEST, "hoja_arranque_mitad_final.jpg"))
    print("ENTREGADOS", len(buenos), "| FUERA en esta revisión:", [f for f in fuera if f[1].startswith(("tramo", "no bajó"))])


if __name__ == "__main__":
    main()
