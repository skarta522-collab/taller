# Publicar en Facebook (página Nivel Pro) SOLO los reels que Jhossep aprobó con el botón del celular.
# Uso (lo corre GitHub):  python3 motor/publicar.py <carpeta de la rama videos> [recoger] [publicar]
#   recoger  -> lee los toques de "Aprobar" (ntfy) y los anota en aprobados.json
#   publicar -> sube a Facebook el primer reel aprobado que no se haya publicado (uno por horario)
# Secretos: NTFY_TEMA, APROBAR_CLAVE (opcional) y FB_USER_TOKEN (un solo token que ve todas las páginas que manejas).
#   Antes: FB_PAGE_ID + FB_PAGE_TOKEN (solo Nivel Pro); sigue sirviendo si no hay FB_USER_TOKEN.
# Cada reel trae <clave>_pagina.txt (nivelpro, gamepassbogota o kratox) y sale en ESA página.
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
    req = urllib.request.Request(f"https://ntfy.sh/{TEMA}", texto.encode(), {"Title": titulo})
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
        if clave in E["publicados"]: print("Rechazado pero ya estaba publicado:", clave); continue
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

def recoger(E):
    if not TEMA: return
    recoger_auto(E)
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
    req = urllib.request.Request(url, cuerpo, cabeceras or {}, method="POST")
    try:
        return json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Facebook respondió {e.code}: {e.read().decode()[:400]}")

BUSCAR = {"nivelpro": ["nivel pro", "game pass colombia", "gamepass colombia"], "gamepassbogota": ["game pass bogota", "gamepass bogota", "bogota"], "kratox": ["kratox"], "gpultimate": ["colombia game pass ultimate", "game pass ultimate"], "errocode": ["errocode"], "nexseller": ["nexseller"], "mitienda": ["mi tienda digital", "mi tiendita digital", "mitienditadigital", "mitienda"]}
WA_LINK = {"gamepassbogota": "573224713455", "nivelpro": "573202799422", "kratox": "573202799422"}  # Kratox usa el 320 (su sí 17-dic 2:40 pm)  # los dos vistos en el botón de cada página
ESPEJO = {"nivelpro": ["gpultimate"]}
# 18-dic (su pedido): los reels de juegos aprobados salen también en Nexseller y Mi Tienda Digital (Facebook + su Instagram),
# un horario DESPUÉS de la página original (cola E["espejo_pend"]), 1 por página y por horario, para no publicar todo al mismo minuto.
ESPEJO_LUEGO = {"nivelpro": ["nexseller", "mitienda"], "kratox": ["nexseller", "mitienda"]}
def es_truco_gta6(k):  # 18-dic (su "Sí, en todas"): los trucos de GTA 6 salen en todas las páginas de juegos
    return k.startswith("gta6_") or k.startswith("truco_grand_theft_auto_vi")
# 18-dic (su pedido "en distintos horarios"): en cada horario las páginas no salen al mismo minuto.
# La primera sale ya; las demás quedan PROGRAMADAS en Facebook unos minutos después (no gasta minutos de GitHub).
DESFASE = {"nivelpro": 0, "gpultimate": 0, "gamepassbogota": 25, "kratox": 50, "nexseller": 75, "mitienda": 100, "errocode": 0}
_FB = {}; PROGRAMADOS = []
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

def subir_ig(k, ig, tok, extra=""):
    """Sube el reel al Instagram por carga directa (no necesita enlace público) y lo publica."""
    import time
    video = traer(V, k)  # si está en Releases, lo baja
    ft = os.path.join(V, k + "_publicacion.txt")
    txt = ((open(ft).read().strip() if os.path.exists(ft) else "") + extra)[:2100]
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

