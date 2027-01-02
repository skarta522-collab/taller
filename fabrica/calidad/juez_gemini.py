# Juez de reels con Gemini (API gratis de Google AI Studio). No gasta uso de Claude.
# Uso: python3 calidad/juez_gemini.py salida/<clave>.mp4 [--reel reels/<clave>.json] [--salida salida/<clave>_juez.md]
# Necesita la variable GEMINI_API_KEY (secreto del repositorio). Sin ella, no hace nada.
# Lo que dice Gemini es una OPINIÓN para revisar: Claude la revisa antes de usarla.
import argparse, json, os, sys, time, urllib.error, urllib.request

CLAVE = os.environ.get("GEMINI_API_KEY", "").strip()  # el juez usa la llave 1; si falla, solo avisa (el reel sigue)
MODELO = os.environ.get("GEMINI_MODELO", "")  # vacío = elegir solo el Flash más nuevo disponible
API = "https://generativelanguage.googleapis.com"

REGLAS = """Eres el juez de calidad de una página de videojuegos en Colombia (Nivel Pro). Mira el reel completo, con sonido.
Califica de 1 a 10 con estas reglas del dueño:
1. Gancho fuerte en los primeros 3 segundos (pregunta o frase que da curiosidad, por ejemplo "¿Qué pasaría si…?", "¿Ya encontraste…?").
2. Voz narradora clara: se entiende bien por encima de la música.
3. Si es un truco o secreto: muestra el apoyo visual que el truco necesite (mapa con el lugar marcado, el momento exacto, la ubicación, el estado, el botón o el objeto). El mapa NO es obligatorio: solo cuenta que el apoyo sirva para repetir el truco.
4. En los trucos, la primera pista concreta (un lugar, un objeto, un personaje o una condición con su nombre) se oye antes del segundo 5, y "Guarda este video" va después de esa pista, no antes. La respuesta completa sigue al final. En las historias esto no cuenta: pon true.
5. Letras palabra por palabra que se leen bien y no quedan tapadas por los botones ni la descripción de TikTok (abajo y a la derecha).
6. Cortes al ritmo de la música, sin pantallas negras ni silencios raros; mejor si usa cinemáticas o gameplay vistoso.
7. Cierra invitando a escribir al WhatsApp.
Responde SOLO con JSON válido, en español, así:
{"nota": 7, "cumple": {"gancho": true, "voz": true, "apoyo": false, "guarda": true, "letras": true, "ritmo": true, "whatsapp": true},
 "lo_mejor": "una frase", "ideas": ["idea concreta 1", "idea concreta 2", "idea concreta 3"]}
Las ideas deben ser concretas (qué segundo, qué cambiar), máximo 3."""

def pedir(url, datos=None, cab=None, metodo=None):
    req = urllib.request.Request(url, data=datos, headers=cab or {}, method=metodo)
    with urllib.request.urlopen(req, timeout=int(os.environ.get("JUEZ_TIMEOUT", "60"))) as r: return r.headers, r.read()

def elegir_modelo():
    """Pide a Google la lista de modelos y toma el Flash más nuevo que acepte video (los nombres cambian con el tiempo)."""
    import re
    _, c = pedir(f"{API}/v1beta/models?key={CLAVE}&pageSize=200")
    nombres = [m["name"].split("/")[-1] for m in json.loads(c).get("models", [])
               if "generateContent" in m.get("supportedGenerationMethods", [])]
    malos = ("lite", "image", "tts", "live", "audio", "embed", "thinking", "exp", "preview", "8b")
    buenos = [n for n in nombres if n.startswith("gemini-") and "flash" in n and not any(x in n for x in malos)]
    if not buenos: buenos = [n for n in nombres if n.startswith("gemini-") and "flash" in n]
    ver = lambda n: [int(x) for x in re.findall(r"\d+", n.split("flash")[0])] or [0]
    return sorted(buenos, key=ver, reverse=True)[:3] or ["gemini-flash-latest"]

def subir(video):
    tam = os.path.getsize(video)
    h, _ = pedir(f"{API}/upload/v1beta/files?key={CLAVE}", json.dumps({"file": {"display_name": os.path.basename(video)}}).encode(),
                 {"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                  "X-Goog-Upload-Header-Content-Length": str(tam), "X-Goog-Upload-Header-Content-Type": "video/mp4",
                  "Content-Type": "application/json"}, "POST")
    url = h["X-Goog-Upload-URL"]
    _, cuerpo = pedir(url, open(video, "rb").read(), {"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize",
                                                     "Content-Length": str(tam)}, "POST")
    f = json.loads(cuerpo)["file"]
    for _ in range(40):  # esperar a que Google termine de procesar el video (máx. ~80 s)
        if f.get("state") == "ACTIVE": return f
        time.sleep(2)
        _, c = pedir(f"{API}/v1beta/{f['name']}?key={CLAVE}"); f = json.loads(c)
    raise RuntimeError("Gemini no terminó de procesar el video")

