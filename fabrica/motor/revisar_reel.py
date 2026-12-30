# Revisión automática de un reel antes de avisar (17-dic-2026, pedido del dueño: "la fábrica lo revisa, que esté bien").
# Si algo falla, el reel NO se publica y llega un aviso con el motivo. Gratis: solo ffmpeg, sin Gemini.
# Uso: python3 motor/revisar_reel.py <video.mp4> [pagina] [archivo_publicacion.txt]   -> imprime OK o los problemas
import re, subprocess, sys

def _num(cmd, patron):
    out = subprocess.run(cmd, capture_output=True, text=True).stderr
    m = re.findall(patron, out)
    return float(m[-1]) if m else None

def _subtitulos(video, dur, pagina):
    # Cuadros en 5 momentos: ¿hay letras blancas en la franja de subtítulos? (Errocode las pone en el centro, sin borde)
    franja = "crop=360:200:0:200" if pagina == "errocode" else "crop=360:130:0:450"
    con = 0
    for p in (0.2, 0.35, 0.5, 0.65, 0.8):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(dur * p), "-i", video, "-frames:v", "1",
                              "-vf", f"scale=360:640,{franja},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        if not raw: continue
        n = sum(1 for i in range(4, len(raw) - 4) if raw[i] > 225 and (pagina == "errocode" or raw[i - 4] < 50 or raw[i + 4] < 50))
        if 100 * n / len(raw) > 0.25: con += 1
    return con

def revisar(video, pagina="nivelpro", texto=""):
    problemas, datos = [], {}
    import shutil
    if not shutil.which("ffprobe"): return ["no pude revisarlo (falta ffmpeg en la máquina)"], {}
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                   capture_output=True, text=True).stdout.strip())
        flujos = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video],
                                capture_output=True, text=True).stdout.replace(",", " ").split()  # con perfil de color, ffprobe dice «video,»
    except Exception:  # noqa: BLE001
        return ["el archivo está dañado o no se pudo abrir"], {}
    datos["segundos"] = round(dur, 1)
    if "video" not in flujos or "audio" not in flujos: problemas.append("le falta la imagen o el sonido")
    if dur <= 10.5: problemas.append(f"dura {dur:.0f} s (menos de 10 s no paga en Facebook)")
    if "audio" in flujos:
        I = _num(["ffmpeg", "-nostats", "-i", video, "-af", "ebur128", "-f", "null", "-"], r"I:\s+(-?[\d.]+) LUFS")
        voz = _num(["ffmpeg", "-nostats", "-i", video, "-af", "highpass=f=1000,lowpass=f=4000,volumedetect", "-f", "null", "-"], r"mean_volume: (-?[\d.]+) dB")
        bajo = _num(["ffmpeg", "-nostats", "-i", video, "-af", "lowpass=f=200,volumedetect", "-f", "null", "-"], r"mean_volume: (-?[\d.]+) dB")
        datos["volumen"] = I
        # Mezcla nueva (17-dic): volumen de redes (-14) y la banda de la voz cerca de la música de fondo
        if I is None or I > -11: problemas.append(f"volumen {I} (debe estar cerca de -14)")
        elif I < -15.5: datos["volumen_se_arregla"] = True  # 19-dic: se sube a -14 al publicar (guardar_video.normalizar)
        if voz is not None and bajo is not None and voz - bajo < -9: problemas.append(f"la voz queda {bajo - voz:.0f} dB por debajo de la música")
    if "video" in flujos and dur > 3:
        c = _subtitulos(video, dur, pagina); datos["cuadros_con_subtitulos"] = c
        if c < 3: problemas.append(f"casi no se ven subtítulos ({c} de 5 momentos)")
    if re.search(r"game\s*-?\s*pass", texto or "", re.I): problemas.append("el texto nombra Game Pass")
    return problemas, datos

if __name__ == "__main__":
    pag = sys.argv[2] if len(sys.argv) > 2 else "nivelpro"
    txt = open(sys.argv[3]).read() if len(sys.argv) > 3 else ""
    p, d = revisar(sys.argv[1], pag, txt)
    print(d); print("OK" if not p else "NO PASA: " + "; ".join(p))
