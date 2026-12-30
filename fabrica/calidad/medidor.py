# Medidor de resultados de los reels (gratis, sin PC).
# Lee vistas, me gusta, comentarios, compartidos y guardados de cada reel publicado en:
#   - TikTok @game.pass.ultimat64 y @game.pass.ultimat7 (perfil público, sin token)
#   - Página de Facebook Nivel Pro (necesita el secreto META_TOKEN_NIVELPRO con permiso de leer la página)
# y dice qué ganchos y qué juegos funcionan mejor. Guarda el historial en datos/medidor/.
# Solo lee: no publica, no borra, no cambia nada en TikTok ni en Facebook.
import datetime as dt, json, os, re, statistics, subprocess, sys, urllib.parse, urllib.request

# 19-dic: canales de YouTube (vistas de los Shorts, lectura pública sin llave). Los canales sin @ conocido se agregan en la variable.
CANALES_YT = [c for c in os.environ.get("CANALES_YOUTUBE", "@GTA6Secrets-r1l,@GTA6Geheimnis,@SecretosGamerOficial" + os.environ.get("CANALES_YOUTUBE_EXTRA", "")).split(",") if c]
CUENTAS_TIKTOK = [c for c in os.environ.get("CUENTAS_TIKTOK", "game.pass.ultimat64,game.pass.ultimat7").split(",") if c]
# 17-dic: las tres páginas de la fábrica (Nivel Pro, Game pass bogota, Kratox Games). Con FB_USER_TOKEN se leen todas.
PAGINAS_FB = [x for x in os.environ.get("PAGINAS_FB", "304710882726199,304882732713014,1526621357205478").split(",") if x]
TOKEN = (os.environ.get("META_TOKEN_NIVELPRO", "") or os.environ.get("FB_USER_TOKEN", "")).strip()
DATOS = os.environ.get("DATOS", "datos/medidor")
MAX_VIDEOS = int(os.environ.get("MAX_VIDEOS", "30"))
# Solo se miden reels orgánicos publicados desde esta fecha (los anteriores tuvieron publicidad pagada).
DESDE = os.environ.get("MEDIR_DESDE", "2026-12-15")
# Reels con publicidad pagada después: poner su enlace o su número (id), uno por línea, en este archivo.
PAGADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pagados.txt")
BOG = dt.timezone(dt.timedelta(hours=-5))
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
def ahora(): return dt.datetime.now(BOG)
def sello(t): return f"{DIAS[t.weekday()]} {t.day}-{MESES[t.month-1]}-{t.year}, {t.strftime('%I:%M %p').lstrip('0').lower().replace('am','am').replace('pm','pm')}"

GANCHOS = [  # (tipo, patrón) en orden; el primero que coincide gana
    ("¿Qué pasaría si…?", r"qu[eé] pasar[ií]a si"),
    ("La historia que no te han contado", r"historia que no te"),
    ("¿Recuerdas cuando…?", r"recuerdas cuando"),
    ("¿Ya encontraste…?", r"ya encontraste|ya viste|sab[ií]as que"),
    ("¿Te atreves…?", r"te atreves"),
    ("Secreto o truco escondido", r"secreto|escondid|easter egg|homenaje|truco"),
    ("Pregunta", r"^\s*¿"),
]
JUEGOS = [("GTA 6", r"gta ?(6|vi)\b"), ("Halo", r"halo|jefe maestro|master chief"), ("Forza", r"forza"),
          ("Minecraft", r"minecraft"), ("Call of Duty", r"call of duty|\bcod\b|black ops"), ("Gears", r"gears"),
          ("Fortnite", r"fortnite"), ("Fable", r"\bfable\b"), ("Starfield", r"starfield"), ("Doom", r"\bdoom\b"),
          ("Indiana Jones", r"indiana jones"), ("Hollow Knight", r"hollow knight|silksong"), ("Elden Ring", r"elden ring"),
          ("Clair Obscur", r"clair obscur|expedition 33"), ("The Witcher", r"witcher"), ("Assassin's Creed", r"assassin")]

def tipo_gancho(texto):
    t = (texto or "").strip().lower()
    for nombre, p in GANCHOS:
        if re.search(p, t): return nombre
    return "Otro"

