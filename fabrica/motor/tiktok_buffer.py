# Aparato TikTok: manda a TikTok, con Buffer (plan gratis), los reels que el dueño YA aprobó y que ya salieron en Facebook.
# No publica nada que no tenga su "Aprobar". Lo corre GitHub (gratis), sin Claude.
# Uso:  python3 motor/tiktok_buffer.py <carpeta de la rama videos> probar|publicar
#   iniciar  -> al encender: anota lo ya publicado como viejo, no manda nada.
#   probar   -> solo lee: lista los canales de TikTok conectados en Buffer y las opciones del API. No sube ni publica nada.
#   publicar -> sube a Buffer cada reel aprobado y publicado en Facebook que aún no fue a TikTok, y Buffer lo publica.
# Secreto: BUFFER_API_KEY (Buffer > Settings > API). Nunca se imprime.
# Marca "generado con IA" en TikTok por defecto (voz sintética; pedido del dueño 17-dic). TIKTOK_IA=no la quita.
# Variables (opcionales): TIKTOK_DESTINOS="nivelpro:game.pass.ultimat64,gamepassbogota:game.pass.ultimat7"
#   TIKTOK_POR_CORRIDA=1 (cuántos reels por canal en cada corrida)

def t8(t):
    import base64
    return "=?UTF-8?B?" + base64.b64encode(str(t).encode()).decode() + "?="  # 19-dic: sin esto las tildes salían rotas en el celular
import base64, json, os, sys, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guardar_video import traer
try:  # 22-dic: reels retenidos por parecerse a otros (temas/retenidos.json)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import parecidos; RETENIDOS = parecidos.retenidos()
except Exception: RETENIDOS = set()  # noqa: BLE001

V = sys.argv[1]; MODO = sys.argv[2] if len(sys.argv) > 2 else "probar"
KEY = os.environ.get("BUFFER_API_KEY", "")
LLAVES = [KEY, os.environ.get("BUFFER_API_KEY_2", ""), os.environ.get("BUFFER_API_KEY_3", "")]  # 1: TikToks + GTA 6 Secrets; 2: español, árabe, alemán; 3: Secretos Gamer

def usar(n):
    """Cambia a la cuenta de Buffer número n (0 = la de siempre, 1 = BUFFER_API_KEY_2)."""
    global KEY
    KEY = LLAVES[n]
TEMA = os.environ.get("NTFY_TEMA", "")
API = "https://api.buffer.com"; SUBIDAS = "https://uploads.buffer.com/uploads"
REG = os.path.join(V, "tiktok.json")
# 20-dic (el dueño: "el máximo posible en todos los canales y páginas"): TikTok es otra compañía, así que puede llevar los
# reels de cualquier página de Meta; cada cuenta de TikTok recibe un grupo DISTINTO de páginas (nunca el mismo reel).
DEST = dict(p.split(":", 1) for p in os.environ.get("TIKTOK_DESTINOS", "nivelpro:game.pass.ultimat64,gpultimate:game.pass.ultimat64,kratox:game.pass.ultimat64,"
            "gamepassbogota:game.pass.ultimat7,nexseller:game.pass.ultimat7,mitienda:game.pass.ultimat7").split(",") if ":" in p)
TT_HORAS = {"game.pass.ultimat64": "10:00,13:30,18:00,21:30", "game.pass.ultimat7": "11:00,15:00,19:00,22:30"}  # 4 al día, horas distintas
POR = int(os.environ.get("TIKTOK_POR_CORRIDA", "4") or 4)

def avisar(t, x):
    if TEMA: urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{TEMA}", x.encode(), {"Title": t8(t)}), timeout=30)

