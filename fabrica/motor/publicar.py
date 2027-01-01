# Publicar en Facebook (página Nivel Pro) SOLO los reels que el dueño aprobó con el botón del celular.
# Uso (lo corre GitHub):  python3 motor/publicar.py <carpeta de la rama videos> [recoger] [publicar]
#   recoger  -> lee los toques de "Aprobar" (ntfy) y los anota en aprobados.json
#   publicar -> sube a Facebook el primer reel aprobado que no se haya publicado (uno por horario)
# Secretos: NTFY_TEMA, APROBAR_CLAVE (opcional) y FB_USER_TOKEN (un solo token que ve todas las páginas que manejas).
#   Antes: FB_PAGE_ID + FB_PAGE_TOKEN (solo Nivel Pro); sigue sirviendo si no hay FB_USER_TOKEN.
# Cada reel trae <clave>_pagina.txt (nivelpro, gamepassbogota o kratox) y sale en ESA página.
def t8(t):
    import base64
    return "=?UTF-8?B?" + base64.b64encode(str(t).encode()).decode() + "?="  # 19-dic: sin esto las tildes salían rotas en el celular
import json, os, sys, hmac, hashlib, urllib.error, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guardar_video import traer, existe

V = sys.argv[1]
MODOS = sys.argv[2:]
TEMA = os.environ.get("NTFY_TEMA", "")
EST = os.path.join(V, "aprobados.json")
API = "https://graph.facebook.com/v21.0"

def clave_secreta():
    return (os.environ.get("APROBAR_CLAVE") or TEMA).encode()

def ficha(clave):  # código que solo conoce quien tiene el secreto: nadie más puede aprobar
    return hmac.new(clave_secreta(), clave.encode(), hashlib.sha256).hexdigest()[:16]

def estado():
    if os.path.exists(EST): return json.load(open(EST))
    return {"aprobados": [], "publicados": {}}

def avisar(titulo, texto):
    if not TEMA: return
    req = urllib.request.Request(f"https://ntfy.sh/{TEMA}", texto.encode(), {"Title": t8(titulo)})
    urllib.request.urlopen(req, timeout=30)

ESPERA = int(os.environ.get("ESPERA_SEG", "7200"))  # 2 horas para tocar Rechazar

def _mensajes(tema):
    for linea in urllib.request.urlopen(f"https://ntfy.sh/{tema}/json?poll=1&since=12h", timeout=60).read().decode().splitlines():
        m = json.loads(linea)
        if m.get("event") != "message": continue
        partes = m.get("message", "").split()
        if len(partes) == 2 and hmac.compare_digest(partes[1], ficha(partes[0])): yield partes[0], m.get("time", 0)
        elif len(partes) == 2: print("Ficha falsa para", partes[0])

def recoger_auto(E):
    # 17-dic: primero los Rechazar (quedan retirados para siempre), luego los que pasaron la revisión y nadie rechazó en 2 h.
    import time
    rech = set()
    for clave, _ in _mensajes(f"{TEMA}-no"):
        rech.add(clave)
        if clave.startswith("prueba"): print("Reel de prueba RECHAZADO (no se publica):", clave); continue
        if clave in E["publicados"]:
            if any(x[0].split("@")[0] == clave for x in E.get("programados", [])): retirar_programado(E, clave)
            else: print("Rechazado pero ya estaba publicado:", clave)
            continue
        E.setdefault("retirados", [])
        if clave not in E["retirados"]: E["retirados"].append(clave); print("RECHAZADO, no se publica:", clave)
        if clave in E["aprobados"]: E["aprobados"].remove(clave)
    for clave, t in _mensajes(f"{TEMA}-auto"):
        if clave in rech or clave in E.get("retirados", []) or clave in E["aprobados"] or clave in E["publicados"]: continue
        falta = ESPERA - (time.time() - t)
        if falta > 0: print(f"Esperando: {clave} se puede rechazar {int(falta // 60)} min más"); continue
        if clave.startswith("prueba"): print("Reel de prueba: nadie lo rechazó, pasaría a aprobado (no se publica):", clave); continue
        if not existe(V, clave): print("No encuentro el video de", clave); continue
        E["aprobados"].append(clave); print("APROBADO SOLO (nadie lo rechazó en 2 h):", clave)

def errocode_solos(E):
    # 19-dic (pedido del dueño: "Quita eso de que me toque aprobar los reels, que todos se suban"): los reels de Errocode
    # no esperan botón. Cada uno que esté en la rama y pase la revisión automática (revisar_reel.py) queda aprobado al momento;
    # si no pasa, queda en "no_pasaron" y no se publica. El aviso de la rama videos nunca corría (ese flujo no vive en la rama).
    import glob
    from revisar_reel import revisar
    hechos = set(E["aprobados"]) | set(E["publicados"]) | set(E.get("retirados", [])) | set(E.setdefault("no_pasaron", []))
    for f in sorted(glob.glob(os.path.join(V, "errocode_*_publicacion.txt"))):
        k = os.path.basename(f)[:-len("_publicacion.txt")]
        if k in hechos or not existe(V, k): continue
        if k + "_v2" in hechos or os.path.exists(os.path.join(V, k + "_v2_publicacion.txt")): continue  # ya hay versión nueva
        try: video = traer(V, k)
        except Exception as e: print("No pude bajar el video de", k, str(e)[:150]); continue
        if not os.path.exists(video):
            video = next((os.path.join(V, k + s) for s in ("_liviano.mp4", "_vista.mp4") if os.path.exists(os.path.join(V, k + s))), "")
        if not video: print("No encuentro el video de", k); continue
        malos, datos = revisar(video, "errocode", open(f).read())
        if malos and malos[0].startswith("no pude revisarlo"): print(k, malos[0]); continue
        if malos:
            E["no_pasaron"].append(k); print("NO PASÓ la revisión, no se publica:", k, malos)
            try: avisar(f"Reel de Errocode descartado: {k}", "No pasó la revisión automática: " + "; ".join(malos) + ". No tienes que hacer nada.")
            except Exception: pass
            continue
        E["aprobados"].append(k); print("APROBADO SOLO (Errocode, pasó la revisión):", k, datos)