def juego(texto):
    t = (texto or "").lower()
    for nombre, p in JUEGOS:
        if re.search(p, t): return nombre
    tags = [h for h in re.findall(r"#(\w+)", texto or "") if h.lower() not in
            {"gamer", "videojuegos", "gaming", "fyp", "parati", "foryou", "xbox", "gamepass", "viral", "terror",
             "gamepassultimate", "xboxseries", "xboxseriesx", "xboxseriess", "colombia", "geminipro", "pc", "pcgamer",
             "videojuego", "juegos", "tiktokgaming", "trucos", "secretos", "easteregg"}]
    return tags[0] if tags else "Sin juego"

# ---------- TikTok (perfil público con yt-dlp, sin cuenta ni cookies) ----------
def tiktok(cuenta):
    url = f"https://www.tiktok.com/@{cuenta}"
    p = subprocess.run(["yt-dlp", "-J", "--ignore-errors", "--playlist-end", str(MAX_VIDEOS), url],
                       capture_output=True, text=True, timeout=900)
    if p.returncode not in (0, 1) or not p.stdout.strip():
        raise RuntimeError((p.stderr or "sin respuesta")[-300:])
    j = json.loads(p.stdout)
    out = []
    for e in j.get("entries") or []:
        if not e: continue
        texto = e.get("description") or e.get("title") or ""
        out.append({"red": "TikTok", "cuenta": "@" + cuenta, "id": str(e.get("id")), "url": e.get("webpage_url") or "",
                    "fecha": dt.datetime.fromtimestamp(e.get("timestamp") or 0, BOG).isoformat(),
                    "texto": texto[:300], "vistas": e.get("view_count"), "me_gusta": e.get("like_count"),
                    "comentarios": e.get("comment_count"), "compartidos": e.get("repost_count"),
                    "guardados": e.get("save_count", e.get("collect_count")), "duracion": e.get("duration")})
    return out

