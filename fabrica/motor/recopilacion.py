"""Recopilación larga para YouTube (19-dic-2026, pedido del dueño: "Arma la recopilación").
Junta reels ya hechos en un video horizontal 1920x1080 (el reel vertical al centro sobre su propio fondo desenfocado),
con una tarjeta "#N título" antes de cada uno, sin las pantallas finales repetidas, y un cierre pidiendo suscribirse.
Escribe también el título, la descripción con capítulos (minuto de cada truco) y los hashtags. No publica nada.
Uso: python3 motor/recopilacion.py lista.json salida.mp4   (lista: {"titulo": ..., "items": [{"archivo", "nombre"}]})"""
import json, os, subprocess, sys

F = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def run(c): subprocess.run(c, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))
def esc(t): return t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")
FONDO = "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=30:3,eq=brightness=-0.25[bg];"
A = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"]

def narrar(texto, salida, voz="es-MX-JorgeNeural"):
    """20-dic: narración propia entre partes (YouTube no la toma como contenido reutilizado). edge-tts gratis."""
    try:
        subprocess.run(["edge-tts", "--voice", voz, "--rate=+4%", "--text", texto, "--write-media", salida], check=True, capture_output=True, timeout=120)
        return dur(salida) if os.path.getsize(salida) > 2000 else 0
    except Exception as e: print("Sin narración:", str(e)[:80]); return 0  # noqa: BLE001

def tarjeta(fuente, texto1, texto2, segundos, salida, voz_txt="", voz=None):
    audio = ["-f", "lavfi", "-t", str(segundos), "-i", "anullsrc=r=44100:cl=stereo"]
    if voz_txt:
        d = narrar(voz_txt, salida + ".mp3", voz or os.environ.get("VOZ_LARGO", "es-MX-JorgeNeural"))
        if d:
            segundos = max(segundos, d + 0.6)
            audio = ["-i", salida + ".mp3"]
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", "3", "-t", str(segundos), "-i", fuente] + audio + [
         "-t", str(segundos),
         "-filter_complex", FONDO + f"[bg]drawtext=fontfile={F}:text='{esc(texto1)}':fontsize=150:fontcolor=0x39FF88:x=(w-tw)/2:y=330:borderw=6,"
         f"drawtext=fontfile={F}:text='{esc(texto2)}':fontsize=64:fontcolor=white:x=(w-tw)/2:y=560:borderw=4,fade=t=in:d=0.3[v]",
         "-map", "[v]", "-map", "1:a", "-af", "apad", "-t", str(segundos)] + A + [salida])
    return segundos

def tramo(fuente, hasta, n, nombre, salida):
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-t", f"{hasta:.2f}", "-i", fuente, "-filter_complex",
         FONDO + f"[0:v]scale=-2:1080[fg];[bg][fg]overlay=(W-w)/2:0,drawtext=fontfile={F}:text='#{n}':fontsize=110:fontcolor=0x39FF88:x=60:y=80:borderw=5,"
         f"drawtext=fontfile={F}:text='{esc(nombre[:28])}':fontsize=34:fontcolor=white:x=60:y=210:borderw=3[v];[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]",
         "-map", "[v]", "-map", "[a]"] + A + [salida])

def main():
    L = json.load(open(sys.argv[1])); out = sys.argv[2]; partes, caps, t = [], [], 0.0
    t += tarjeta(L["items"][0]["archivo"], L.get("portada", "GTA 6"), L.get("subtitulo", L["titulo"])[:44], 4, "p_000.mp4", L.get("intro", ""), L.get("voz")); partes.append("p_000.mp4")
    for i, it in enumerate(L["items"], 1):
        dt = tarjeta(it["archivo"], f"#{i}", it["nombre"][:40], 2.5, f"p_{i:03d}a.mp4", it.get("narracion", ""), L.get("voz"))
        tramo(it["archivo"], dur(it["archivo"]) - L.get("cortar_final", 4.5), i, it["nombre"], f"p_{i:03d}b.mp4")
        caps.append((t, f"#{i} {it['nombre']}")); partes += [f"p_{i:03d}a.mp4", f"p_{i:03d}b.mp4"]; t += dt + dur(f"p_{i:03d}b.mp4")
    tarjeta(L["items"][-1]["archivo"], "SUSCRÍBETE", L.get("cierre", "Para más trucos y secretos cada semana"), 6, "p_999.mp4", L.get("outro", ""), L.get("voz")); partes.append("p_999.mp4")
    open("lista.txt", "w").write("".join(f"file '{p}'\n" for p in partes))
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-c", "copy", "-movflags", "+faststart", out])
    mm = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"
    desc = (L.get("descripcion", "") + "\n\nCapítulos:\n" + "\n".join(f"{mm(a)} {b}" for a, b in [(0, "Inicio")] + caps)
            + "\n\n" + L.get("hashtags", ""))
    json.dump({"titulo": L["titulo"], "descripcion": desc, "duracion_min": round(dur(out) / 60, 1)}, open(out[:-4] + "_youtube.json", "w"), ensure_ascii=False, indent=1)
    print("RECOPILACIÓN LISTA:", out, round(dur(out) / 60, 1), "min"); print(desc)

if __name__ == "__main__": main()