def avisar_nuevos(E, maximo=10):
    """19-dic: el aviso de 'Avisar lo que llega del taller' nunca corría (los flujos no viven en la rama videos), así que los
    reels del taller se quedaban sin aviso y sin aprobar. Ahora la fábrica busca aquí los reels nuevos de la rama, les hace la
    revisión y manda el aviso con Rechazar (avisar.py). Anota la hora en E["avisados"]; a las 2 h sin Rechazar quedan aprobados."""
    import glob, subprocess, time
    av = E.setdefault("avisados", {})
    vistos = set(E["aprobados"]) | set(E["publicados"]) | set(E.get("retirados", [])) | set(E.setdefault("no_pasaron", [])) | set(av)
    nuevos = []
    for f in sorted(glob.glob(os.path.join(V, "*_publicacion.txt")), key=os.path.getmtime):
        k = os.path.basename(f)[:-len("_publicacion.txt")]
        if k in vistos or k.startswith(("prueba", "errocode_")): continue
        if not any(os.path.exists(os.path.join(V, k + s)) for s in (".mp4", "_liviano.mp4", "_vista.mp4", "_release.txt")): continue
        nuevos.append(k)
    # 24-dic: primero los de las páginas de Facebook (los de YouTube no esperan este aviso para salir y le quitaban el turno)
    _pg = lambda k: (open(os.path.join(V, k + "_pagina.txt")).read().strip() if os.path.exists(os.path.join(V, k + "_pagina.txt")) else "")
    nuevos.sort(key=lambda k: _pg(k) in ("secretosgamer", "gta6es", "gta6secrets", "gta6de", "gta6ar"))
    for k in nuevos[:maximo]:
        r = subprocess.run(["python3", os.path.join(os.path.dirname(os.path.abspath(__file__)), "avisar.py"), V, k], capture_output=True, text=True)
        print(r.stdout.strip()[-400:], r.stderr.strip()[-300:])
        if "NO PASÓ" in r.stdout: E["no_pasaron"].append(k); print("NO PASÓ la revisión:", k)
        elif "Aviso enviado" in r.stdout: av[k] = time.time(); print("AVISADO con Rechazar:", k)
        else: print("No pude avisar", k, "(se intenta en la próxima vuelta)")
    if len(nuevos) > maximo: print("Quedan", len(nuevos) - maximo, "reels nuevos por avisar en la próxima vuelta")

def aprobar_avisados(E):
    """Los avisados hace más de 2 h que nadie rechazó quedan aprobados (no depende de que ntfy guarde el mensaje)."""
    import time
    for k, t in list(E.get("avisados", {}).items()):
        if not t or k in E["aprobados"] or k in E["publicados"] or k in E.get("retirados", []) or k in E.get("no_pasaron", []): continue
        try:  # 22-dic: un reel retenido por parecerse a otro no se aprueba
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)))); import parecidos
            if k in parecidos.retenidos(): continue
            import fuentes
            mot = parecidos.bloqueo_publicar(k) or ("juego de Microsoft o Rockstar en una página que vende" if fuentes.no_va_en_venta(k, pagina_de(k)) else "")  # 23-dic: arranque oscuro = portada negra en Facebook: no sale
            if mot: E.setdefault("no_pasaron", []).append(k); print("NO PASÓ el control de publicación:", k, "-", mot); continue
        except Exception: pass  # noqa: BLE001
        if time.time() - t < ESPERA: print(f"Esperando: {k} se puede rechazar {int((ESPERA - (time.time() - t)) // 60)} min más"); continue
        E["aprobados"].append(k); print("APROBADO SOLO (nadie lo rechazó en 2 h):", k)

def recoger(E):
    errocode_solos(E)
    if not TEMA: return
    recoger_auto(E)
    aprobar_avisados(E)
    avisar_nuevos(E)
    url = f"https://ntfy.sh/{TEMA}-ok/json?poll=1&since=12h"
    for linea in urllib.request.urlopen(url, timeout=60).read().decode().splitlines():
        m = json.loads(linea)
        if m.get("event") != "message": continue
        partes = m.get("message", "").split()
        if len(partes) != 2: continue
        clave, f = partes
        if not hmac.compare_digest(f, ficha(clave)): print("Ficha falsa para", clave); continue
        if clave.startswith("prueba"): print("Reel de prueba, no se publica:", clave); continue
        if not existe(V, clave): continue
        if clave in E["aprobados"] or clave in E["publicados"]: continue
        if clave in E.get("retirados", []): print("Retirado a pedido del dueño, no se publica:", clave); continue
        E["aprobados"].append(clave); print("APROBADO", clave)

def post(url, datos=None, cabeceras=None, cuerpo=None):
    if datos is not None: cuerpo = urllib.parse.urlencode(datos).encode()
    import time
    est = globals().get("E") or {}   # 1-ene: si Facebook limita la cuenta, la fábrica se queda quieta 3 días; insistir puede empeorarlo
    if est.get("facebook_pausa", 0) > time.time(): raise SystemExit("Facebook en pausa hasta " + fecha(est["facebook_pausa"]) + ": limitó la cuenta; no insisto")
    req = urllib.request.Request(url, cuerpo, cabeceras or {}, method="POST")
    try:
        return json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        t = e.read().decode()
        if limitada(t) and "access_token" in str(datos or "") + str(cabeceras or ""):
            est["facebook_pausa"] = time.time() + 3 * 86400; print("FACEBOOK LIMITÓ LA CUENTA: paro 3 días. Lo pendiente queda en cola.")
            avisar("Facebook limitó tu cuenta unos días", "La fábrica dejó de publicar 3 días para no empeorarlo. Entra a Facebook y mira si te pide algo. Lo pendiente queda guardado y sigue solo después.")
        raise SystemExit(f"Facebook respondió {e.code}: {t[:400]}")

def limitada(t):
    """¿Facebook dice que la cuenta está limitada o bloqueada un tiempo? (código 368 o su mensaje)"""
    try: m = json.loads(t).get("error", {})
    except Exception: m = {"message": t}  # noqa: BLE001
    return m.get("code") == 368 or any(x in str(m.get("message", "")).lower() for x in ("acceso limitado", "limited access", "temporarily blocked", "bloqueada temporalmente"))

