"""20-dic (el dueño: "crear algún buscador de este tipo de creadores, algún aparato que esté buscando todo el día"):
BUSCADOR DE CREADORES Y FUENTES. Varias veces al día pregunta a Gemini con búsqueda de Google (grounding, gratis
dentro del cupo) por creadores de gameplay de cualquier país e idioma que permitan POR ESCRITO usar sus videos, y por
fuentes nuevas (editoras, kits de prensa, bancos). Solo deja CANDIDATOS en temas/candidatos_creadores.json: nunca los
agrega a temas/fuentes.json; de noche Claude (522) los verifica. No resuelve verificaciones anti-robot ni entra a cuentas.
Uso: python3 motor/buscador_creadores.py"""
import json, os, random, re, sys, time, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "temas", "candidatos_creadores.json")
TEMAS = ["no copyright gameplay {j} free to use credit", "{j} gameplay free to use for youtube shorts creators permission",
         "{j} gameplay sin copyright libre para usar con créditos", "press kit {j} trailer media usage allowed creators",
         "royalty free gaming b-roll footage commercial use"]
JUEGOS = ["GTA 6", "GTA 5", "Minecraft", "Fortnite", "Call of Duty", "Forza Horizon 5", "Halo", "Roblox", "EA FC", "Valorant",
          "Apex Legends", "Red Dead Redemption 2", "Cyberpunk 2077", "Elden Ring", "Phasmophobia", "Rocket League"]
PEDIDO = """Busca en la web: "{q}". Quiero creadores de videos de videojuegos (YouTube, TikTok, Twitch, sitios propios) o
fuentes de material que digan POR ESCRITO que otros pueden usar o cortar sus videos en su propio contenido.
Para cada uno devuelve SOLO JSON {{"candidatos": [{{"nombre": "...", "plataforma": "...", "direccion": "URL de la página donde lo dice",
"juegos": ["..."], "frase_del_permiso": "la frase exacta copiada de la página", "credito_pedido": "qué crédito piden o ''",
"monetizar": "si/no/no dice"}}]}}. No inventes: si no ves la frase exacta en la página, no lo incluyas. Máximo 6."""


def gemini_busca(prompt):
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if not k: return None
    cuerpo = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    for modelo in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
        try:
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                                         json.dumps(cuerpo).encode(), {"Content-Type": "application/json", "x-goog-api-key": k})
            r = json.load(urllib.request.urlopen(req, timeout=120))
            txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])
            m = re.search(r"\{.*\}", txt, re.S)
            return json.loads(m.group(0)) if m else None
        except Exception as e: print("Gemini con búsqueda no respondió (", modelo, "):", str(e)[:100])  # noqa: BLE001
    return None


def main():
    hechos = json.load(open(SALIDA)) if os.path.exists(SALIDA) else []
    vistos = {(c.get("direccion") or "").lower() for c in hechos}
    n = 0
    for _ in range(int(os.environ.get("BUSQUEDAS", "2"))):
        q = random.choice(TEMAS).format(j=random.choice(JUEGOS))
        r = gemini_busca(PEDIDO.format(q=q)) or {}
        for c in r.get("candidatos", []):
            d = (c.get("direccion") or "").strip()
            if not d.startswith("http") or d.lower() in vistos or not c.get("frase_del_permiso"): continue
            c.update({"busqueda": q, "encontrado": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "estado": "por verificar"})
            hechos.append(c); vistos.add(d.lower()); n += 1
    json.dump(hechos[-300:], open(SALIDA, "w"), ensure_ascii=False, indent=1)
    print("CANDIDATOS NUEVOS:", n, "| total por verificar:", sum(1 for c in hechos if c.get("estado") == "por verificar"))


if __name__ == "__main__":
    main()