# ---------- YouTube Shorts (página pública con yt-dlp, sin llave; solo vistas) ----------
def youtube_api(canal, llave):
    """23-dic: la página pública de YouTube no da vistas desde GitHub (pide comprobar que no es un robot; no se salta).
    Con una llave gratis de la API de datos de YouTube (YT_API_KEY, solo lectura pública) sí llegan."""
    def api(ruta, **q):
        q["key"] = llave
        with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/" + ruta + "?" + urllib.parse.urlencode(q), timeout=60) as r: return json.load(r)
    ch = (api("channels", part="contentDetails", forHandle=canal.lstrip("@")).get("items") or [{}])[0]
    subidas = ((ch.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
    if not subidas: raise RuntimeError("canal no encontrado en la API")
    ids = [i["contentDetails"]["videoId"] for i in api("playlistItems", part="contentDetails", playlistId=subidas, maxResults=min(MAX_VIDEOS, 50)).get("items", [])]
    out = []
    for v in (api("videos", part="snippet,statistics,contentDetails", id=",".join(ids)).get("items", []) if ids else []):
        s, sn = v.get("statistics", {}), v.get("snippet", {})
        num = lambda k: int(s[k]) if str(s.get(k, "")).isdigit() else None
        out.append({"red": "YouTube", "cuenta": canal, "id": v["id"], "url": "https://www.youtube.com/shorts/" + v["id"],
                    "fecha": dt.datetime.fromisoformat(sn.get("publishedAt", "").replace("Z", "+00:00")).astimezone(BOG).isoformat() if sn.get("publishedAt") else "",
                    "texto": (sn.get("title") or "")[:300], "vistas": num("viewCount"), "me_gusta": num("likeCount"), "comentarios": num("commentCount"),
                    "compartidos": None, "guardados": None, "duracion": None})
    return out

def youtube(canal):
    if os.environ.get("YT_API_KEY", "").strip(): return youtube_api(canal, os.environ["YT_API_KEY"].strip())
    p = subprocess.run(["yt-dlp", "-J", "--flat-playlist", "--ignore-errors", "--playlist-end", str(MAX_VIDEOS),
                        f"https://www.youtube.com/{canal}/shorts"], capture_output=True, text=True, timeout=300)
    if not p.stdout.strip(): raise RuntimeError((p.stderr or "sin respuesta")[-300:])
    out = []
    for e in (json.loads(p.stdout) or {}).get("entries") or []:
        if not e: continue
        if e.get("view_count") is None and e.get("id"):  # la lista corta a veces no trae vistas: se lee ese Short
            try:
                q = subprocess.run(["yt-dlp", "-J", "--skip-download", f"https://www.youtube.com/shorts/{e['id']}"], capture_output=True, text=True, timeout=120)
                e = {**e, **{k: v for k, v in (json.loads(q.stdout or "{}") or {}).items() if k in ("view_count", "like_count", "comment_count", "timestamp", "duration", "title")}}
            except Exception: pass  # noqa: BLE001
        texto = e.get("title") or ""
        out.append({"red": "YouTube", "cuenta": canal, "id": str(e.get("id")), "url": e.get("url") or f"https://www.youtube.com/shorts/{e.get('id')}",
                    "fecha": dt.datetime.now(BOG).isoformat() if not e.get("timestamp") else dt.datetime.fromtimestamp(e["timestamp"], BOG).isoformat(),
                    "texto": texto[:300], "vistas": e.get("view_count"), "me_gusta": e.get("like_count"), "comentarios": e.get("comment_count"),
                    "compartidos": None, "guardados": None, "duracion": e.get("duration")})
    return out

# ---------- Facebook (Graph API, solo lectura) ----------
def graph(ruta, **q):
    q = {k: v for k, v in q.items() if v is not None}
    url = f"https://graph.facebook.com/{ruta}?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=60) as r: return json.load(r)

def facebook():
    out = []
    for pid in PAGINAS_FB:
        try: out += facebook_pagina(pid)
        except Exception as e: print("No pude leer la página", pid, str(e)[:160])  # noqa: BLE001
    return out

def facebook_pagina(PAGINA_FB):
    pag = graph(PAGINA_FB, fields="access_token,name", access_token=TOKEN)
    tok = pag.get("access_token") or TOKEN
    # 23-dic: con limit=30 el medidor dejó de ver los reels nuevos desde el 20-dic. Ahora pide hasta 4 páginas de
    # resultados, ordena por fecha y se queda con los más nuevos.
    j = graph(f"{PAGINA_FB}/video_reels", fields="id,description,created_time,updated_time,permalink_url,length", limit=100, access_token=tok)
    reels = j.get("data", [])
    for _ in range(3):
        sig = (j.get("paging") or {}).get("next")
        if not sig or not sig.startswith("https://graph.facebook.com/"): break
        with urllib.request.urlopen(sig, timeout=60) as r: j = json.load(r)
        reels += j.get("data", [])
    reels.sort(key=lambda r: r.get("created_time", ""), reverse=True)
    print("Facebook", pag.get("name", PAGINA_FB), "reels leídos:", len(reels), "más nuevo:", (reels[0].get("created_time", "") if reels else "-"))
    reels = reels[:MAX_VIDEOS]
    out = []
    for r in reels:
        met = {}
        # 17-dic: una métrica por consulta; si Facebook rechaza una, las demás sí llegan
        for m in ("blue_reels_play_count", "post_impressions_unique", "post_video_likes_by_reaction_type",
                  "post_video_social_actions", "post_video_avg_time_watched", "fb_reels_total_plays"):  # aparte: si Facebook no la da, no se pierde lo demás
            try:
                for d in graph(f"{r['id']}/video_insights", access_token=tok, metric=m).get("data", []):
                    met[m] = (d.get("values") or [{}])[0].get("value")
            except Exception as e:  # noqa: BLE001
                print("Sin", m, "de", r["id"], str(e)[:100])
        if met.get("blue_reels_play_count") is None and met.get("fb_reels_total_plays") is not None: met["blue_reels_play_count"] = met["fb_reels_total_plays"]
        reac = met.get("post_video_likes_by_reaction_type") or {}
        soc = met.get("post_video_social_actions") or {}
        out.append({"red": "Facebook", "cuenta": pag.get("name", "Nivel Pro"), "id": r["id"],
                    "url": ("https://www.facebook.com" + r["permalink_url"]) if str(r.get("permalink_url", "")).startswith("/") else r.get("permalink_url", ""),
                    "fecha": r.get("created_time", ""), "texto": (r.get("description") or "")[:300],
                    "vistas": met.get("blue_reels_play_count"), "alcance": met.get("post_impressions_unique"),
                    "me_gusta": sum(reac.values()) if isinstance(reac, dict) else None,
                    "comentarios": soc.get("COMMENT") if isinstance(soc, dict) else None,
                    "compartidos": soc.get("SHARE") if isinstance(soc, dict) else None, "guardados": None,
                    "duracion": round(r["length"]) if isinstance(r.get("length"), (int, float)) else None,
                    # 17-dic: segundos promedio que la gente se queda (meta: 17 s; Facebook no paga vistas de menos de 5 s)
                    "segundos": round(met["post_video_avg_time_watched"] / 1000, 1) if isinstance(met.get("post_video_avg_time_watched"), (int, float)) else None})
    return out

def _palabras(t):
    import unicodedata
    t = unicodedata.normalize("NFD", (t or "").lower()); t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return set(w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 3)

def cargar_notas_juez():
    """Notas del juez de Gemini que guarda el flujo 'Hacer reels' en datos/juez/."""
    carpeta = os.path.join(os.path.dirname(DATOS.rstrip("/")) or ".", "juez"); out = []
    if os.path.isdir(carpeta):
        for f in os.listdir(carpeta):
            try: out.append(json.load(open(os.path.join(carpeta, f))))
            except Exception: pass  # noqa: BLE001
    return out

def nota_para(texto, notas):
    """Une la nota con el reel publicado si todas las palabras importantes del título están en la descripción."""
    d = _palabras(texto)
    for j in notas:
        p = _palabras(j.get("titulo"))
        if p and p <= d and isinstance(j.get("nota"), (int, float)): return j["nota"]
    return None

def n(x): return x if isinstance(x, (int, float)) else 0

def tabla(grupos, titulo):
    filas = []
    for nombre, vs in grupos.items():
        vistas = [n(v["vistas"]) for v in vs]
        guard = [v["guardados"] for v in vs if isinstance(v.get("guardados"), (int, float))]
        inter = sum(n(v["me_gusta"]) + n(v["comentarios"]) + n(v["compartidos"]) + n(v.get("guardados")) for v in vs)
        filas.append((statistics.median(vistas), nombre, len(vs), sum(guard) if guard else None,
                      (100 * inter / sum(vistas)) if sum(vistas) else 0))
    filas.sort(reverse=True)
    md = [f"### {titulo}", "", "| | Reels | Vistas (mediana) | Guardados | Interacción |", "|---|---|---|---|---|"]
    md += [f"| {nom} | {c} | {int(med):,} | {g if g is not None else '–'} | {i:.1f} % |".replace(",", ".") for med, nom, c, g, i in filas]
    return md, filas

def main():
    os.makedirs(DATOS, exist_ok=True)
    t = ahora(); avisos, videos = [], []
    for c in CUENTAS_TIKTOK:
        try: videos += tiktok(c)
        except Exception as e: avisos.append(f"No pude leer TikTok @{c}: {str(e)[:160]}")  # noqa: BLE001
    for c in CANALES_YT:
        try: videos += youtube(c)
        except Exception as e: avisos.append(f"No pude leer YouTube {c}: {str(e)[:160]}")  # noqa: BLE001
    if TOKEN:
        try: videos += facebook()
        except Exception as e: avisos.append(f"No pude leer la página de Facebook: {str(e)[:160]}")  # noqa: BLE001
    else:
        avisos.append("Facebook sin leer: falta META_TOKEN_NIVELPRO o FB_USER_TOKEN.")

    pagados = {l.strip() for l in open(PAGADOS, encoding="utf-8") if l.strip() and not l.startswith("#")} if os.path.exists(PAGADOS) else set()
    antes = len(videos)
    videos = [v for v in videos if (v.get("fecha") or "")[:10] >= DESDE
              and v.get("id") not in pagados and v.get("url") not in pagados]
    if antes - len(videos):
        avisos.append(f"No cuento {antes - len(videos)} reels: publicados antes del {DESDE} o con publicidad pagada (solo mido orgánicos).")
    exps = experimentos_hechos()
    for v in videos:
        v["experimento"] = exps.get(_clave_texto(v.get("texto", ""))); v["voz"] = _VOZ.get(_clave_texto(v.get("texto", "")), "?")
    notas = cargar_notas_juez()
    for v in videos:
        v["gancho"] = tipo_gancho(v["texto"].split("\n")[0]); v["juego"] = juego(v["texto"])
        v["nota_juez"] = nota_para(v["texto"], notas)
    # historial: una línea por día por video
    hist = os.path.join(DATOS, "historial.jsonl")
    with open(hist, "a", encoding="utf-8") as f:
        for v in videos: f.write(json.dumps({"dia": t.date().isoformat(), **v}, ensure_ascii=False) + "\n")
    json.dump(videos, open(os.path.join(DATOS, "ultimo.json"), "w"), ensure_ascii=False, indent=1)
    # 19-dic (idea del dueño): reels con "Meta: N me gusta". Si llegan, se anota y la fábrica hace el truco prometido.
    mf = os.path.join(DATOS, "metas.json"); M = json.load(open(mf)) if os.path.exists(mf) else {}
    for v in videos:
        m = re.search(r"Meta: (\d+) me gusta", v.get("texto", ""))
        if m and n(v.get("me_gusta")) >= int(m.group(1)) and v["id"] not in M:
            M[v["id"]] = {"meta": int(m.group(1)), "fecha": t.isoformat(), "url": v.get("url", ""), "cuenta": v.get("cuenta", "")}
            msg = f"Un reel de {v.get('cuenta', '')} llegó a la meta de {m.group(1)} me gusta. La fábrica arma el truco prometido en la próxima tanda."
            avisos.append(msg)
            if os.environ.get("NTFY_TEMA"):
                try: urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + os.environ["NTFY_TEMA"], msg.encode(), {"Title": "Meta cumplida", "Tags": "dart"}), timeout=20)
                except Exception: pass  # noqa: BLE001
    json.dump(M, open(mf, "w"), ensure_ascii=False, indent=1)
    try: ordenar_ia(videos)
    except Exception as e: print("No pude ordenar las IA:", str(e)[:100])  # noqa: BLE001

    md = [f"# Medidor de reels – {sello(t)} (Bogotá)", ""]
    md += [f"- ⚠️ {a}" for a in avisos] + ([""] if avisos else [])
    con = [v for v in videos if isinstance(v.get("vistas"), (int, float))]
    if not con:
        md.append("Todavía no hay reels con vistas para medir.")
    else:
        med = statistics.median(n(v["vistas"]) for v in con)
        ganadores = sorted([v for v in con if n(v["vistas"]) >= 2 * med and n(v["vistas"]) >= 300], key=lambda v: -n(v["vistas"]))
        g_md, g_f = tabla({k: [v for v in con if v["gancho"] == k] for k in {v["gancho"] for v in con}}, "Por tipo de gancho")
        j_md, j_f = tabla({k: [v for v in con if v["juego"] == k] for k in {v["juego"] for v in con}}, "Por juego")
        sin_guardados = all(v.get("guardados") is None for v in con)
        md += ["## Qué hacer más", ""]
        if g_f: md.append(f"- **Gancho que más vistas trae:** {g_f[0][1]} ({int(g_f[0][0]):,} vistas de mediana).".replace(",", "."))
        if j_f: md.append(f"- **Juego que más vistas trae:** {j_f[0][1]} ({int(j_f[0][0]):,} vistas de mediana).".replace(",", "."))
        if len(g_f) > 1 and g_f[-1][2] >= 2: md.append(f"- **Gancho más flojo:** {g_f[-1][1]}. Úsalo menos.")
        if sin_guardados: md.append("- Los guardados no salen en los datos públicos; uso me gusta, comentarios y compartidos.")
        def franja(v):
            try: h = dt.datetime.fromisoformat(v["fecha"].replace("Z", "+00:00").replace("+0000", "+00:00")).astimezone(BOG).hour
            except Exception: return "Sin hora"  # noqa: BLE001
            return "Madrugada (0–6)" if h < 6 else "Mañana (6–12)" if h < 12 else "Tarde (12–18)" if h < 18 else "Noche (18–24)"
        def dia(v):
            try: return DIAS[dt.datetime.fromisoformat(v["fecha"].replace("Z", "+00:00").replace("+0000", "+00:00")).astimezone(BOG).weekday()]
            except Exception: return "?"  # noqa: BLE001
        h_md, h_f = tabla({k: [v for v in con if franja(v) == k] for k in {franja(v) for v in con}}, "Por hora de publicación (Bogotá)")
        d_md, _ = tabla({k: [v for v in con if dia(v) == k] for k in {dia(v) for v in con}}, "Por día de publicación")
        if h_f: md.append(f"- **Mejor hora para publicar:** {h_f[0][1]} ({int(h_f[0][0]):,} vistas de mediana).".replace(",", "."))
        md += ["", *g_md, "", *j_md, "", *h_md, "", *d_md, "", "## Reels que van ganando (el doble de la mediana o más)", ""]
        md += [f"- [{v['texto'][:70]}]({v['url']}) – {v['red']} {v['cuenta']}: {int(n(v['vistas'])):,} vistas".replace(",", ".")
               for v in ganadores[:8]] or ["- Ninguno todavía."]
        conn = [v for v in con if v.get("nota_juez") is not None]
        if len(conn) >= 4:
            altos = [n(v["vistas"]) for v in conn if v["nota_juez"] >= 7]; bajos = [n(v["vistas"]) for v in conn if v["nota_juez"] < 7]
            if altos and bajos:
                md += ["", f"**Notas del juez (Gemini) contra vistas:** los reels con nota 7 o más tienen {int(statistics.median(altos)):,} vistas de mediana; "
                       f"los de menos de 7, {int(statistics.median(bajos)):,}. Dato de Gemini sin revisar por Claude.".replace(",", ".")]
        md += ["", "## Todos los reels medidos", "", "| Red | Reel | Gancho | Juego | Vistas | Me gusta | Guardados | Nota juez |", "|---|---|---|---|---|---|---|---|"]
        for v in sorted(con, key=lambda v: -n(v["vistas"]))[:40]:
            md.append(f"| {v['red']} | [{v['texto'][:45].replace('|', ' ')}]({v['url']}) | {v['gancho']} | {v['juego']} | "
                      f"{int(n(v['vistas']))} | {int(n(v['me_gusta']))} | {v['guardados'] if v.get('guardados') is not None else '–'} | {v.get('nota_juez') if v.get('nota_juez') is not None else '–'} |")
        # ¿hay un ganador nuevo desde la última vez? (para avisar solo cuando importa)
        vistos = set(json.load(open(os.path.join(DATOS, "ganadores.json")))) if os.path.exists(os.path.join(DATOS, "ganadores.json")) else set()
        nuevos = [v for v in ganadores if v["id"] not in vistos]
        json.dump(sorted(vistos | {v["id"] for v in ganadores}), open(os.path.join(DATOS, "ganadores.json"), "w"))
        open(os.path.join(DATOS, "hay_novedad.txt"), "w").write("si" if nuevos else "no")
    open(os.path.join(DATOS, "ultimo.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    aprender(con if videos else [], t)


def _clave_texto(t):
    t = re.sub(r"#\S+|[^\w\s]", "", (t or "").lower())
    return " ".join(t.split())[:40]


def experimentos_hechos():
    """Qué reels fueron experimentos: se reconocen por el texto de publicación guardado en reels/hechos/."""
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = {}
    import glob
    for f in glob.glob(os.path.join(raiz, "reels", "hechos", "*.json")):
        try: C = json.load(open(f, encoding="utf-8"))
        except Exception: continue  # noqa: BLE001
        k = _clave_texto(C.get("publicacion", ""))
        if k: out[k] = C.get("experimento") or "normal"; _VOZ[k] = C.get("voz", "dalia"); _IA[k] = (C.get("ia") or "guardado").split(":")[0]
        _IA_CLAVE[C.get("clave", "")] = (C.get("ia") or "guardado").split(":")[0]
    return out

_VOZ = {}  # narrador de cada reel (lo llena experimentos_hechos)
_IA, _IA_CLAVE = {}, {}  # 19-dic: qué IA escribió cada guion

ORDEN_BASE = ["gemini_flash", "openrouter", "glm", "gemini_lite", "gemma", "sambanova"]
def ordenar_ia(videos):
    """19-dic (pedido del dueño): la fábrica aprende qué IA escribe mejor. Por cada IA: % de reels que pasan la revisión
    automática y mediana de puntaje (vistas, guardados, compartidos). Con 5 reels medidos o más, una IA puede adelantarse;
    sin datos se respeta el orden por calidad. Resultado: medidor/ia_orden.json, que la fábrica lee antes de escribir."""
    rev = {}
    try:
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "videos"], check=True, capture_output=True, timeout=60)
        A = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:aprobados.json"], capture_output=True, text=True, check=True).stdout)
        malos = set(A.get("no_pasaron", {}))
        for k in set(A.get("avisados", {})) | malos:
            ia = _IA_CLAVE.get(k)
            if ia: r = rev.setdefault(ia, [0, 0]); r[0] += k not in malos; r[1] += 1
    except Exception as e: print("Sin revisiones para comparar IA:", str(e)[:80])  # noqa: BLE001
    pts = {}
    for v in videos:
        ia = _IA.get(_clave_texto(v.get("texto", "")))
        if ia and isinstance(v.get("vistas"), (int, float)): pts.setdefault(ia, []).append(puntaje(v))
    datos = {ia: {"reels_medidos": len(pts.get(ia, [])), "puntaje": round(statistics.median(pts[ia])) if pts.get(ia) else None,
                  "pasan_revision": (f"{rev[ia][0]}/{rev[ia][1]}" if ia in rev else None)} for ia in set(pts) | set(rev)}
    def nota(ia):
        d = datos.get(ia) or {}
        if (d.get("reels_medidos") or 0) < 5: return None
        tasa = rev[ia][0] / rev[ia][1] if ia in rev and rev[ia][1] else 1
        return d["puntaje"] * tasa
    con = sorted([x for x in ORDEN_BASE if nota(x) is not None], key=lambda x: -nota(x))
    orden, it = [], iter(con)
    for x in ORDEN_BASE: orden.append(next(it) if nota(x) is not None else x)  # los que tienen datos se reordenan entre sí
    json.dump({"orden": orden, "datos": datos, "fecha": ahora().isoformat()}, open(os.path.join(DATOS, "ia_orden.json"), "w"), ensure_ascii=False, indent=1)
    print("Orden de IA:", " > ".join(orden), "|", datos)