BUSCAR = {"nivelpro": ["nivel pro", "game pass colombia", "gamepass colombia"], "gamepassbogota": ["game pass bogota", "gamepass bogota", "bogota"], "kratox": ["kratox"], "gpultimate": ["colombia game pass ultimate", "game pass ultimate"], "errocode": ["errocode"], "nexseller": ["nexseller"], "mitienda": ["mi tienda digital", "mi tiendita digital", "mitienditadigital", "mitienda"]}
WA_LINK = {"gamepassbogota": "573224713455", "nivelpro": "573202799422", "kratox": "573202799422"}  # Kratox usa el 320 (su sí 17-dic 2:40 pm)  # los dos vistos en el botón de cada página
ESPEJO = {}  # 20-dic: sin copias en Meta; Colombia game pass Ultimate recibe reels propios
# 18-dic (su pedido): los reels de juegos aprobados salen también en Nexseller y Mi Tienda Digital (Facebook + su Instagram),
# un horario DESPUÉS de la página original (cola E["espejo_pend"]), 1 por página y por horario, para no publicar todo al mismo minuto.
# 20-dic (su pedido): en Meta (Facebook e Instagram) cada página publica un reel DISTINTO; las copias del mismo reel en otras
# páginas de Meta tenían 0 vistas. Nexseller y Mi Tiendita reciben sus propios reels de la fábrica. Copias solo a TikTok y YouTube.
ESPEJO_LUEGO = {}
def es_truco_gta6(k):  # 18-dic (su "Sí, en todas"): los trucos de GTA 6 salen en todas las páginas de juegos
    return k.startswith("gta6_") or k.startswith("truco_grand_theft_auto_vi")
# 18-dic (su pedido "en distintos horarios"): en cada horario las páginas no salen al mismo minuto.
# La primera sale ya; las demás quedan PROGRAMADAS en Facebook unos minutos después (no gasta minutos de GitHub).
# 18-dic (su pedido): "que la fábrica de una vez los suba, pero los deje programados para que durante todo el mes se sigan publicando".
# Cada reel aprobado se sube YA a Facebook como PROGRAMADO en el siguiente horario libre de su página (hasta 28 días adelante).
# Horarios base 12:30 pm, 6:30 pm y 8:00 pm (Bogotá), corridos unos minutos por página para que no salgan al mismo minuto.
HORARIOS = [(12, 30), (18, 30), (20, 0)]
DESFASE = {"nivelpro": 0, "gpultimate": 0, "errocode": 0, "gamepassbogota": 20, "kratox": 40, "nexseller": 60, "mitienda": 80}
DIAS_MAX = 28
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ritmo
_FB = {}
IA_IG = "\n\n🤖 Narración y edición hechas con IA."  # el mismo reel aprobado sale también en estas páginas (la página de los dos, sin WhatsApp propio)
NOMBRES = {"nivelpro": "Nivel Pro (Game pass colombia)", "gamepassbogota": "Game pass bogota", "kratox": "Kratox Games", "gpultimate": "Colombia game pass Ultimate", "errocode": "Errocode", "nexseller": "Nexseller", "mitienda": "Mi Tienda Digital"}

TODAS = []
CON_INSTAGRAM = {"errocode", "nexseller", "mitienda"}  # páginas cuyo reel aprobado sale también en su Instagram unido (las demás, solo Facebook, como antes)

def instagram_de(pid, tok):
    """Id y usuario del Instagram de empresa unido a la página, o (None, None)."""
    try:
        r = json.load(urllib.request.urlopen(f"{API}/{pid}?fields=instagram_business_account{{id,username}}&access_token={urllib.parse.quote(tok)}", timeout=30))
        ig = r.get("instagram_business_account") or {}
        return ig.get("id"), ig.get("username")
    except Exception as e:  # noqa: BLE001
        print("No pude leer el Instagram de la página:", str(e)[:150]); return None, None

def subir_ig(k, ig, tok, extra="", destino=None):
    """Sube el reel al Instagram por carga directa (no necesita enlace público) y lo publica."""
    import time
    video = traer(V, k)  # si está en Releases, lo baja
    ft = os.path.join(V, k + "_publicacion.txt")
    txt = ((open(ft).read().strip() if os.path.exists(ft) else "") + extra)[:2100]
    if destino and destino != pagina_de(k):  # 19-dic: copia en otro Instagram: versión y texto distintos
        from variante import texto_distinto; video = variante(video, destino); txt = texto_distinto(txt, destino)[:2100]
    r = post(f"{API}/{ig}/media", {"media_type": "REELS", "upload_type": "resumable", "caption": txt, "access_token": tok})
    cid = r["id"]; datos = open(video, "rb").read()
    post(r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{cid}", cuerpo=datos,
         cabeceras={"Authorization": "OAuth " + tok, "offset": "0", "file_size": str(len(datos))})
    for _ in range(40):  # Instagram procesa el video antes de dejar publicarlo
        time.sleep(15)
        st = json.load(urllib.request.urlopen(f"{API}/{cid}?fields=status_code&access_token={urllib.parse.quote(tok)}", timeout=30)).get("status_code")
        if st == "FINISHED": break
        if st in ("ERROR", "EXPIRED"): raise SystemExit("Instagram no aceptó el video: " + str(st))
    return post(f"{API}/{ig}/media_publish", {"creation_id": cid, "access_token": tok})["id"]

def leer_video(vid, tok):  # 17-dic: estado del reel en Facebook (procesado, publicado o con error); solo lectura
    url = f"{API}/{vid}?fields=status,published,permalink_url&access_token={urllib.parse.quote(tok)}"
    try:
        return json.load(urllib.request.urlopen(url, timeout=30))
    except urllib.error.HTTPError as e:
        return {"error_lectura": f"{e.code}: {e.read().decode()[:200]}"}
    except Exception as e:  # noqa: BLE001
        return {"error_lectura": str(e)[:200]}

