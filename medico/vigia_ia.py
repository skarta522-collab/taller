"""Vigía de IA (19-dic-2026): una vez por semana mira qué modelos de IA nuevos se pueden usar GRATIS y avisa al celular.
Fuentes públicas: lista de modelos de OpenRouter (los que cuestan 0, muchos chinos: DeepSeek, Qwen, GLM, Kimi...) y la lista de
modelos de Gemini de la llave del taller. Guarda el historial en vigia_ia.json (rama "vigia-ia") para avisar solo lo nuevo.
No se registra en nada, no acepta términos ni cambia llaves: solo mira y avisa. Probar o conectar algo nuevo lo decide el dueño."""
import json, os, time, urllib.request

H = "vigia_ia.json"
hist = json.load(open(H)) if os.path.exists(H) else {"vistos": {}, "corridas": []}

def bajar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "taller-vigia"}), timeout=40) as r:
        return json.load(r)

encontrados = {}
try:
    for m in bajar("https://openrouter.ai/api/v1/models").get("data", []):
        p = m.get("pricing", {})
        if m["id"].endswith(":free") or (str(p.get("prompt")) in ("0", "0.0") and str(p.get("completion")) in ("0", "0.0")):
            encontrados["openrouter:" + m["id"]] = m.get("name", m["id"])
except Exception as e: print("OpenRouter no respondió:", str(e)[:100])  # noqa: BLE001
k = os.environ.get("GEMINI_API_KEY", "").strip()
if k:
    try:
        for m in bajar("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key=" + k).get("models", []):
            encontrados["gemini:" + m["name"].split("/")[-1]] = m.get("displayName", m["name"])
    except Exception as e: print("Gemini no respondió:", str(e)[:60].replace(k, "***"))  # noqa: BLE001

primera = not hist["vistos"]
nuevos = {i: n for i, n in encontrados.items() if i not in hist["vistos"]}
for i in nuevos: hist["vistos"][i] = time.strftime("%Y-%m-%d")
hist["corridas"] = (hist["corridas"] + [{"fecha": time.strftime("%Y-%m-%d"), "gratis": len(encontrados), "nuevos": len(nuevos)}])[-60:]
json.dump(hist, open(H, "w"), ensure_ascii=False, indent=1)
print("Modelos gratis vistos:", len(encontrados), "| nuevos:", len(nuevos))
for i, n in sorted(nuevos.items()): print("NUEVO", i, "-", n)

if nuevos and not primera:
    CHINAS = ("deepseek", "qwen", "glm", "z-ai", "zhipu", "kimi", "moonshot", "minimax", "baidu", "ernie", "hunyuan", "tencent", "stepfun", "doubao", "bytedance", "yi-")
    lista = sorted(nuevos, key=lambda i: (not any(c in i.lower() for c in CHINAS), i))[:8]
    texto = ("IA nuevas gratis esta semana (" + str(len(nuevos)) + "): " + ", ".join(nuevos[i] for i in lista)
             + ". Si alguna te interesa para la fábrica, dime y la pruebo de noche con el crédito gratis.")
    import base64
    llave, priv = os.environ.get("LLAVE", ""), "skarta522-collab/fabrica-reels"
    if llave:
        ruta = f"https://api.github.com/repos/{priv}/contents/aviso.txt"
        cab = {"Authorization": "Bearer " + llave, "Accept": "application/vnd.github+json", "User-Agent": "taller-vigia"}
        sha = None
        try: sha = json.load(urllib.request.urlopen(urllib.request.Request(ruta + "?ref=avisos-medico", headers=cab), timeout=30)).get("sha")
        except Exception: pass  # noqa: BLE001
        datos = {"message": "Aviso del vigía de IA", "branch": "avisos-medico", "content": base64.b64encode(texto[:900].encode()).decode()}
        if sha: datos["sha"] = sha
        try: urllib.request.urlopen(urllib.request.Request(ruta, json.dumps(datos).encode(), cab, method="PUT"), timeout=30); print("AVISO:", texto)
        except Exception as e: print("No pude avisar:", str(e)[:80])  # noqa: BLE001
elif primera: print("Primera corrida: guardo la lista sin avisar (todo sería 'nuevo').")
