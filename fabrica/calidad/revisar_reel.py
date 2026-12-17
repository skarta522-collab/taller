# Revisor automático de reels (gratis, sin PC).
# Uso: python3 calidad/revisar_reel.py salida/<clave>.mp4 [--trabajo trabajo/<clave>] [--informe salida/<clave>_revision.md]
# Revisa: cortes negros, silencios, sonido saturado o muy bajo, voz que no se oye sobre la música,
# letras tapadas por los botones y el texto de TikTok/Reels, y tamaño/duración. Además hace una hoja de miniaturas.
# Nunca borra ni cambia el reel: solo escribe el informe. Sale con código 0 siempre (el informe dice si pasó).
import argparse, glob, json, os, re, subprocess, sys

# Zona segura de TikTok y Reels en 1080x1920 (márgenes que tapan botones, nombre y descripción).
# Se escala al tamaño real del video.
SEGURA = {"arriba": 130, "abajo": 420, "izquierda": 60, "derecha": 140, "ancho": 1080, "alto": 1920}

def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout + p.stderr

def probe(f):
    j = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration,size,bit_rate:stream=codec_type,width,height,avg_frame_rate", "-of", "json", f]))
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    n, d = (v.get("avg_frame_rate", "0/1") + "/1").split("/")[:2]
    return {"dur": float(j["format"]["duration"]), "mb": int(j["format"]["size"]) / 1e6,
            "w": v.get("width", 0), "h": v.get("height", 0), "fps": float(n) / float(d or 1), "audio": a is not None}

def negros(f):
    out = sh(["ffmpeg", "-nostdin", "-i", f, "-vf", "blackdetect=d=0.25:pix_th=0.08", "-an", "-f", "null", "-"])
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", out)]

def congelados(f):
    out = sh(["ffmpeg", "-nostdin", "-i", f, "-vf", "freezedetect=n=0.003:d=2.5", "-an", "-f", "null", "-"])
    ini = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", out)]
    fin = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", out)]
    return list(zip(ini, fin + [None] * (len(ini) - len(fin))))

def silencios(f, umbral="-42dB", d=1.2):
    out = sh(["ffmpeg", "-nostdin", "-i", f, "-af", f"silencedetect=n={umbral}:d={d}", "-vn", "-f", "null", "-"])
    ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    return list(zip(ini, fin + [None] * (len(ini) - len(fin))))

def volumen(f, extra=None):
    cmd = ["ffmpeg", "-nostdin"] + (extra or []) + ["-i", f, "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"]
    out = sh(cmd)
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
    pico = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", out)
    return (float(lufs[-1]) if lufs else None, float(pico[-1]) if pico else None)

def nivel_rms(f, ini=None, dur=None):
    cmd = ["ffmpeg", "-nostdin"] + (["-ss", str(ini)] if ini is not None else []) + (["-t", str(dur)] if dur else []) + \
          ["-i", f, "-af", "volumedetect", "-vn", "-f", "null", "-"]
    m = re.findall(r"mean_volume: (-?[\d.]+) dB", sh(cmd))
    return float(m[-1]) if m else None

def voz_sobre_musica(trabajo):
    """Compara la voz y la música en los mismos tramos. Usa los archivos que deja motor/hacer_reel.py."""
    vo = (glob.glob(os.path.join(trabajo, "vo_*_fx.mp3")) or [None])[0]
    mu = (glob.glob(os.path.join(trabajo, "mus_*.wav")) or [None])[0]
    pal = (glob.glob(os.path.join(trabajo, "vo_*_words.json")) or [None])[0]
    if not (vo and mu and pal): return None
    W = json.load(open(pal))
    if not W: return None
    # tramos de 3 s durante la narración; la voz entra 0.4 s tarde en el reel (offset del motor)
    fin = W[-1][2]; res = []; t = 0.0
    while t < fin - 0.5:
        v = nivel_rms(vo, t, 3); m = nivel_rms(mu, t + 0.4, 3)
        # +4 dB: render.py sube la voz x1.6 en la mezcla final (17-dic). Además baja la música mientras ella habla,
        # así que en el video final la voz queda aún más arriba que este número.
        if v is not None and m is not None and v > -60: res.append((t, v - m + 4.1))
        t += 3
    return res