def liviano(video):
    """Copia pequeña (640 px, 15 cuadros, audio liviano) para que la subida y el análisis sean rápidos."""
    import subprocess
    out = os.path.splitext(video)[0] + "_paraJuez.mp4"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", "scale=-2:640", "-r", "15",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "32", "-c:a", "aac", "-b:a", "64k", out])
    return out if r.returncode == 0 and os.path.exists(out) else video

def juzgar(video, extra=""):
    chico = liviano(video)
    try: f = subir(chico)
    finally:
        if chico != video:
            try: os.remove(chico)
            except OSError: pass
    try:
        cuerpo = {"contents": [{"parts": [{"file_data": {"mime_type": "video/mp4", "file_uri": f["uri"]}},
                                          {"text": REGLAS + extra}]}],
                  "generationConfig": {"response_mime_type": "application/json", "temperature": 0.3,
                                       "media_resolution": "MEDIA_RESOLUTION_LOW"}}
        global MODELO
        modelos = [MODELO] if MODELO else elegir_modelo()
        c, ultimo = None, None
        for MODELO in modelos:  # si un modelo está saturado (503/429), esperar y reintentar, luego probar el siguiente
            for espera in (0, 8):
                time.sleep(espera)
                try:
                    _, c = pedir(f"{API}/v1beta/models/{MODELO}:generateContent?key={CLAVE}", json.dumps(cuerpo).encode(),
                                 {"Content-Type": "application/json"}, "POST"); break
                except urllib.error.HTTPError as e:
                    ultimo = e
                    if e.code == 404: break  # ese nombre de modelo ya no existe: probar el siguiente
                    if e.code not in (429, 500, 503): raise
            if c: break
        if not c: raise ultimo
        texto = json.loads(c)["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(texto)
    finally:
        try: pedir(f"{API}/v1beta/{f['name']}?key={CLAVE}", metodo="DELETE")  # no dejar el video guardado en Google
        except Exception: pass  # noqa: BLE001

def main():
    global CLAVE, MODELO
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--reel"); ap.add_argument("--salida")
    a = ap.parse_args()
    if not CLAVE:
        print("Juez sin correr: falta el secreto GEMINI_API_KEY."); return
    base = os.path.splitext(a.video)[0]
    extra = ""
    if a.reel and os.path.exists(a.reel):
        R = json.load(open(a.reel)); extra = f"\nContexto: serie «{R.get('serie','')}», título «{R.get('titulo','')}»."
    # 17-dic: el juez (sube video, gasta más cupo) usa primero la llave 2 y, si falla, la 1; así no le quita cupo al guionista
    llaves = [k for k in (CLAVE,) if k]  # 21-dic: la llave 2 ya no tiene plan gratis (403)
    for i, k in enumerate(llaves[:-1]):
        CLAVE, MODELO = k, os.environ.get("GEMINI_MODELO", "")
        try:
            J = juzgar(a.video, extra); break
        except Exception as e:  # noqa: BLE001
            print("Juez: la llave 2 de Gemini no respondió (", type(e).__name__, "): pruebo la llave 1")
    else:
        J = None
    CLAVE, MODELO = (CLAVE, MODELO) if J else (llaves[-1], os.environ.get("GEMINI_MODELO", ""))
    try:
        J = J or juzgar(a.video, extra)
    except Exception as e:  # noqa: BLE001  (sin clave válida, sin cupo gratis, etc.: el reel sigue igual)
        extra_err = ""
        if hasattr(e, "read"):
            try: extra_err = " – " + e.read().decode().replace("\n", " ")[:400]
            except Exception: pass  # noqa: BLE001
        print(f"Juez sin respuesta (modelo {MODELO or '?'}): {str(e)[:200]}{extra_err}".replace(CLAVE, "***") if CLAVE else str(e)); return
    J["video"] = os.path.basename(a.video); J["modelo"] = MODELO
    if a.reel and os.path.exists(a.reel):
        R = json.load(open(a.reel)); J["clave"] = R.get("clave"); J["titulo"] = R.get("titulo")
    json.dump(J, open(base + "_juez.json", "w"), ensure_ascii=False, indent=1)
    marca = {True: "✅", False: "❌"}
    md = [f"## Opinión de Gemini (sin revisar por Claude) – {os.path.basename(a.video)}", "",
          f"**Nota: {J.get('nota', '?')}/10**", "",
          "Cumple: " + " · ".join(f"{marca.get(v, '?')} {k}" for k, v in (J.get("cumple") or {}).items()), "",
          f"Lo mejor: {J.get('lo_mejor', '')}", "", "Ideas para mejorarlo:", *[f"- {i}" for i in J.get("ideas", [])[:3]]]
    open(a.salida or base + "_juez.md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))

if __name__ == "__main__":
    main()
