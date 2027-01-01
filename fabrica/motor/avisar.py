# Manda al celular (ntfy) cada reel con su texto.
# 17-dic-2026 (pedido del dueño): antes de avisar, la fábrica revisa el reel (revisar_reel.py). Si no pasa, NO se publica y
# llega un aviso con el motivo. Si pasa, llega con el botón Rechazar: si nadie lo toca en 2 horas, se publica solo en el
# siguiente horario (lo hace publicar.py al recoger). AUTO_PUBLICAR=no vuelve al modo viejo (solo botón Aprobar).
# Uso: python3 motor/avisar.py <carpeta con mp4 y txt> clave1 clave2 ...   (necesita NTFY_TEMA)
def t8(t):
    import base64
    return "=?UTF-8?B?" + base64.b64encode(str(t).encode()).decode() + "?="  # 19-dic: sin esto las tildes salían rotas en el celular
import json, os, subprocess, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
CARP, CLAVES = sys.argv[1], sys.argv[2:]
TEMA = os.environ["NTFY_TEMA"]
AUTO = os.environ.get("AUTO_PUBLICAR", "si") != "no"
from revisar_reel import revisar

def ntfy_simple(titulo, texto, tema=None):
    urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{tema or TEMA}", texto.encode(), {"Title": t8(titulo)}), timeout=30)
NOMBRES = {"nivelpro": "Nivel Pro y Colombia game pass Ultimate", "gamepassbogota": "Game pass bogota", "kratox": "Kratox Games", "errocode": "Errocode (Facebook e Instagram)", "gta6secrets": "YouTube GTA 6 Secrets (inglés)", "gta6de": "YouTube GTA 6 Geheimnisse (alemán)", "gta6ar": "YouTube GTA 6 en árabe", "secretosgamer": "YouTube Secretos Gamer"}

def leer(f, defecto=""):
    f = os.path.join(CARP, f)
    return open(f).read().strip() if os.path.exists(f) else defecto

def pausa_fb():
    """1-ene: si Facebook está en pausa (publicar.py la anota en aprobados.json), devuelve hasta cuándo; si no, vacío."""
    import time
    try: t = float(json.loads(leer("aprobados.json", "{}")).get("facebook_pausa") or 0)
    except Exception: return ""  # noqa: BLE001
    if t <= time.time(): return ""
    z = time.gmtime(t - 5 * 3600)
    return ("lun mar mié jue vie sáb dom".split()[z.tm_wday] + f" {z.tm_mday}-" + "ene feb mar abr may jun jul ago sep oct nov dic".split()[z.tm_mon - 1]
            + " a las " + time.strftime("%I:%M ", z).lstrip("0") + ("am" if z.tm_hour < 12 else "pm"))

def verdad(texto, n, pausa):
    """El aviso dice a dónde va el reel de verdad: los de YouTube no van a Facebook, y en pausa nada sale en el siguiente horario."""
    import re
    if n.startswith("YouTube"):
        texto = re.sub(r"\n\nFacebook YouTube[^\n]*", lambda m: f"\n\n{n}: pasó la revisión y queda listo para la próxima subida a YouTube. No va a Facebook.", texto)
        return texto.replace("se publica sola en su horario", "queda aprobado para esa subida")
    if pausa:
        texto = re.sub(r"en el siguiente horario libre \([^)]*\)", f"cuando termine la pausa de Facebook ({pausa}); mientras tanto queda guardado", texto)
        texto = texto.replace("se publica sola en su horario", "queda aprobado y sale después de la pausa")
    return texto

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
    if AUTO:
        malos, datos = revisar(video, leer(k + "_pagina.txt", "nivelpro"), leer(k + "_publicacion.txt")) if video else (["no encontré el video"], {})
        print("Revisión", k, datos, malos or "OK")
        if malos:
            ntfy_simple(f"No pasó la revisión: {k}", f"Este reel para {n} NO se va a publicar porque: " + "; ".join(malos) +
                        ".\nNo tienes que hacer nada: la fábrica sigue con los demás. Pásale este aviso a Claude si se repite.")
            print("NO PASÓ, no se publica:", k); continue
        texto = texto.replace("si tocas Aprobar, sale", "pasó la revisión y sale")
        texto += (f"\n\n✅ Revisado: dura {datos.get('segundos')} s, voz al volumen de redes y con subtítulos."
                  "\n⏳ Si en 2 horas no tocas RECHAZAR, se publica sola en su horario. 'Publicar' la deja lista sin esperar.")
        acciones = [{"action": "http", "label": "Rechazar", "url": f"https://ntfy.sh/{TEMA}-no", "method": "POST", "body": f"{k} {ficha}", "clear": True},
                    {"action": "http", "label": "Publicar", "url": f"https://ntfy.sh/{TEMA}-ok", "method": "POST", "body": f"{k} {ficha}", "clear": True}]
        ntfy_simple("auto", f"{k} {ficha}", f"{TEMA}-auto")  # empieza a contar las 2 horas (lo lee publicar.py)
    texto = verdad(texto, n, pausa_fb())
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
        q = urllib.parse.urlencode({"title": titulo, "message": texto + "\n\n▶ Toca el video para verlo.",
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