def gql(q, var=None):
    req = urllib.request.Request(API, json.dumps({"query": q, "variables": var or {}}).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    try: r = json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e: raise SystemExit(f"Buffer respondió {e.code}: {e.read().decode()[:400]}")
    if r.get("errors"): raise SystemExit("Buffer: " + json.dumps(r["errors"])[:600])
    return r["data"]

def organizacion():
    return gql("{ account { organizations { id } } }")["account"]["organizations"][0]["id"]

def canales(org):
    c = gql("query($i: ChannelsInput!){ channels(input:$i){ id name displayName service } }", {"i": {"organizationId": org}})["channels"]
    return [x for x in c if str(x.get("service", "")).lower() == "tiktok"]

def subir(org, ruta):  # tus: crea y sube en una sola petición (los reels pesan menos de 100 MB)
    datos = open(ruta, "rb").read()
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in (("filename", os.path.basename(ruta)), ("organizationId", org)))
    req = urllib.request.Request(SUBIDAS, datos, {"Authorization": "Bearer " + KEY, "Tus-Resumable": "1.0.0", "Upload-Length": str(len(datos)),
                                 "Upload-Metadata": meta, "Content-Type": "application/offset+octet-stream"}, method="POST")
    try: r = urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as e: raise SystemExit(f"Buffer no recibió el video ({e.code}): {e.read().decode()[:300]}")
    cuerpo = r.read().decode() or "{}"
    a = json.loads(cuerpo); a = a.get("asset", a)
    if not a.get("id"): raise SystemExit("Buffer no devolvió el id del video: " + cuerpo[:300])
    espera = 5
    while a.get("status") not in (None, "ready") and espera <= 60:
        time.sleep(espera); espera *= 2
        try: a = gql("query($i: AssetsInput!){ assets(input:$i){ id status } }", {"i": {"ids": [a["id"]]}})["assets"][0]
        except SystemExit as e: print("No pude revisar el estado del video:", e); break
    return a["id"]

YT_CANAL = "6b256cc7b77058c0401345af"  # YouTube "GTA 6 Secrets" en Buffer (18-dic): SOLO reels en inglés (página gta6secrets)
# 19-dic: las rutas de YouTube por idioma están encendidas; para apagar una, variable YOUTUBE_APAGADAS (p. ej. "yt_gta6ar")

YT_ES_ACTIVO = os.environ.get("YOUTUBE_ES_ACTIVO") != "no"  # canal YouTube en español: ENCENDIDO 18-dic 12:56 pm (su "que se empiecen a publicar. Automático"); variable YOUTUBE_ES_ACTIVO=no lo apaga

YT_ES_NOMBRE = os.environ.get("YOUTUBE_ES_NOMBRE") or "Secretos de GTA 6"  # nombre exacto del canal en español (2ª cuenta)

def canal_yt_es():
    """Canal de YouTube en español de la 2ª cuenta de Buffer, por nombre exacto. Deja activa la 2ª cuenta."""
    if not LLAVES[1]: return None, None
    usar(1); org = organizacion()
    for c in gql("query($i: ChannelsInput!){ channels(input:$i){ id name displayName service } }", {"i": {"organizationId": org}})["channels"]:
        if str(c.get("service")).lower() == "youtube" and YT_ES_NOMBRE.strip().lower() in (str(c.get("displayName") or "").strip().lower(), str(c.get("name") or "").strip().lower()):
            return org, c["id"]
    return org, None

