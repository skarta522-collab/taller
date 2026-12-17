# Manda al celular (ntfy) cada reel con su texto y el botón "Aprobar para <página>".
# Uso: python3 motor/avisar.py <carpeta con mp4 y txt> clave1 clave2 ...   (necesita NTFY_TEMA)
import json, os, subprocess, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
CARP, CLAVES = sys.argv[1], sys.argv[2:]
TEMA = os.environ["NTFY_TEMA"]
NOMBRES = {"nivelpro": "Nivel Pro y Colombia game pass Ultimate", "gamepassbogota": "Game pass bogota", "kratox": "Kratox Games", "errocode": "Errocode (Facebook e Instagram)"}

def leer(f, defecto=""):
    f = os.path.join(CARP, f)
    return open(f).read().strip() if os.path.exists(f) else defecto

for k in CLAVES:
    n = NOMBRES.get(leer(k + "_pagina.txt", "nivelpro"), "Nivel Pro")
    video = next((os.path.join(CARP, k + s) for s in ("_liviano.mp4", ".mp4", "_vista.mp4") if os.path.exists(os.path.join(CARP, k + s))), "")
    chico = "_vista.mp4" if os.path.exists(os.path.join(CARP, k + "_vista.mp4")) else "_liviano.mp4"  # la copia que queda en la rama
    ficha = subprocess.run(["python3", os.path.join(os.path.dirname(__file__), "publicar.py"), "/tmp", "ficha"],
                           env={**os.environ, "CLAVE": k}, capture_output=True, text=True).stdout.strip().splitlines()[-1]
    texto = leer(k + "_publicacion.txt") + (f"\n\nErrocode: si tocas Aprobar, sale en su Facebook y su Instagram en el siguiente horario libre (12:30 pm, 6:30 pm u 8 pm)." if "Errocode" in n else f"\n\nFacebook {n}: si tocas Aprobar, sale solo en el siguiente horario libre (12:30 pm, 6:30 pm u 8 pm)." + (" Después sale solo en TikTok (1 pm u 8:30 pm)." if leer(k + "_pagina.txt", "nivelpro") in ("nivelpro", "gamepassbogota") else ""))
    titulo = f"Para {n}: {k}"
    acciones = [{"action": "http", "label": f"Aprobar para {n}", "url": f"https://ntfy.sh/{TEMA}-ok",
                 "method": "POST", "body": f"{k} {ficha}", "clear": True}]
    # Un solo aviso con el VIDEO adjunto + el botón Aprobar, para verlo antes de decidir (el adjunto dura ~3 h en ntfy).
    ok = False
    vista = f"/tmp/{k}_vista.mp4"  # copia chica (~2 MB) para el celular: ntfy rechaza (413) cuando se pasa del cupo de adjuntos
    if video.endswith("_vista.mp4"): pass  # ya es la copia chica
    elif os.path.exists(video) and subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", "scale=480:-2", "-c:v", "libx264",
                                                 "-crf", "30", "-preset", "veryfast", "-c:a", "aac", "-b:a", "64k", vista]).returncode == 0:
        video = vista
    repo = os.environ.get('FABRICA_REPO') or os.environ.get('GITHUB_REPOSITORY', 'skarta522-collab/fabrica-reels')
    texto += f"\n\nSi no ves el video aquí (se reproduce directo): https://github.com/{repo}/raw/videos/{k}{chico}"
    rel = leer(k + "_release.txt").split()
    if len(rel) == 2: texto += f"\nCalidad completa (se descarga): https://github.com/{repo}/releases/download/{rel[0]}/{rel[1]}"
    if os.path.exists(video) and os.path.getsize(video) < 15_000_000:
        q = urllib.parse.urlencode({"title": titulo, "message": texto + "\n\n▶ Toca el video para verlo antes de aprobar.",
                                    "actions": json.dumps(acciones), "filename": k + ".mp4"})
        r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-T", video, f"https://ntfy.sh/{TEMA}?{q}"],
                           capture_output=True, text=True)
        ok = r.stdout.strip() == "200"
        if not ok: print("ntfy no aceptó el video de", k, "(código", r.stdout.strip() + "); mando el aviso sin video.")
    if not ok:
        msg = {"topic": TEMA, "title": titulo, "message": texto + "\n\n(El video no se pudo adjuntar: está en la rama videos del repo.)",
               "actions": acciones}
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", json.dumps(msg).encode(), {"Content-Type": "application/json"}), timeout=30)
    print("Aviso enviado:", k, "->", n)