def puntaje(v):
    """Vistas + guardados y compartidos (valen más: muestran que el reel sirvió)."""
    # 17-dic: la retención pesa: cada segundo promedio arriba de 5 multiplica (Facebook paga por tiempo visto)
    ret = 1 + max(0, min(n(v.get("segundos")), 30) - 5) / 5
    return (n(v["vistas"]) + 30 * n(v.get("guardados")) + 20 * n(v.get("compartidos")) + 5 * n(v.get("comentarios"))) * ret


def aprender(con, t):
    """Escribe lo_que_funciona.md: lo lee el piloto automático antes de que Gemini escriba cada guion.
    Solo trae datos medidos (lo calcula este código, no Gemini)."""
    ruta = os.path.join(DATOS, "lo_que_funciona.md")
    if len(con) < 5:
        open(ruta, "w", encoding="utf-8").write(f"# Lo que funciona ({sello(t)})\n\nTodavía hay pocos reels medidos ({len(con)}).\n"); return
    con = sorted(con, key=puntaje, reverse=True)
    def frase(v):
        t = re.sub(r"#\S+", "", v["texto"]).strip().splitlines()
        return (t[0][:90] if t and t[0].strip() else f"(solo hashtags) {v.get('url', '')}")
    top = con[:max(3, len(con) // 4)]
    def mejores(clave, minimo=2):
        g = {}
        for v in con: g.setdefault(v[clave], []).append(puntaje(v))
        f = sorted(((statistics.median(x), k, len(x)) for k, x in g.items() if len(x) >= minimo and k not in ("Otro", "Sin juego", "?")), reverse=True)
        return f
    gan, jue = mejores("gancho"), mejores("juego")
    L = [f"# Lo que funciona en nuestros reels – medido el {sello(t)} (Bogotá)", "",
         f"Datos de {len(con)} reels publicados (TikTok{' y Facebook' if any(v['red'] != 'TikTok' for v in con) else ''}). "
         "Puntaje = vistas + guardados y compartidos (pesan más).", ""]
    if gan: L.append("- Ganchos que mejor funcionan: " + "; ".join(f"{k} ({c} reels)" for _, k, c in gan[:2]) + ".")
    if len(gan) > 2: L.append(f"- Gancho que menos funciona: {gan[-1][1]}. Úsalo poco.")
    if jue: L.append("- Juegos que mejor funcionan: " + ", ".join(k for _, k, _ in jue[:3]) + ".")
    dur_top = [n(v.get("duracion")) for v in top if v.get("duracion")]
    dur_resto = [n(v.get("duracion")) for v in con[len(top):] if v.get("duracion")]
    if dur_top and dur_resto:
        L.append(f"- Duración: los mejores duran unos {int(statistics.median(dur_top))} s; el resto, {int(statistics.median(dur_resto))} s.")
    gp = sorted(con, key=lambda v: -n(v.get("guardados")))[:3]
    if any(n(v.get("guardados")) for v in gp):
        L.append("- Los más guardados: " + " | ".join(f"{frase(v)} ({int(n(v['guardados']))} guardados)" for v in gp if n(v.get("guardados"))) + ".")
    L += ["", "Primeras frases de los reels que mejor van (para inspirarse en el estilo, no para copiarlas):"]
    L += [f"- {frase(v)} – {int(n(v['vistas'])):,} vistas · {int(n(v.get('duracion')))} s".replace(",", ".") for v in top[:5]]
    if sum(1 for v in con if v["gancho"] not in ("Otro", "?")) < 3:
        L += ["", "Nota: casi todos los reels viejos solo tienen hashtags en la descripción, así que todavía no se puede medir qué gancho funciona. "
              "Los reels nuevos traen la primera frase en la publicación y se medirán solos."]
    # Experimentos (regla: si algo no funciona o funciona poco, intentar cosas nuevas siempre)
    normales = [puntaje(v) for v in con if v.get("experimento") in (None, "normal")]
    base = statistics.median(normales) if normales else 0
    buenos, malos = [], []
    grupos = {}
    for v in con:
        if v.get("experimento") not in (None, "normal"): grupos.setdefault(v["experimento"], []).append(puntaje(v))
    if grupos and base:
        L += ["", "Experimentos (1 de cada 5 reels prueba algo nuevo):"]
        for k, x in sorted(grupos.items()):
            r = statistics.median(x) / base
            veredicto = "funcionó mejor, repetirlo" if r >= 1.2 else "no funcionó, dejarlo" if r < 0.6 and len(x) >= 2 else "igual que lo normal, seguir probando"
            (buenos if r >= 1.2 else malos if r < 0.6 and len(x) >= 2 else []).append(k)
            L.append(f"- {k}: {len(x)} reels, {r:.1f} veces lo normal → {veredicto}.")
    # 17-dic: prueba de narradores (Dalia de México contra voces de Colombia)
    voces = {}
    for v in con:
        if v.get("voz") not in (None, "?"): voces.setdefault(v["voz"], []).append(puntaje(v))
    if len(voces) > 1:
        L += ["", "Narradores (mediana del puntaje por reel):"] + [f"- {k}: {len(x)} reels, {statistics.median(x):.0f}" for k, x in
                                                                 sorted(voces.items(), key=lambda kv: -statistics.median(kv[1]))]
    open(ruta, "w", encoding="utf-8").write("\n".join(L) + "\n")
    json.dump({"voces": {k: round(statistics.median(x)) for k, x in voces.items()},"juegos": [k for _, k, _ in jue[:3]], "ganchos": [k for _, k, _ in gan[:2]],
               "experimentos_buenos": buenos, "experimentos_malos": malos},
              open(os.path.join(DATOS, "lo_que_funciona.json"), "w"), ensure_ascii=False)

if __name__ == "__main__":
    main()