def publicar_yt(asset, texto, titulo, canal=None, cuando=None):
    """cuando = segundos (UTC) para programarlo en Buffer a esa hora; None = ya."""
    q = """mutation($i: CreatePostInput!){ createPost(input:$i){ ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
    hora = {"mode": "customScheduled", "dueAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(cuando))} if cuando else {"mode": "shareNow"}
    r = gql(q, {"i": {"channelId": canal or YT_CANAL, "text": texto[:4900], **hora, "schedulingType": "automatic",
                      "needsApproval": False, "assets": [{"video": {"id": asset, "metadata": {"thumbnailOffset": 1500}}}],
                      "metadata": {"youtube": {"title": titulo[:95], "categoryId": "20", "privacy": "public", "madeForKids": False,
                                               "notifySubscribers": True, "embeddable": True, "license": "youtube", "isAiGenerated": True}}}})["createPost"]
    if r.get("message"): raise SystemExit("Buffer no creó la publicación en YouTube: " + r["message"])
    return r["post"]["id"]

def publicar_en(canal, asset, texto, cuando=None):
    q = """mutation($i: CreatePostInput!){ createPost(input:$i){ ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
    hora = {"mode": "customScheduled", "dueAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(cuando))} if cuando else {"mode": "shareNow"}
    r = gql(q, {"i": {"channelId": canal, "text": texto[:2200], **hora, "schedulingType": "automatic",
                      "needsApproval": False, "assets": [{"video": {"id": asset, "metadata": {"thumbnailOffset": 1500}}}],
                      # contenido comercial de su propio negocio (venden Game Pass por WhatsApp): TikTok pide marcarlo como "Tu marca"
                      "metadata": {"tiktok": {"title": texto.split("\n")[0][:90], "isBrandOrganic": True, "isBrandedContent": False,
                                              "isAiGenerated": (os.environ.get("TIKTOK_IA") or "si") == "si"}}}})["createPost"]
    if r.get("message"): raise SystemExit("Buffer no creó la publicación: " + r["message"])
    return r["post"]["id"]

def tipo(n):
    try:
        t = gql('{ __type(name:"%s"){ kind enumValues{ name } inputFields{ name type{ name kind ofType{ name } } } fields{ name type{ name kind ofType{ name } } } } }' % n)["__type"]
    except SystemExit as e: print("No pude leer", n, e); return None
    if not t: print(n, "no existe"); return None
    if t.get("enumValues"): print(n, "=", [e["name"] for e in t["enumValues"]])
    for k in ("inputFields", "fields"):
        if t.get(k): print(n, k, [f["name"] + ":" + str(f["type"].get("name") or (f["type"].get("ofType") or {}).get("name")) for f in t[k]])
    return t

def probar():
    if not KEY: print("Falta el secreto BUFFER_API_KEY."); avisar("TikTok: falta la clave de Buffer", "Guarda BUFFER_API_KEY en los secretos de fabrica-reels."); return
    org = organizacion(); tt = canales(org)
    for n in ("ShareMode", "SchedulingType", "VideoAssetInput", "VideoMetadataInput", "TikTokPostMetadataInput", "TiktokPostType", "PostType", "OrganizationLimits"):
        tipo(n)
    recordatorio = {}
    try:  # ¿Buffer publica solo o manda recordatorio? (TiktokMetadata.defaultToReminders)
        for c in gql("query($i: ChannelsInput!){ channels(input:$i){ id name service metadata { ... on TiktokMetadata { defaultToReminders } } } }", {"i": {"organizationId": org}})["channels"]:
            if str(c.get("service", "")).lower() == "tiktok": recordatorio[c["name"]] = (c.get("metadata") or {}).get("defaultToReminders")
        print("TikTok con recordatorio por defecto:", recordatorio)
    except SystemExit as e: print("No pude leer si usa recordatorios:", e)
    nombres = [f"{c.get('displayName') or c['name']} ({c['name']})" for c in tt]
    print("Canales TikTok en Buffer:", nombres)
    falta = [u for u in DEST.values() if not any(u.lower() in (c["name"] + " " + str(c.get("displayName"))).lower() for c in tt)]
    modo = "; ".join(f"{k}: {'solo recordatorio' if v else 'publica solo' if v is False else 'sin dato'}" for k, v in recordatorio.items())
    avisar("TikTok por Buffer: prueba", "Buffer ve estos TikTok: " + (", ".join(nombres) or "ninguno") + (". No encuentro: " + ", ".join(falta) if falta else ".") + (" " + modo + "." if modo else "") + " No se publicó nada.")

def publicar():
    if not KEY: print("Falta BUFFER_API_KEY: no se manda nada a TikTok."); return
    E = json.load(open(os.path.join(V, "aprobados.json"))) if os.path.exists(os.path.join(V, "aprobados.json")) else {"publicados": {}}
    if not os.path.exists(REG) or MODO == "iniciar":  # al encender: lo ya publicado antes del aparato no se manda
        R0 = json.load(open(REG)) if os.path.exists(REG) else {}
        for k in E.get("publicados", {}):
            if "@" not in k and k not in R0: R0[k] = {"viejo": True}
        json.dump(R0, open(REG, "w"), indent=1)
        print("Anoté lo ya publicado como viejo (no va a TikTok):", len(R0)); return
    R = json.load(open(REG))
    org = organizacion(); tt = canales(org)
    hechos = {}
    futuro = {p[0] for p in E.get("programados", []) if len(p) > 3 and p[3] > time.time() - 3 * 3600}  # 20-dic: TikTok y YouTube salen mínimo 3 h después de Facebook (horarios distintos)  # 18-dic: programado en FB para más adelante → TikTok espera a esa hora
    for k in E.get("publicados", {}):  # solo lo que él aprobó y ya salió en Facebook (sin copias "@pagina")
        base, _, esp = k.partition("@")
        if k.startswith("prueba") or k in R or k in futuro or base in RETENIDOS: continue  # 22-dic: los parecidos no salen más
        try:  # 23-dic: arranque oscuro = portada negra: no va a TikTok
            if parecidos.bloqueo_publicar(base): continue
        except NameError: pass
        if esp: continue  # 20-dic: cada cuenta de TikTok recibe los reels propios de su página, nunca la copia de otra
        f = os.path.join(V, base + "_pagina.txt"); pag = esp or (open(f).read().strip() if os.path.exists(f) else "nivelpro")
        usuario = DEST.get(pag)
        if not usuario or hechos.get(usuario, 0) >= POR: continue
        libres = huecos_yt(R, "tt_" + usuario)
        if not libres: continue
        canal = next((c for c in tt if usuario.lower() in (c["name"] + " " + str(c.get("displayName"))).lower()), None)
        if not canal: print("Buffer no tiene conectado", usuario, "- queda esperando:", k); continue
        ft = os.path.join(V, base + "_publicacion.txt"); texto = open(ft).read().strip() if os.path.exists(ft) else ""
        from llamado import con_llamado; texto = con_llamado(texto, base, pag)  # pregunta + seguir (17-dic)
        try:
            from variante import variante, texto_distinto  # 19-dic: la copia en la segunda cuenta va distinta
            archivo = traer(V, base)
            if esp: archivo, texto = variante(archivo, usuario), texto_distinto(texto, usuario)
            hora_tt = libres[0]
            pid = publicar_en(canal["id"], subir(org, archivo), texto, hora_tt)
        except SystemExit as e:
            print("No salió en TikTok", usuario, k, e); avisar("TikTok: no salió " + k, str(e)[:300]); continue
        R[k] = {"tiktok": usuario, "buffer": pid, "cuando": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
        R["_tt_" + k + "#tt_" + usuario] = {"hora": hora_tt}  # para no repetir esa hora en esa cuenta
        hechos[usuario] = hechos.get(usuario, 0) + 1
        print("ENVIADO A TIKTOK", k, "@" + usuario); avisar("Enviado a TikTok @" + usuario, f"El reel {k} se mandó a TikTok @{usuario} por Buffer.")
        json.dump(R, open(REG, "w"), indent=1)
    if not hechos: print("Nada nuevo para TikTok.")
    rutas_yt(E, R, futuro)

IDIOMAS_YT = {"gta6secrets": (0, "GTA 6 Secrets"), "gta6de": (1, "GTA 6 Geheimnisse"), "gta6ar": (1, "أسرار GTA 6")}
APAGADAS = {x.strip() for x in os.environ.get("YOUTUBE_APAGADAS", "").split(",") if x.strip()}  # p. ej. "yt_gamer,yt_gta6ar"

# 20-dic (pedido del dueño: "Quisiera al menos 4 diarias en YouTube en diferentes horarios y diferentes videos"):
# cada canal recibe hasta 4 Shorts distintos al día, programados en Buffer a estas horas de Colombia.
# 20-dic: Buffer gratis deja 1 Short al día por canal (planes pagos: 15). Cada canal sale a SU hora (horas distintas entre
# canales). Cuando un canal tenga más cuentas de Buffer o la API propia aprobada, se suben las horas en YT_HORAS_<canal>.
YT_HORAS_DEF = {"yt_gamer": "16:30", "yt_es": "12:00", "yt_gta6secrets": "20:30", "yt_gta6de": "8:30", "yt_gta6ar": "11:00"}

def horas_de(clave):
    if clave.startswith("tt_"): return [x.strip() for x in TT_HORAS.get(clave[3:], "13:00,20:30").split(",")]
    h = os.environ.get("YT_HORAS_" + clave.upper()) or YT_HORAS_DEF.get(clave, "12:00")
    return [x.strip() for x in h.split(",") if x.strip()]

def huecos_yt(R, clave):
    """Horas libres de este canal en las próximas 24 h (no repite una hora ya programada)."""
    YT_HORAS = horas_de(clave)
    ahora = time.time(); tomadas = {round(v.get("hora", 0) / 600) for k, v in R.items() if k.endswith("#" + clave) and isinstance(v, dict)}
    libres = []
    for dia in (0, 1):
        base = time.gmtime(ahora - 5 * 3600 + dia * 86400)  # fecha en Colombia
        for h in YT_HORAS:
            hh, mm = map(int, h.split(":"))
            t = time.mktime((base.tm_year, base.tm_mon, base.tm_mday, hh, mm, 0, 0, 0, 0)) - time.timezone + 5 * 3600  # hora Colombia -> UTC
            if ahora + 1200 < t < ahora + 86400 and round(t / 600) not in tomadas: libres.append(t)
    return sorted(libres)

def rutas_yt(E, R, futuro):
    """19-dic: un Short por canal y por corrida. Cada canal recibe solo lo suyo:
    Secretos de GTA 6 = trucos de GTA 6 en español; Secretos Gamer = todos los juegos en español;
    GTA 6 Secrets / Geheimnisse / árabe = solo los reels hechos en ese idioma (página del reel)."""
    if os.environ.get("YOUTUBE_POR_BUFFER") != "si":  # 1-ene: el plan gratis de Buffer ya no publica solo en YouTube; va por la subida directa (youtube-largos.yml)
        print("YouTube por Buffer apagado: los Shorts van por la subida directa."); return
    publ = E.get("publicados", {})
    def pag(k):
        f = os.path.join(V, k + "_pagina.txt"); return open(f).read().strip() if os.path.exists(f) else "nivelpro"
    gta6 = lambda k: k.startswith("gta6_") or k.startswith("truco_grand_theft_auto_vi")
    rutas = [("yt_es", 1, YT_ES_NOMBRE, lambda k: gta6(k) and pag(k) not in IDIOMAS_YT),
             ("yt_gamer", 2, None, lambda k: not k.startswith("errocode_") and pag(k) not in IDIOMAS_YT and pag(k) != "gta6es")]
    rutas += [("yt_" + p, n, nombre, (lambda k, p=p: pag(k) == p)) for p, (n, nombre) in IDIOMAS_YT.items()]
    for clave, n, nombre, filtro in rutas:
        if clave in APAGADAS or (clave == "yt_es" and not YT_ES_ACTIVO): continue
        if not LLAVES[n]: print("Falta la llave", n + 1, "de Buffer para", nombre or clave); continue
        usar(n)
        try:
            org = organizacion()
            ch = gql("query($i: ChannelsInput!){ channels(input:$i){ id name displayName service } }", {"i": {"organizationId": org}})["channels"]
        except SystemExit as e: print("Buffer", n + 1, "no respondió:", e); continue
        canal = next((c["id"] for c in ch if str(c.get("service")).lower() == "youtube" and (nombre is None or nombre.strip().lower() in
                      (str(c.get("displayName") or "").strip().lower(), str(c.get("name") or "").strip().lower()))), None)
        if not canal: print("No encontré el canal", nombre or "de YouTube", "en la cuenta", n + 1, "de Buffer"); continue
        libres = huecos_yt(R, clave); print("YouTube", nombre or "Secretos Gamer", "horas libres:", [time.strftime("%d %H:%M", time.gmtime(t - 5 * 3600)) for t in libres])
        for k in reversed(list(publ)):  # lo más nuevo primero
            if not libres: break
            try:  # 30-dic: el mismo guion rehecho (_yt, _yt2, _v3) no sale dos veces en el canal
                if (parecidos.base_de(k), parecidos.grupo_de(clave)) in parecidos.salidos(R): continue
            except NameError: pass
            if "@" in k or k.startswith("prueba") or (k + "#" + clave) in R or k in futuro or R.get(k, {}).get("viejo") or k in RETENIDOS or not filtro(k): continue
            try:  # 23-dic: los mismos controles de la entrega antes de mandar a YouTube (logo, escena, texto, arranque)
                mot = parecidos.bloqueo_publicar(k, youtube=True)
                if mot: print("No va a YouTube:", k, "-", mot); continue
            except NameError: pass
            ft = os.path.join(V, k + "_publicacion.txt"); texto = open(ft).read().strip() if os.path.exists(ft) else ""
            archivo = traer(V, k)
            if clave == "yt_gamer" and gta6(k):  # 19-dic: el mismo truco ya va a "Secretos de GTA 6": a Secretos Gamer va distinto
                from variante import variante, texto_distinto; archivo, texto = variante(archivo, "yt_gamer"), texto_distinto(texto, "yt_gamer")
            hora = libres.pop(0)
            try: pid = publicar_yt(subir(org, archivo), texto, (texto.split("\n")[0] or k).strip(), canal, hora)
            except SystemExit as e:
                if "maximum number of posts" in str(e): print("Buffer ya tiene el Short del día en", nombre or clave); break
                print("No salió en YouTube", clave, k, e); avisar("YouTube: no salió " + k, str(e)[:300]); break
            R[k + "#" + clave] = {"youtube": nombre or "Secretos Gamer", "buffer": pid, "hora": hora, "cuando": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
            json.dump(R, open(REG, "w"), indent=1); print("PROGRAMADO EN YOUTUBE", nombre or "Secretos Gamer", k, time.strftime("%d %H:%M Colombia", time.gmtime(hora - 5 * 3600)))
    usar(0)

def estado():
    """17-dic (lección): Buffer dice "enviado", pero ¿TikTok lo publicó de verdad? Solo lectura: pregunta a Buffer
    por cada publicación ya mandada y avisa al celular si quedó con error o sin salir."""
    if not KEY: print("Falta BUFFER_API_KEY."); return
    R = json.load(open(REG)) if os.path.exists(REG) else {}
    q = gql('{ __type(name:"Query"){ fields{ name args{ name type{ name kind ofType{ name } } } } } }')["__type"]["fields"]
    arg = next((f["args"] for f in q if f["name"] == "post"), None); print("Consulta post de Buffer:", arg)
    pt = gql('{ __type(name:"Post"){ fields{ name type{ name kind ofType{ name kind } } } } }')["__type"]["fields"]
    simples = [f["name"] for f in pt if (f["type"].get("kind") in ("SCALAR", "ENUM")) or ((f["type"].get("ofType") or {}).get("kind") in ("SCALAR", "ENUM"))]
    print("Campos de Post:", simples)
    pedir = [c for c in ("id", "status", "sentAt", "dueAt", "externalLink", "error", "via", "updatedAt") if c in simples]
    malos = []
    for k, v in R.items():
        if not isinstance(v, dict) or not v.get("buffer"): continue
        x, err = None, ""
        for n in ([0, 1, 2] if "#yt" in k else [0]):  # 20-dic: los de YouTube pueden estar en la cuenta 2 o 3 de Buffer
            if not LLAVES[n]: continue
            usar(n)
            try: x = gql("query($i: PostInput!){ post(input:$i){ %s } }" % " ".join(pedir), {"i": {"id": v["buffer"]}})["post"]; break
            except SystemExit as e: err = str(e)[:300]
        usar(0)
        if x is None: print("ESTADO", k, "no pude leerlo:", err); continue
        st = str((x or {}).get("status", "")).lower()
        print("ESTADO", k, "@" + str(v.get("tiktok") or v.get("youtube") or "?"), "->", x)
        if st not in ("sent", "published"): malos.append(f"{k} @{v.get('tiktok')}: {st or 'sin dato'}")
    if malos: avisar("TikTok: hay reels que no salieron", "\n".join(malos)[:900])
    else: print("Todo lo mandado figura como publicado en TikTok.")

def cuenta():
    """Con qué correo está la cuenta de Buffer (se muestra a medias, solo para saber cuál es) y sus canales de TikTok."""
    try: a = gql("{ account { email name } }")["account"]
    except SystemExit as e: print("Buffer no dio el correo:", str(e)[:200]); a = {}
    m = a.get("email") or ""
    print("CUENTA BUFFER:", (m.split("@")[0] + "@" + m.split("@")[1][:1] + "***") if "@" in m else "?", "| nombre:", a.get("name"))
    print("CANALES TIKTOK:", [c.get("name") or c.get("displayName") for c in canales(organizacion())])

def youtube():
    """Solo mira (18-dic): canales de Buffer (todos, de las dos cuentas) y qué pide YouTube. No publica nada."""
    for n in [i for i in range(len(LLAVES)) if LLAVES[i]]:
        usar(n); org = organizacion()
        for c in gql("query($i: ChannelsInput!){ channels(input:$i){ id name displayName service } }", {"i": {"organizationId": org}})["channels"]:
            print(f"CUENTA {n + 1} CANAL:", c.get("service"), "|", c.get("displayName") or c.get("name"), "|", c.get("name"), "| id", c.get("id"))
    org2, cid = canal_yt_es(); print("RUTA ESPAÑOL ELIGE:", cid or "ninguno", "| encendida:", YT_ES_ACTIVO)
    usar(0)
    t = tipo("PostInputMetaData")
    for f in (t or {}).get("inputFields") or []:
        if "you" in f["name"].lower(): tipo(f["type"].get("name") or (f["type"].get("ofType") or {}).get("name"))
    for n in ("YoutubePostMetadataInput", "YouTubePostMetadataInput", "YoutubePrivacy", "YoutubeLicense", "YoutubeCategory", "OrganizationLimits", "Service"):
        tipo(n)

{"probar": probar, "estado": estado, "cuenta": cuenta, "youtube": youtube}.get(MODO, publicar)()  # publicar | iniciar | probar | estado