def letras_fuera_de_zona(trabajo, w, h):
    ass = (glob.glob(os.path.join(trabajo, "subs_*.ass")) or [None])[0]
    if not ass: return None
    rx, ry = 720, 1280
    for l in open(ass, encoding="utf-8"):
        if l.startswith("PlayResX:"): rx = int(l.split(":")[1])
        if l.startswith("PlayResY:"): ry = int(l.split(":")[1])
    estilos = {}
    for l in open(ass, encoding="utf-8"):
        if l.startswith("Style:"):
            p = [x.strip() for x in l[6:].split(",")]; estilos[p[0]] = float(p[2])
    sx, sy = rx / SEGURA["ancho"], ry / SEGURA["alto"]
    zona = (SEGURA["izquierda"] * sx, SEGURA["arriba"] * sy, rx - SEGURA["derecha"] * sx, ry - SEGURA["abajo"] * sy)
    malos = {}
    for l in open(ass, encoding="utf-8"):
        if not l.startswith("Dialogue:"): continue
        p = l.split(",", 9); txt = p[9].strip(); ini = p[1]; est = p[3]
        pos = re.search(r"\\pos\((\d+),(\d+)\)", txt)
        if not pos: continue
        x, y = int(pos.group(1)), int(pos.group(2))
        fs = float((re.search(r"\\fs(\d+)", txt) or [None, estilos.get(est, 40)])[1])
        limpio = re.sub(r"\{[^}]*\}", "", txt)
        alto = fs * 1.1; ancho = len(limpio) * fs * 0.62
        caja = (x - ancho / 2, y - alto / 2, x + ancho / 2, y + alto / 2)  # alineación 5 = centro
        problemas = []
        if caja[1] < zona[1]: problemas.append("muy arriba (la tapa la barra de TikTok)")
        if caja[3] > zona[3]: problemas.append("muy abajo (la tapa la descripción y el nombre)")
        if caja[2] > zona[2]: problemas.append("muy a la derecha (la tapan los botones)")
        if caja[0] < zona[0]: problemas.append("muy a la izquierda")
        if problemas:
            clave = (y, "; ".join(problemas))
            malos.setdefault(clave, []).append((ini, limpio[:40]))
    return {"zona": [round(z) for z in zona], "res": (rx, ry), "malos": malos}

def hoja_miniaturas(f, dur, salida):
    cada = max(1.0, dur / 12)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f, "-vf",
                    f"fps=1/{cada:.2f},scale=180:-1,tile=6x2:padding=4:color=white", "-frames:v", "1", salida])
    return os.path.exists(salida)