def resumen_video(r):
    """Devuelve (estado, detalle): estado = listo | procesando | error."""
    if r.get("error_lectura"): return "error", "no pude leerlo: " + r["error_lectura"]
    st = r.get("status") or {}
    vs = st.get("video_status", "?")
    fases = {f: (st.get(f + "_phase") or {}).get("status", "?") for f in ("uploading", "processing", "publishing")}
    errores = [e.get("message", "") for f in ("uploading", "processing", "publishing") for e in ((st.get(f + "_phase") or {}).get("errors") or [])]
    detalle = f"video {vs}, subida {fases['uploading']}, proceso {fases['processing']}, publicación {fases['publishing']}, visible {'sí' if r.get('published') else 'no'}"
    if errores: detalle += ". Facebook dice: " + " / ".join(errores)[:300]
    if vs in ("error", "upload_failed", "expired") or "error" in fases.values() or errores: return "error", detalle
    if r.get("published") and fases["publishing"] == "complete": return "listo", detalle
    return "procesando", detalle

def esperar_confirmacion(lista, minutos=4):
    """17-dic: después de publicar, espera a que Facebook confirme cada reel; avisa al celular si lo bloquea o no termina."""
    import time
    fin = time.time() + minutos * 60; pend = list(lista)
    while pend and time.time() < fin:
        time.sleep(20); quedan = []
        for (k, vid, tok, pag) in pend:
            est, det = resumen_video(leer_video(vid, tok))
            if est == "procesando": quedan.append((k, vid, tok, pag)); continue
            print("CONFIRMADO" if est == "listo" else "BLOQUEADO", k, NOMBRES.get(pag, pag), "-", det)
            if est == "listo":  # lección 17-dic: aceptado no es lo mismo que visible; mirarlo como público
                pub, pdet = se_ve_publico(vid); print("  PÚBLICO", pub.upper(), k, "-", pdet)
                if pub == "no":
                    avisar("Reel invisible en " + NOMBRES.get(pag, pag), f"Facebook aceptó el reel {k} pero no se ve como público ({pdet}). Revisa que la app de Meta siga en modo Activo y pásale este aviso a Claude.")
            if est != "listo":
                avisar("Facebook no mostró un reel en " + NOMBRES.get(pag, pag), f"El reel {k} se subió pero Facebook no lo publicó ({det}). Pásale este aviso a Claude.")
        pend = quedan
    for (k, vid, tok, pag) in pend:
        print("SIN CONFIRMAR", k, NOMBRES.get(pag, pag), "- Facebook sigue procesándolo después de", minutos, "minutos")
        avisar("Reel sin confirmar en " + NOMBRES.get(pag, pag), f"Facebook sigue procesando el reel {k} después de {minutos} minutos. Si en una hora no aparece en la página, pásale este aviso a Claude.")

def ver_estado(E):
    """Solo lectura: pregunta a Facebook cómo está cada reel ya publicado y manda un resumen al celular."""
    FB = paginas_fb(); lineas = []
    for k, vid in E["publicados"].items():
        if k.endswith("@ig"): continue
        base, _, esp = k.partition("@")
        pag = esp or pagina_de(base)
        if pag in ("gamepasscolombia",): pag = "nivelpro"
        if pag not in FB: print("ESTADO", k, "- el token no ve la página", pag); continue
        r = leer_video(vid, FB[pag][1]); est, det = resumen_video(r)
        print("ESTADO", est.upper(), k, NOMBRES.get(pag, pag), "-", det, "-", r.get("permalink_url", ""))
        pub, pdet = se_ve_publico(vid); print("  PÚBLICO", pub.upper(), k, vid, "-", pdet)
        try:  # 17-dic: a qué página quedó, privacidad, programado o no
            x = json.load(urllib.request.urlopen(f"{API}/{vid}?fields=from,created_time,updated_time,privacy,scheduled_publish_time,is_instagram_eligible,post_id,length&access_token={urllib.parse.quote(FB[pag][1])}", timeout=30))
            print("  DETALLE página usada", FB[pag][0], "| dueño", x.get("from"), "| creado", x.get("created_time"), "| privacidad", x.get("privacy"), "| programado", x.get("scheduled_publish_time"), "| post", x.get("post_id"), "| duración", x.get("length"))
        except urllib.error.HTTPError as e:
            print("  DETALLE no se pudo:", e.code, e.read().decode()[:300])
        vis = vistas(vid, FB[pag][1]); print("  VISTAS", k, vid, vis)
        if pub == "no": lineas.append(f"🚫 {NOMBRES.get(pag, pag)}: {base} no se ve como público")
        lineas.append(f"{'✅' if est == 'listo' else '⏳' if est == 'procesando' else '❌'} {NOMBRES.get(pag, pag)}: {base}")
    for pag, (pid, tok) in FB.items():  # lo que Facebook lista como reels de cada página
        try:
            rr = json.load(urllib.request.urlopen(f"{API}/{pid}/video_reels?fields=id,created_time,published&limit=10&access_token={urllib.parse.quote(tok)}", timeout=30))
            print("REELS DE LA PÁGINA", NOMBRES.get(pag, pag), pid, ":", [(v.get("id"), v.get("created_time"), v.get("published")) for v in rr.get("data", [])])
            for v in rr.get("data", [])[:10]:  # vistas de cada reel de la página (también los viejos, de control)
                print("  VISTAS", NOMBRES.get(pag, pag), v["id"], v.get("created_time"), vistas(v["id"], tok))
            pub, pdet = se_ve_publico_pagina(pid); print("  CONTROL página sin sesión", NOMBRES.get(pag, pag), pub, pdet)
        except urllib.error.HTTPError as e:
            print("REELS DE LA PÁGINA", NOMBRES.get(pag, pag), "no se pudo:", e.code, e.read().decode()[:200])
    try:  # la app del token y su modo (en desarrollo, lo publicado solo lo ve quien tiene rol en la app)
        ut = os.environ.get("FB_USER_TOKEN", "")
        dt = json.load(urllib.request.urlopen(f"{API}/debug_token?input_token={urllib.parse.quote(ut)}&access_token={urllib.parse.quote(ut)}", timeout=30)).get("data", {})
        print("APP del token:", dt.get("application"), dt.get("app_id"), "| tipo", dt.get("type"), "| válida", dt.get("is_valid"), "| permisos", dt.get("scopes"))
        for campos in ("name,link,category", "restrictions", "app_type"):
            try:
                a = json.load(urllib.request.urlopen(f"{API}/{dt.get('app_id')}?fields={campos}&access_token={urllib.parse.quote(ut)}", timeout=30)); print("APP", campos, "->", a)
            except urllib.error.HTTPError as e:
                print("APP", campos, "no:", e.code, e.read().decode()[:200])
    except Exception as e:  # noqa: BLE001
        print("APP no se pudo:", str(e)[:200])
    if lineas: avisar("Estado de los reels en Facebook", "\n".join(lineas))