def subir(k, pid, tok, pagina=None):
    video = traer(V, k)  # si está en Releases, lo baja
    ft = os.path.join(V, k + "_publicacion.txt")
    txt = open(ft).read().strip() if os.path.exists(ft) else ""
    pag = pagina or pagina_de(k)
    if pag in ("gamepasscolombia", "gpultimate"): pag = "nivelpro"  # mismo cierre y enlace de WhatsApp que Nivel Pro
    from llamado import con_llamado; txt = con_llamado(txt, k, pag)  # pregunta + seguir (17-dic)
    if pag in WA_LINK and "wa.me" not in txt:  # enlace que abre el chat de WhatsApp de esa página
        txt += "\n\n💬 Escríbenos por WhatsApp: https://wa.me/" + WA_LINK[pag]
    if pag == "kratox" and "workers.dev" not in txt:
        txt += "\n\n🎮 Ver página: https://kratoxgames.skarta522.workers.dev"
    r = post(f"{API}/{pid}/video_reels", {"upload_phase": "start", "access_token": tok})
    vid = r["video_id"]
    datos = open(video, "rb").read()
    post(f"https://rupload.facebook.com/video-upload/v21.0/{vid}", cuerpo=datos,
         cabeceras={"Authorization": "OAuth " + tok, "offset": "0", "file_size": str(len(datos))})
    import time
    dest = next((p for p, (i, _) in _FB.items() if i == pid), None); d = DESFASE.get(dest, 0)
    fin = {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED", "description": txt, "access_token": tok}
    if d:
        fin.update(video_state="SCHEDULED", scheduled_publish_time=str(int(time.time()) + d * 60))
        PROGRAMADOS.append([k, vid, dest, int(time.time()) + d * 60]); print("PROGRAMADO", k, NOMBRES.get(dest, dest), "en", d, "minutos")
    try:
        post(f"{API}/{pid}/video_reels", fin)
    except (SystemExit, Exception) as e:  # noqa: BLE001  si Facebook no deja programar, sale ya como antes
        if not d: raise
        print("Facebook no dejó programar, lo publico ya:", str(e)[:200]); PROGRAMADOS.pop()
        fin.pop("scheduled_publish_time"); fin["video_state"] = "PUBLISHED"; post(f"{API}/{pid}/video_reels", fin)
    return vid

def publicar(E):
    pend = [k for k in E["aprobados"] if k not in E["publicados"] and not k.startswith("prueba")]
    cola_esp = E.setdefault("espejo_pend", [])
    if not pend and not cola_esp and not E.get("programados"): print("Nada aprobado por publicar."); return
    FB = paginas_fb(); _FB.clear(); _FB.update(FB)
    if not FB: print("Falta el token de Facebook (FB_USER_TOKEN): no se publica."); return
    import time
    for item in list(E.get("programados", [])):  # los programados del horario anterior: ¿ya se ven en público?
        k, vid, pag, cuando = item
        if time.time() < cuando + 300 or pag not in FB: continue
        est, det = resumen_video(leer_video(vid, FB[pag][1])); pub, pdet = se_ve_publico(vid)
        print("PROGRAMADO", est.upper(), k, NOMBRES.get(pag, pag), "-", det, "| PÚBLICO", pub.upper(), pdet)
        if est == "error" or pub == "no":
            avisar("Reel programado no se ve en " + NOMBRES.get(pag, pag), f"El reel {k} estaba programado pero no se ve en público ({det}; {pdet}). Pásale este aviso a Claude.")
        E["programados"].remove(item)
    hechas = set(); subidos = []
    hechas_esp = set()  # el espejo no le quita el turno al reel propio de esa página
    for item in list(cola_esp):  # espejos que quedaron del horario anterior: 1 por página
        k, esp = item
        if esp in hechas_esp: continue
        if esp not in FB: print("El token no ve la página", NOMBRES.get(esp, esp), "- el espejo de", k, "espera"); continue
        try:
            if k + "@" + esp not in E["publicados"]:
                vid = subir(k, *FB[esp]); E["publicados"][k + "@" + esp] = vid; subidos.append((k + "@" + esp, vid, FB[esp][1], esp))
                print("PUBLICADO espejo", k, "en", NOMBRES[esp], vid)
            if esp in CON_INSTAGRAM and k + "@" + esp + "@ig" not in E["publicados"]:
                ig, usuario = instagram_de(*FB[esp])
                if ig:
                    mid = subir_ig(k, ig, FB[esp][1], extra=IA_IG); E["publicados"][k + "@" + esp + "@ig"] = mid
                    try: pl = json.load(urllib.request.urlopen(f"{API}/{mid}?fields=permalink&access_token={urllib.parse.quote(FB[esp][1])}", timeout=30)).get("permalink", "")
                    except Exception: pl = ""  # noqa: BLE001
                    print("PUBLICADO espejo en Instagram @" + str(usuario), mid, pl)
                    avisar("Publicado en Instagram @" + str(usuario), f"El reel {k} salió en Instagram @{usuario}. {pl}")
                else: print("La página", NOMBRES[esp], "no tiene Instagram de empresa unido.")
            cola_esp.remove(item); hechas_esp.add(esp)
        except (SystemExit, Exception) as e:  # noqa: BLE001
            print("No salió el espejo", k, "en", NOMBRES.get(esp, esp), ":", str(e)[:300]); hechas_esp.add(esp)
    for k in pend:  # uno por página en cada horario
        pag = pagina_de(k)
        if pag in hechas: continue
        if pag not in FB: print("El token no maneja la página", NOMBRES.get(pag, pag), "- queda esperando:", k); continue
        vid = subir(k, *FB[pag])
        E["aprobados"].remove(k); E["publicados"][k] = vid; hechas.add(pag); subidos.append((k, vid, FB[pag][1], pag))
        print("PUBLICADO", k, NOMBRES.get(pag, pag), vid)
        avisar("Subido a " + NOMBRES.get(pag, pag), f"El reel {k} se subió a la página de Facebook {NOMBRES.get(pag, pag)}. Te aviso si Facebook no lo muestra.")
        for esp in ESPEJO_LUEGO.get(pag, []) + (["kratox", "gamepassbogota"] if pag == "nivelpro" and es_truco_gta6(k) else []):
            if [k, esp] not in cola_esp: cola_esp.append([k, esp])
        for esp in ESPEJO.get(pag, []):  # copia en la página espejo (Colombia game pass Ultimate)
            if esp in FB and k + "@" + esp not in E["publicados"]:
                try:
                    E["publicados"][k + "@" + esp] = subir(k, *FB[esp], pagina=esp); subidos.append((k + "@" + esp, E["publicados"][k + "@" + esp], FB[esp][1], esp)); print("PUBLICADO también en", NOMBRES[esp]); avisar("Publicado en " + NOMBRES[esp], f"El reel {k} también salió en {NOMBRES[esp]}.")
                except SystemExit as e:
                    print("No salió en", NOMBRES[esp], e)
        if pag in CON_INSTAGRAM and k + "@ig" not in E["publicados"]:
            ig, usuario = instagram_de(*FB[pag])
            if ig:
                try:
                    E["publicados"][k + "@ig"] = subir_ig(k, ig, FB[pag][1]); print("PUBLICADO también en Instagram @" + str(usuario))
                    avisar("Publicado en Instagram", f"El reel {k} también salió en Instagram @{usuario}.")
                except (SystemExit, Exception) as e:  # noqa: BLE001
                    print("No salió en Instagram:", str(e)[:300])
            else: print("La página", NOMBRES[pag], "no tiene Instagram de empresa unido.")
    if PROGRAMADOS:
        E.setdefault("programados", []).extend(PROGRAMADOS); prog = {x[1] for x in PROGRAMADOS}
        subidos = [x for x in subidos if x[1] not in prog]
    if subidos: esperar_confirmacion(subidos)  # 17-dic: confirmar que Facebook de verdad lo muestra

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
