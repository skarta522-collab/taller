"""Noticias de videojuegos del día (19-dic-2026, pedido de Jhossep): GTA 6, juegos, consolas, PC y compañías
(Xbox, PlayStation, Nintendo, Steam). Lee RSS públicos (temas/noticias_fuentes.txt), elige 1 o 2 noticias reales de
las últimas 24 h que estén en AL MENOS DOS medios distintos, descarta rumores y filtraciones, y escribe guiones cortos
para la cola. Pasan por la misma revisión y el mismo aviso con Rechazar que los demás reels."""
import json, os, re, time, urllib.request, email.utils, xml.etree.ElementTree as ET

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTES = os.path.join(RAIZ, "temas", "noticias_fuentes.txt")
HECHAS = os.path.join(RAIZ, "temas", "noticias_hechas.json")
RUMOR = re.compile(r"rumou?r|leak|filtr|reportedly|insider|could be|might|may be|allegedly|según fuentes|podría|dataminer|datamine", re.I)
VACIAS = set("the a an of to in on for and or with at by from is are be new your you this that how why what it its as gets out up its game games now".split())

def _fecha(t):
    try: return email.utils.parsedate_to_datetime(t).timestamp()
    except Exception: pass  # noqa: BLE001
    try: return time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception: return 0  # noqa: BLE001

def leer():
    items = []
    for linea in open(FUENTES, encoding="utf-8"):
        if not linea.strip() or linea.startswith("#") or "|" not in linea: continue
        nombre, url = [x.strip() for x in linea.split("|", 1)]
        try:
            raiz = ET.fromstring(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 fabrica-reels"}), timeout=30).read())
        except Exception as e: print("Noticias: no leí", nombre, str(e)[:60]); continue  # noqa: BLE001
        n = 0
        for it in raiz.iter():
            if not it.tag.split("}")[-1] in ("item", "entry"): continue
            g = lambda k: next((c.text or "" for c in it if c.tag.split("}")[-1] == k), "")
            enlace = g("link") or next((c.get("href", "") for c in it if c.tag.split("}")[-1] == "link"), "")
            items.append({"fuente": nombre, "titulo": re.sub(r"\s+", " ", g("title")).strip(), "enlace": enlace.strip(),
                          "resumen": re.sub(r"<[^>]+>|\s+", " ", g("description") or g("summary"))[:600].strip(),
                          "fecha": _fecha(g("pubDate") or g("published") or g("updated"))}); n += 1
        print("Noticias:", nombre, n)
    return items

def claves(t): return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2 and w not in VACIAS}

def elegir(items, maximo=2):
    """Noticias de las últimas 24 h, sin rumores, confirmadas en al menos dos medios distintos (títulos parecidos)."""
    hechas = json.load(open(HECHAS)) if os.path.exists(HECHAS) else []
    ahora = time.time(); hoy = [x for x in items if ahora - x["fecha"] < 26 * 3600 and x["titulo"] and not RUMOR.search(x["titulo"] + " " + x["resumen"][:200])]
    grupos = []
    for x in hoy:
        k = claves(x["titulo"])
        if len(k) < 3: continue
        for g in grupos:
            if len(k & g["k"]) >= 3 or (len(k & g["k"]) >= 2 and len(k & g["k"]) / min(len(k), len(g["k"])) >= 0.5):
                g["items"].append(x); g["k"] |= k; break
        else: grupos.append({"k": set(k), "items": [x]})
    def peso(g):
        t = " ".join(i["titulo"] for i in g["items"]).lower()
        return (2 if re.search(r"gta ?(6|vi)|grand theft auto vi", t) else 0) + (1 if re.search(r"xbox|game pass|playstation|ps5|nintendo|switch|steam|valve", t) else 0) + len({i["fuente"] for i in g["items"]})
    buenos = [g for g in grupos if len({i["fuente"] for i in g["items"]}) >= 2 and not any(i["enlace"] in hechas for i in g["items"])]
    return sorted(buenos, key=peso, reverse=True)[:maximo]