def vistas(vid, tok):
    """Reproducciones/impresiones del reel según Facebook (métricas que existan). Muchas horas en 0 = nadie lo está viendo."""
    out = {}
    for m in ("fb_reels_total_plays", "blue_reels_play_count", "post_impressions_unique", "total_video_impressions", "total_video_views"):
        try:
            r = json.load(urllib.request.urlopen(f"{API}/{vid}/video_insights?metric={m}&access_token={urllib.parse.quote(tok)}", timeout=30))
            for d in r.get("data", []): out[m] = (d.get("values") or [{}])[0].get("value")
        except urllib.error.HTTPError:
            pass
    return out

def se_ve_publico_pagina(pid):  # control: si ni la página pública abre sin sesión, la prueba sin sesión no sirve desde aquí
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"https://www.facebook.com/{pid}", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}), timeout=30)
        return "abre", f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return "no abre", f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return "no abre", str(e)[:80]

def se_ve_publico(vid):
    """17-dic (lección): mirar el reel como lo ve cualquiera, sin sesión. Facebook puede aceptar y marcar 'publicado'
    un reel que nadie ve (p. ej. si la app de Meta está en modo desarrollo). Devuelve (si/no/duda, detalle)."""
    req = urllib.request.Request(f"https://www.facebook.com/plugins/video.php?href=https%3A%2F%2Fwww.facebook.com%2Freel%2F{vid}&show_text=false", headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept-Language": "es-CO,es;q=0.9"})
    try:
        r = urllib.request.urlopen(req, timeout=30); html = r.read().decode("utf-8", "ignore"); final = r.geturl()
    except urllib.error.HTTPError as e:  # Facebook a veces rechaza máquinas de GitHub: eso no prueba nada
        return "duda", f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return "duda", str(e)[:120]
    if "login" in final and vid not in final: return "duda", "Facebook pide iniciar sesión"
    if ".mp4" in html or 'property="og:video' in html or ('property="og:title' in html and vid in html): return "si", "se ve sin sesión"
    if "no está disponible" in html or "isn't available" in html or "not available" in html: return "no", "Facebook dice que no está disponible"
    return "duda", f"página sin datos del video ({len(html)} letras)"

def paginas_fb():
    """{pagina: (id, token)} de las páginas que el token puede manejar."""
    out = {}
    ut = os.environ.get("FB_USER_TOKEN")
    if ut:
        try:
            r = json.load(urllib.request.urlopen(f"{API}/me/accounts?fields=id,name,access_token&limit=100&access_token={urllib.parse.quote(ut)}", timeout=60))
            for p in r.get("data", []):
                nom = p["name"].lower()
                for clave, palabras in BUSCAR.items():
                    if clave not in out and any(w in nom for w in palabras):
                        out[clave] = (p["id"], p["access_token"])
            todas = list(r.get("data", []))
            # páginas que están en un portafolio de empresa (Business Suite): /me/accounts no siempre las trae
            try:
                yo = json.load(urllib.request.urlopen(f"{API}/me?fields=name&access_token={urllib.parse.quote(ut)}", timeout=30))
                print("Perfil del token:", yo.get("name"))
                bs = json.load(urllib.request.urlopen(f"{API}/me/businesses?fields=id,name&limit=50&access_token={urllib.parse.quote(ut)}", timeout=60)).get("data", [])
                print("Empresas que ve el token:", [b["name"] for b in bs])
                for b in bs:
                    for tipo in ("owned_pages", "client_pages"):
                        try:
                            rr = json.load(urllib.request.urlopen(f"{API}/{b['id']}/{tipo}?fields=id,name,access_token&limit=100&access_token={urllib.parse.quote(ut)}", timeout=60))
                            for p in rr.get("data", []):
                                print("Página en la empresa", b["name"], ":", p["name"], "(con permiso para publicar)" if p.get("access_token") else "(sin permiso para publicar)")
                                if p.get("access_token") and all(p["id"] != q["id"] for q in todas): todas.append(p)
                        except urllib.error.HTTPError as e:
                            print("No pude leer", tipo, "de", b["name"], e.code)
            except urllib.error.HTTPError as e:
                print("No pude leer las empresas:", e.code, e.read().decode()[:200])
            for p in todas[len(r.get("data", [])):]:
                nom = p["name"].lower()
                for clave, palabras in BUSCAR.items():
                    if clave not in out and any(w in nom for w in palabras):
                        out[clave] = (p["id"], p["access_token"])
            print("Páginas encontradas:", {k: NOMBRES[k] for k in out})
            TODAS[:] = [p["name"] for p in todas]
            print("Todas las páginas que ve el token:", TODAS)
        except urllib.error.HTTPError as e:
            print("Facebook no aceptó FB_USER_TOKEN:", e.code, e.read().decode()[:300])
    if "nivelpro" not in out and os.environ.get("FB_PAGE_ID") and os.environ.get("FB_PAGE_TOKEN"):
        out["nivelpro"] = (os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"])
    return out

def pagina_de(k):
    f = os.path.join(V, k + "_pagina.txt")
    return open(f).read().strip() if os.path.exists(f) else "nivelpro"

def variante(video, pag):
    """19-dic (diagnóstico: el MISMO video subido a 5 páginas en 2 minutos tuvo ~200 vistas en Game pass colombia y 0 en
    Kratox, Nexseller, Mi Tiendita y Game pass bogota: Facebook muestra la primera y frena las copias). Cada copia sale con
    otro encuadre, color y ritmo, para que no sea un archivo idéntico. Si ffmpeg falla, sube el original."""
    import hashlib, subprocess
    n = int(hashlib.md5(pag.encode()).hexdigest(), 16) % 5
    zoom, vel, sat = 0.90 + 0.02 * n, 1.02 + 0.01 * n, 1.04 + 0.03 * n
    salida = video[:-4] + f"_{pag}.mp4"
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", video, "-vf",
                        f"crop=iw*{zoom:.2f}:ih*{zoom:.2f},scale=720:1280,eq=saturation={sat:.2f}:brightness=0.02,setpts=PTS/{vel:.2f}",
                        "-af", f"atempo={vel:.2f}", "-c:v", "libx264", "-crf", "21", "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k", salida],
                       check=True, timeout=600)
        print("Versión distinta para", pag, os.path.basename(salida)); return salida
    except Exception as e:  # noqa: BLE001
        print("No pude hacer la versión distinta:", str(e)[:100]); return video