def mmss(t): return f"{int(t // 60)}:{t % 60:04.1f}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--trabajo"); ap.add_argument("--informe")
    a = ap.parse_args()
    f = a.video; base = os.path.splitext(f)[0]
    informe = a.informe or base + "_revision.md"
    P = probe(f)
    filas, errores, avisos = [], 0, 0
    def fila(estado, que, detalle):
        nonlocal errores, avisos
        errores += estado == "❌"; avisos += estado == "⚠️"
        filas.append(f"| {estado} | {que} | {detalle} |")

    # 1. formato
    vertical = P["h"] > P["w"]
    fila("✅" if vertical and P["h"] >= 1280 else "⚠️", "Formato",
         f"{P['w']}x{P['h']}, {P['fps']:.0f} fps, {P['dur']:.1f} s, {P['mb']:.1f} MB" +
         ("" if vertical else " (no es vertical)") + ("" if P["h"] >= 1280 else " (menos de 1280 de alto: se ve borroso)"))
    if P["dur"] > 90: fila("⚠️", "Duración", "Más de 90 s: los reels largos retienen menos.")

    # 2. cortes negros
    N = [(x, y) for x, y in negros(f) if x > 0.3 and y < P["dur"] - 0.5]
    fila("❌" if N else "✅", "Cortes negros",
         "Ninguno." if not N else "Pantalla negra en " + ", ".join(f"{mmss(x)}–{mmss(y)}" for x, y in N[:5]))

    # 3. imagen congelada
    C = [(x, y) for x, y in congelados(f) if x < P["dur"] - 5]
    fila("⚠️" if C else "✅", "Imagen congelada",
         "No." if not C else "Se queda quieta en " + ", ".join(mmss(x) for x, _ in C[:5]) + " (revisa si el clip se acabó).")

    # 4. sonido
    if not P["audio"]:
        fila("❌", "Sonido", "El video no tiene sonido.")
    else:
        lufs, pico = volumen(f)
        if lufs is not None:
            if lufs < -20: fila("⚠️", "Volumen general", f"{lufs:.0f} LUFS: se oye bajito (ideal entre -16 y -11).")
            elif lufs > -9: fila("⚠️", "Volumen general", f"{lufs:.0f} LUFS: demasiado fuerte (ideal entre -16 y -11).")
            else: fila("✅", "Volumen general", f"{lufs:.0f} LUFS.")
        if pico is not None:
            fila("❌" if pico > 0.5 else ("⚠️" if pico > -0.3 else "✅"), "Saturación",
                 f"Pico {pico:.1f} dBFS" + (": se oye reventado." if pico > 0.5 else ("." if pico <= -0.3 else ": al límite.")))
        S = [(x, y) for x, y in silencios(f) if x > 0.5 and (y or P["dur"]) < P["dur"] - 0.6]
        fila("⚠️" if S else "✅", "Silencios",
             "Ninguno." if not S else "Silencio en " + ", ".join(mmss(x) for x, _ in S[:5]))

    # 5. voz sobre música y letras (necesita la carpeta de trabajo del motor)
    if a.trabajo and os.path.isdir(a.trabajo):
        V = voz_sobre_musica(a.trabajo)
        if V:
            bajos = [(t, d) for t, d in V if d < 8]
            peor = min(d for _, d in V)
            fila("❌" if peor < 3 else ("⚠️" if bajos else "✅"), "Voz sobre la música",
                 (f"La voz queda {peor:.0f} dB por encima de la música en su peor momento." if not bajos else
                  "La música tapa la voz en " + ", ".join(f"{mmss(t)} ({d:.0f} dB)" for t, d in bajos[:5]) +
                  ". Lo ideal es 8 dB o más: baja la música (volumen_musica) o sube la voz."))
        L = letras_fuera_de_zona(a.trabajo, P["w"], P["h"])
        if L:
            if not L["malos"]:
                fila("✅", "Letras y botones", "Todas las letras quedan dentro de la zona segura de TikTok y Reels.")
            for (y, prob), lista in sorted(L["malos"].items()):
                ej = ", ".join(f"«{t}»" for _, t in lista[:2])
                fila("⚠️", "Letras y botones", f"{len(lista)} texto(s) en altura {y}: {prob}. Ej.: {ej}. "
                     f"Zona segura (en {L['res'][0]}x{L['res'][1]}): de x {L['zona'][0]} a {L['zona'][2]}, de y {L['zona'][1]} a {L['zona'][3]}.")
    else:
        fila("⚠️", "Voz y letras", "No revisadas: falta la carpeta de trabajo del motor (--trabajo).")

    mini = base + "_miniaturas.jpg"
    tiene_mini = hoja_miniaturas(f, P["dur"], mini)
    veredicto = "❌ NO PUBLICAR hasta corregir" if errores else ("⚠️ Se puede publicar, con detalles para mejorar" if avisos else "✅ Listo para publicar")
    md = [f"# Revisión de {os.path.basename(f)}", "", f"**{veredicto}**", "", "| | Qué | Detalle |", "|---|---|---|", *filas]
    if tiene_mini: md += ["", f"Miniaturas: {os.path.basename(mini)}"]
    open(informe, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    json.dump({"video": os.path.basename(f), "errores": errores, "avisos": avisos, "veredicto": veredicto},
              open(base + "_revision.json", "w"), ensure_ascii=False)

if __name__ == "__main__":
    main()
