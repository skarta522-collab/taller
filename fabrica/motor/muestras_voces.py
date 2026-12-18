# Muestras de narradores (gratis) para que el dueño elija: misma frase, ~10 s cada una, en mp3.
# Uso: python3 muestras_voces.py carpeta_salida
# Voces de Microsoft (edge-tts, gratis) y voces de Gemini TTS (plan gratis de la llave 1; si no hay cupo, se saltan).
import asyncio, base64, json, os, re, subprocess, sys, urllib.request, urllib.error
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
FRASE = ("¿Sabías que en Halo 2 hay un arma secreta escondida dentro del Scarab? "
         "Guarda este video, porque te muestro exactamente dónde está y cómo sacarla. Mira.")
EDGE = [  # archivo, voz, velocidad, tono
    ("hombre_mexico_jorge", "es-MX-JorgeNeural", "+6%", "-2Hz"),
    ("hombre_colombia_gonzalo", "es-CO-GonzaloNeural", "+4%", "-3Hz"),
    ("hombre_latino_eeuu_alonso", "es-US-AlonsoNeural", "+6%", "+0Hz"),
    ("hombre_multilingue_andrew", "en-US-AndrewMultilingualNeural", "+4%", "+0Hz"),
    ("mujer_mexico_dalia_actual", "es-MX-DaliaNeural", "-6%", "-3Hz"),
    ("mujer_latina_eeuu_paloma", "es-US-PalomaNeural", "+6%", "+0Hz"),
    ("mujer_multilingue_ava", "en-US-AvaMultilingualNeural", "+4%", "+0Hz"),
]
GEM = [("hombre_gemini_charon", "Charon"), ("hombre_gemini_fenrir", "Fenrir"), ("mujer_gemini_kore", "Kore"), ("mujer_gemini_aoede", "Aoede")]
ESTILO = ("Lee esto en español latinoamericano neutro, como un narrador de videos de trucos de videojuegos en TikTok: "
          "voz natural y cercana, con energía y emoción, ritmo ágil, pequeña pausa antes de \"Mira\". Texto: ")

async def edge(nombre, voz, vel, tono):
    import edge_tts
    await edge_tts.Communicate(FRASE, voz, rate=vel, pitch=tono).save(os.path.join(OUT, nombre + ".mp3"))

def gemini_tts(nombre, voz, clave):
    lista = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": clave}), timeout=30))
    tts = sorted([m["name"].split("/")[-1] for m in lista.get("models", []) if "tts" in m["name"] and "flash" in m["name"]], reverse=True)
    for modelo in tts or ["gemini-2.5-flash-preview-tts"]:
        cuerpo = {"contents": [{"parts": [{"text": ESTILO + FRASE}]}],
                  "generationConfig": {"responseModalities": ["AUDIO"],
                                       "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voz}}}}}
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                                     json.dumps(cuerpo).encode(), {"Content-Type": "application/json", "x-goog-api-key": clave})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=120))
        except urllib.error.HTTPError as e:
            print("Gemini TTS", modelo, voz, "->", e.code, re.sub(r"\s+", " ", e.read().decode(errors="ignore"))[:200]); continue
        parte = r["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = os.path.join(OUT, nombre + ".pcm"); open(pcm, "wb").write(base64.b64decode(parte["data"]))
        tasa = re.search(r"rate=(\d+)", parte.get("mimeType", "")); tasa = tasa.group(1) if tasa else "24000"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", tasa, "-ac", "1", "-i", pcm, "-b:a", "128k",
                        os.path.join(OUT, nombre + ".mp3")], check=True)
        os.remove(pcm); print("OK", nombre, "con", modelo); return True
    return False

for n, v, vel, t in EDGE:
    try: asyncio.run(edge(n, v, vel, t)); print("OK", n)
    except Exception as e: print("NO", n, str(e)[:120])  # noqa: BLE001
clave = os.environ.get("GEMINI_API_KEY", "").strip()
if clave:
    import time
    for n, v in GEM:
        try: gemini_tts(n, v, clave)
        except Exception as e: print("NO", n, str(e)[:120])  # noqa: BLE001
        time.sleep(22)  # el plan gratis de voz admite pocas peticiones por minuto