def subir(k, pid, tok, pagina=None, cuando=None):
    video = traer(V, k)  # si está en Releases, lo baja
    ft = os.path.join(V, k + "_publicacion.txt")
    txt = open(ft).read().strip() if os.path.exists(ft) else ""
    pag = pagina or pagina_de(k)
    if pag in ("gamepasscolombia", "gpultimate"): pag = "nivelpro"  # mismo cierre y enlace de WhatsApp que Nivel Pro
    from llamado import con_llamado; txt = con_llamado(txt, k, pag)  # pregunta + seguir (17-dic)
    if pag in WA_LINK and "wa.me" not in txt:  # enlace que abre el chat de WhatsApp de esa página
        txt += "\n\n💬 Escríbenos por WhatsApp: https://wa.me/" + WA_LINK[pag]
    _ft = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temas", "kratox_tienda.txt")  # 20-dic: dirección en archivo privado
    _tienda = os.environ.get("KRATOX_TIENDA") or (open(_ft).read().strip() if os.path.exists(_ft) else "")
    if pag == "kratox" and _tienda and _tienda not in txt:
        txt += "\n\n🎮 Ver página: " + _tienda
    if pagina and pagina != pagina_de(k):  # 19-dic: una copia para otra página va como versión distinta y con otro texto
        video = variante(video, pagina)
        from variante import texto_distinto; txt = texto_distinto(txt, pagina)
    try:  # 23-dic: Facebook toma la portada del comienzo: un arranque oscuro se aclara antes de subir (o no sale)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import parecidos
        claro = video if k.startswith("errocode_") else parecidos.aclarar_arranque(video)  # 24-dic: Errocode tiene su propio estilo oscuro (de 777)
    except Exception as e:  # noqa: BLE001
        print("No pude medir el arranque:", str(e)[:100]); claro = video
    if not claro: raise RuntimeError("arranque oscuro sin cuadro claro en los primeros 8 s: no se sube " + k)
    video = claro
    r = post(f"{API}/{pid}/video_reels", {"upload_phase": "start", "access_token": tok})
    vid = r["video_id"]
    datos = open(video, "rb").read()
    post(f"https://rupload.facebook.com/video-upload/v21.0/{vid}", cuerpo=datos,
         cabeceras={"Authorization": "OAuth " + tok, "offset": "0", "file_size": str(len(datos))})
    fin = {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED", "description": txt, "access_token": tok}
    if cuando: fin.update(video_state="SCHEDULED", scheduled_publish_time=str(int(cuando)))
    post(f"{API}/{pid}/video_reels", fin)  # si Facebook no deja programar, falla y el reel queda esperando (nunca sale todo de golpe)
    return vid

def fecha(ts):
    import datetime
    d = datetime.datetime.fromtimestamp(ts, datetime.timezone(datetime.timedelta(hours=-5)))
    dia = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"][d.weekday()]
    h = d.hour % 12 or 12
    return f"{dia} {d.day}-{d.month:02d} {h}:{d.minute:02d} {'am' if d.hour < 12 else 'pm'}"

def hueco(E, pag, despues, clave=""):
    """Siguiente horario libre de la página después de 'despues' (y al menos 20 min desde ahora). None si los 28 días están llenos."""
    import time, datetime
    tz = datetime.timezone(datetime.timedelta(hours=-5)); ahora = time.time()
    ag = E.setdefault("agenda", {}).setdefault(pag, [])
    ag[:] = [t for t in ag if t > ahora - 3600]
    hoy = datetime.datetime.now(tz).date()
    for d in range(DIAS_MAX + 1):
        dia = hoy + datetime.timedelta(days=d)
        for h, m in HORARIOS:
            if not ritmo.toca(pag, dia.weekday(), h, m, clave): continue  # 23-dic: Errocode, 3 por semana (ritmo.json)
            t = datetime.datetime(dia.year, dia.month, dia.day, h, m, tzinfo=tz).timestamp() + DESFASE.get(pag, 0) * 60
            if t < max(ahora + 1200, despues + 1) or any(abs(t - x) < 600 for x in ag): continue
            ag.append(t); return t
    return None

def retirar_programado(E, clave):
    """Rechazar después de programado: borra de Facebook los que aún no salen (la original y sus copias)."""
    import time
    FB = _FB or paginas_fb(); _FB.update(FB); quedan = []
    for it in E.get("programados", []):
        k, vid, pag, ts = it
        if k.split("@")[0] == clave and ts > time.time() + 60 and pag in FB:
            try:
                req = urllib.request.Request(f"{API}/{vid}?access_token={urllib.parse.quote(FB[pag][1])}", method="DELETE"); urllib.request.urlopen(req, timeout=60)
                E["publicados"].pop(k, None); print("RETIRADO de la programación:", k, NOMBRES.get(pag, pag)); continue
            except Exception as e:  # noqa: BLE001
                print("No pude quitar el programado", k, str(e)[:200])
        quedan.append(it)
    E["programados"] = quedan
    E["ig_pend"] = [x for x in E.get("ig_pend", []) if x[0] != clave]

def reprogramar_copias(E, volver=True):
    """19-dic: las copias idénticas que estaban PROGRAMADAS (y aún no salen) se quitan de Facebook y vuelven a la cola de
    copias, para salir en versión distinta y en días distintos. No toca nada ya publicado ni las originales."""
    import time
    FB = _FB or paginas_fb(); _FB.update(FB); quedan = []; n = 0
    for it in E.get("programados", []):
        k, vid, pag, ts = it
        if "@" in k and ts > time.time() + 600 and pag in FB:
            try:
                urllib.request.urlopen(urllib.request.Request(f"{API}/{vid}?access_token={urllib.parse.quote(FB[pag][1])}", method="DELETE"), timeout=60)
                base = k.split("@")[0]; E["publicados"].pop(k, None)
                if ts in E.get("agenda", {}).get(pag, []): E["agenda"][pag].remove(ts)
                E["ig_pend"] = [x for x in E.get("ig_pend", []) if not (x[0] == base and x[1] == pag)]
                if volver: E.setdefault("espejo_pend", []).append([base, pag])
                n += 1; continue
            except urllib.error.HTTPError as e:  # 20-dic: mostrar qué dice Facebook y probar despublicar en vez de borrar
                cuerpo = e.read().decode("utf-8", "replace")[:300]
                print("No pude quitar la copia programada", k, e.code, cuerpo)
                try:
                    urllib.request.urlopen(urllib.request.Request(f"{API}/{vid}", data=urllib.parse.urlencode({"published": "false", "access_token": FB[pag][1]}).encode()), timeout=60)
                    print("  La dejé sin publicar (no saldrá):", k)
                    base = k.split("@")[0]; E["publicados"].pop(k, None)
                    if ts in E.get("agenda", {}).get(pag, []): E["agenda"][pag].remove(ts)
                    E["ig_pend"] = [x for x in E.get("ig_pend", []) if not (x[0] == base and x[1] == pag)]
                    n += 1; continue
                except urllib.error.HTTPError as e2: print("  Tampoco pude despublicarla:", e2.code, e2.read().decode("utf-8", "replace")[:300])
            except Exception as e: print("No pude quitar la copia programada", k, str(e)[:150])  # noqa: BLE001
        quedan.append(it)
    E["programados"] = quedan
    if volver: E["copias_reprogramadas_19dic"] = time.time()
    print("Copias idénticas quitadas para reprogramar en versión distinta:", n)

IDIOMAS = {"gta6secrets", "gta6de", "gta6ar", "secretosgamer", "gta6es"}  # 19-dic: canales de YouTube (no van a Facebook; los manda tiktok_buffer.py)

def publicar(E):
    import time
    for k in [k for k in E["aprobados"] if pagina_de(k) in IDIOMAS]:
        E["publicados"][k] = {"youtube": pagina_de(k), "listo": time.time()}; E["aprobados"].remove(k)
        print("Listo para YouTube", pagina_de(k), ":", k)
    import fuentes
    pend = [k for k in E["aprobados"] if k not in E["publicados"] and not k.startswith("prueba") and not fuentes.no_va_en_venta(k, pagina_de(k))]
    E.setdefault("programados", []); E.setdefault("ig_pend", [])
    if not E.get("copias_reprogramadas_19dic"):  # 19-dic (su "Sí, reprogámalas"): una sola vez
        reprogramar_copias(E)
    if any("@" in p[0] and p[3] > time.time() + 600 for p in E["programados"]):  # 20-dic: en Meta nada de copias; se quitan
        reprogramar_copias(E, volver=False)                                         # las programadas que aún no salen (cada corrida hasta lograrlo)
    viejos = E.pop("espejo_pend", [])
    if not pend and not viejos and not E["programados"] and not E["ig_pend"]: print("Nada aprobado por publicar."); return
    FB = paginas_fb(); _FB.clear(); _FB.update(FB)
    if not FB: print("Falta el token de Facebook (FB_USER_TOKEN): no se publica."); return
    ahora = time.time()
    for item in list(E["programados"]):  # los que ya salieron: ¿se ven en público?
        k, vid, pag, cuando = item
        if ahora < cuando + 300 or pag not in FB: continue
        est, det = resumen_video(leer_video(vid, FB[pag][1])); pub, pdet = se_ve_publico(vid)
        print("SALIÓ", est.upper(), k, NOMBRES.get(pag, pag), "-", det, "| PÚBLICO", pub.upper(), pdet)
        if est == "error" or pub == "no":
            avisar("Reel programado no se ve en " + NOMBRES.get(pag, pag), f"El reel {k} estaba programado pero no se ve en público ({det}; {pdet}). Pásale este aviso a Claude.")
        E["programados"].remove(item)
    hechos_ig = set()
    for item in list(E["ig_pend"]):  # Instagram no se puede programar por la API: sale en el horario que le tocaba
        k, pag, cuando = item
        if cuando > ahora + 600 or pag in hechos_ig or pag not in FB: continue
        hechos_ig.add(pag)
        try:
            ig, usuario = instagram_de(*FB[pag])
            if not ig: print("La página", NOMBRES[pag], "no tiene Instagram de empresa unido."); E["ig_pend"].remove(item); continue
            mid = subir_ig(k, ig, FB[pag][1], extra=IA_IG if pag != "errocode" else "", destino=pag); E["publicados"][k + ("" if pagina_de(k) == pag else "@" + pag) + "@ig"] = mid
            try: pl = json.load(urllib.request.urlopen(f"{API}/{mid}?fields=permalink&access_token={urllib.parse.quote(FB[pag][1])}", timeout=30)).get("permalink", "")
            except Exception: pl = ""  # noqa: BLE001
            print("PUBLICADO en Instagram @" + str(usuario), k, mid, pl); avisar("Publicado en Instagram @" + str(usuario), f"El reel {k} salió en Instagram @{usuario}. {pl}")
            E["ig_pend"].remove(item)
        except (SystemExit, Exception) as e:  # noqa: BLE001
            print("No salió en Instagram", k, NOMBRES.get(pag, pag), ":", str(e)[:300])
    def programar(k, dest, despues, como=None):
        t = hueco(E, dest, despues, k)
        if not t: print("Agenda de", NOMBRES.get(dest, dest), "llena", DIAS_MAX, "días: espera", k); return None
        try:
            vid = subir(k, *FB[dest], pagina=como, cuando=t)
        except (SystemExit, Exception) as e:  # noqa: BLE001
            E["agenda"][dest].remove(t); print("No pude programar", k, "en", NOMBRES.get(dest, dest), ":", str(e)[:300])
            if "arranque oscuro" in str(e): E.setdefault("no_pasaron", []).append(k)  # 23-dic: no se reintenta cada vuelta
            return None
        clave = k if dest == pagina_de(k) else k + "@" + dest
        E["publicados"][clave] = vid; E["programados"].append([clave, vid, dest, t])
        if dest in CON_INSTAGRAM: E["ig_pend"].append([k, dest, t])
        print("PROGRAMADO", k, NOMBRES.get(dest, dest), fecha(t)); return t
    cuenta = {}
    for k, esp in viejos:  # copias que quedaron en la cola vieja: versión distinta y en días distintos (2, 4, 6, 8)
        if esp in FB and k + "@" + esp not in E["publicados"]:
            i = cuenta[k] = cuenta.get(k, -1) + 1
            programar(k, esp, time.time() + 86400 * (2 + 2 * i), como=esp)
    resumen = []
    for k in pend:
        pag = pagina_de(k)
        if pag not in FB: print("El token no maneja la página", NOMBRES.get(pag, pag), "- queda esperando:", k); continue
        if len(resumen) >= 4: print("Ya programé 4 en esta vuelta; el resto en la próxima, para no subir todo de golpe"); break
        t = programar(k, pag, 0)
        if not t: continue
        E["aprobados"].remove(k); resumen.append(f"{NOMBRES.get(pag, pag)}: {fecha(t)}")
        for esp in ESPEJO.get(pag, []):  # la página de los dos: a la misma hora
            if esp in FB: programar(k, esp, t - 1, como=esp)
        for i, esp in enumerate(ESPEJO_LUEGO.get(pag, []) + []):
            # 19-dic: las copias salen días después (2, 4, 6, 8) y en versión distinta: el mismo video el mismo día lo frena Facebook
            if esp in FB: programar(k, esp, t + 86400 * (2 + 2 * i), como=esp)
        avisar("Programado: " + k, f"El reel {k} ya quedó subido y sale en {NOMBRES.get(pag, pag)} el {fecha(t)} (y sus copias en las otras páginas después). Si tocas Rechazar en su aviso antes de esa hora, la fábrica lo quita.")
    if resumen: print("Agenda nueva:", resumen)

def revisar():  # prueba del token: avisa al celular qué páginas ve (nunca muestra el token)
    if not (os.environ.get("FB_USER_TOKEN") or os.environ.get("FB_PAGE_TOKEN")):
        avisar("Falta el token de Facebook", "No encuentro el secreto FB_USER_TOKEN en GitHub."); return
    ut = os.environ.get("FB_USER_TOKEN")
    vence = ""
    if ut:  # vigencia y permisos del token (nunca se muestra el token)
        try:
            dt = json.load(urllib.request.urlopen(f"{API}/debug_token?input_token={urllib.parse.quote(ut)}&access_token={urllib.parse.quote(ut)}", timeout=30)).get("data", {})
            exp = dt.get("data_access_expires_at") or 0; fin = dt.get("expires_at") or 0
            import datetime
            f = lambda t: "no vence" if not t else datetime.datetime.fromtimestamp(t, datetime.timezone(datetime.timedelta(hours=-5))).strftime("%d-%m-%Y %I:%M %p")
            vence = f"Token válido: {dt.get('is_valid')}. Vence: {f(fin)}. Acceso a datos hasta: {f(exp)}. Permisos: {', '.join(dt.get('scopes', []))}"
            print(vence)
        except Exception as e:  # noqa: BLE001
            print("No pude revisar la vigencia del token:", str(e)[:200])
    FB = paginas_fb()
    # el número del botón de WhatsApp que ya tiene cada página (para el cierre de sus reels)
    nums = {}
    for k, (pid, tok) in FB.items():
        try:
            r = json.load(urllib.request.urlopen(f"{API}/{pid}?fields=whatsapp_number&access_token={urllib.parse.quote(tok)}", timeout=30))
            if r.get("whatsapp_number"): nums[k] = r["whatsapp_number"]
        except Exception as e:  # noqa: BLE001
            print("No pude leer el WhatsApp de", NOMBRES[k], str(e)[:120])
    if nums: json.dump(nums, open(os.path.join(V, "whatsapp_paginas.json"), "w"), indent=1)
    print("WhatsApp de las páginas:", nums)
    igs = []
    for k in CON_INSTAGRAM & set(FB):
        ig, usuario = instagram_de(*FB[k])
        print("Instagram unido a", NOMBRES[k], ":", ("@" + usuario) if ig else "ninguno")
        if ig: igs.append(f"{NOMBRES[k]} → Instagram @{usuario}")
    conocidos = {"nivelpro": "3202799422", "gamepassbogota": "3224713455"}  # los que salen en el cierre de los reels
    for k, num in nums.items():
        d = "".join(c for c in num if c.isdigit())[-10:]
        if k in conocidos and d != conocidos[k]:
            avisar("WhatsApp distinto en " + NOMBRES[k], f"El botón de WhatsApp de la página {NOMBRES[k]} tiene otro número que el cierre de los reels. Pásale este aviso a Claude.")
    ve = [NOMBRES[k] for k in NOMBRES if k in FB]; falta = [NOMBRES[k] for k in NOMBRES if k not in FB]
    if ve: avisar("Token de Facebook listo", "Puedo publicar en: " + ", ".join(ve) + (". No veo: " + ", ".join(falta) if falta else ".")
                  + ("\n" + "; ".join(igs) if igs else "")
                  + ("\nPáginas que ve el token: " + ", ".join(TODAS) if TODAS else "") + ("\n" + vence if vence else ""))
    else: avisar("El token de Facebook no sirvió", "No veo ninguna página. Revisa los permisos y vuelve a sacar el token.")

E = estado()
if "estado" in MODOS: ver_estado(E)
if "revisar" in MODOS: revisar()
if "recoger" in MODOS: recoger(E)
if "publicar" in MODOS: publicar(E)
if "recoger" in MODOS or "publicar" in MODOS:
    json.dump(E, open(EST, "w"), ensure_ascii=False, indent=1)
if "ficha" in MODOS:  # usado por el piloto para armar el botón
    print(ficha(os.environ["CLAVE"]))