ESCRIBIR = """Eres guionista de Shorts de noticias de videojuegos en español latino. Con SOLO estos textos de noticias (de varios
medios), escribe un guion de 30 a 45 segundos (70 a 110 palabras). Reglas: solo hechos que digan los textos; si los medios no
coinciden en un dato, no lo uses; nada de rumores ni filtraciones; nombra al menos un medio ("según IGN"). Primera frase: gancho con
la noticia concreta (no preguntes "¿sabías?"). Incluye la palabra "Mira" una vez antes del dato más importante. Termina con:
"Síguenos para más noticias de videojuegos." y luego exactamente: CIERRE
Responde JSON: {"titulo": "máx 45 letras", "juego": "nombre exacto del juego principal o vacío si es de una consola/compañía",
"tema": "gta6|xbox|playstation|nintendo|pc|otro", "texto": "...", "publicacion": "1 pregunta para comentar + fuentes + 4 hashtags"}
NOTICIAS:
"""

def escribir(gemini, PAGINAS, video_de, maximo=2):
    """Devuelve las rutas de los guiones de noticias que dejó en la cola."""
    # Nintendo no publica sus juegos en Steam ni en la tienda de Xbox: sin video propio para el reel, se saltan por ahora
    grupos = [g for g in elegir(leer(), maximo * 5)
              if not re.search(r"nintendo|switch|zelda|mario|pok[eé]mon|kirby|metroid|smash bros", " ".join(i["titulo"] for i in g["items"]), re.I)]
    hechas = json.load(open(HECHAS)) if os.path.exists(HECHAS) else []
    salida = []
    for g in grupos:
        if len(salida) >= maximo: break
        txt = "\n".join(f"- {i['fuente']}: {i['titulo']}. {i['resumen']}" for i in g["items"][:5])
        try: r = gemini(ESCRIBIR + txt)
        except Exception as e: print("Noticia sin guion:", str(e)[:80]); continue  # noqa: BLE001
        if not r or not r.get("texto"): continue
        tema = r.get("tema", "otro"); juego = (r.get("juego") or "").strip()
        pag = "gamepassbogota" if tema == "gta6" else "nivelpro" if tema == "xbox" else "kratox"
        if tema == "gta6": juego = "Grand Theft Auto VI"
        video = ""
        try: video = video_de(juego)[0] if juego else ""
        except Exception: video = ""  # noqa: BLE001
        if not video and tema in ("xbox", "gta6"):
            try: video = video_de("Grand Theft Auto VI" if tema == "gta6" else "Forza Horizon 6")[0]
            except Exception: video = ""  # noqa: BLE001
        if not video: print("Noticia sin video para", juego or tema, "- la salto:", r.get("titulo")); continue
        texto = r["texto"].replace("CIERRE", PAGINAS[pag]["voz_cierre"]).strip()
        if "Mira" not in texto: texto = texto.replace(". ", ". Mira: ", 1)
        clave = ("gta6_noticia_" if tema == "gta6" else "noticia_") + re.sub(r"[^a-z0-9]+", "_", r["titulo"].lower())[:40].strip("_")
        C = {"clave": clave, "pagina": pag, "tipo": "noticia", "serie": "NOTICIAS DE GTA 6" if tema == "gta6" else "NOTICIAS GAMER",
             "titulo": r["titulo"], "juego": juego, "video": video, "texto": texto, "palabra_revelacion": "Mira", "musica": "aventura",
             "credito": "Fuentes: " + ", ".join(sorted({i["fuente"] for i in g["items"]})), "fuentes": [i["enlace"] for i in g["items"]][:5],
             "publicacion": r.get("publicacion", r["titulo"]) + "\nFuentes: " + ", ".join(sorted({i["fuente"] for i in g["items"]})), "hecho_por": "fabrica"}
        f = os.path.join(RAIZ, "reels", "cola", "a_" + clave + ".json")
        json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); salida.append(f)
        hechas += [i["enlace"] for i in g["items"]]; print("NOTICIA:", r["titulo"], "|", C["credito"], "| página", pag)
    json.dump(hechas[-400:], open(HECHAS, "w"), indent=1)
    return salida
