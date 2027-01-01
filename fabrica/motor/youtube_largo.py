"""20-dic (el dueño eligió "La automática"): la fábrica sube videos LARGOS a YouTube en PRIVADO; él los pasa a público.
Usa la API de YouTube (gratis, cupo de 10.000 unidades al día: unas 6 subidas). Sin revisión de Google: la app queda
"sin verificar" y YouTube deja los videos en privado, que es justo lo que él pidió.
Seguridad: solo corre en el repositorio PRIVADO. El permiso de cada canal se guarda cifrado (secreto ONEDRIVE_CLAVE)
en la rama privada "youtube". Nunca se imprime ninguna llave.
Uso:  python3 motor/youtube_largo.py conectar CANAL          (muestra un código para google.com/device, una vez por canal)
      python3 motor/youtube_largo.py subir CANAL VIDEO.mp4 TITULO_Y_DESCRIPCION.txt [MINIATURA.jpg]"""
import base64, json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "skarta522-collab/fabrica-reels")
RAMA = "youtube"
ALCANCE = "https://www.googleapis.com/auth/youtube"  # el permiso que Google deja usar con código (incluye subir)
CID, CSEC = os.environ.get("YT_CLIENT_ID", "").strip(), os.environ.get("YT_CLIENT_SECRET", "").strip()


def post(url, datos):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, urllib.parse.urlencode(datos).encode()), timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return json.loads(e.read() or b"{}")


def ssl(texto, descifrar=False):
    args = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-a", "-A", "-pass", "env:ONEDRIVE_CLAVE"] + (["-d"] if descifrar else [])
    return subprocess.run(args, input=texto.encode(), capture_output=True, check=True).stdout.decode()


def gh(*a, entrada=None):
    return subprocess.run(["gh", "api", *a], input=entrada, capture_output=True, text=True)


def poner(archivo, texto, mensaje):
    if gh(f"repos/{REPO}/branches/{RAMA}").returncode:
        sha = json.loads(gh(f"repos/{REPO}/git/ref/heads/main").stdout)["object"]["sha"]
        gh("-X", "POST", f"repos/{REPO}/git/refs", "-f", f"ref=refs/heads/{RAMA}", "-f", "sha=" + sha)
    viejo = gh(f"repos/{REPO}/contents/{archivo}?ref={RAMA}", "--jq", ".sha")
    cuerpo = {"message": mensaje, "branch": RAMA, "content": base64.b64encode(texto.encode()).decode()}
    if viejo.returncode == 0 and viejo.stdout.strip(): cuerpo["sha"] = viejo.stdout.strip()
    r = gh("-X", "PUT", f"repos/{REPO}/contents/{archivo}", "--input", "-", entrada=json.dumps(cuerpo))
    if r.returncode: sys.exit("No pude guardar " + archivo + ": " + r.stderr[:200])


def leer(archivo):
    r = gh(f"repos/{REPO}/contents/{archivo}?ref={RAMA}", "--jq", ".content")
    if r.returncode or not r.stdout.strip(): return None
    return base64.b64decode(r.stdout.strip().replace("\\n", "")).decode()


def aviso(texto, titulo="YouTube largos"):
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"): open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(texto + "\n\n")
    if os.environ.get("NTFY_TEMA"):
        try: urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + os.environ["NTFY_TEMA"], texto.encode(), {"Title": titulo}), timeout=20)
        except Exception: pass  # noqa: BLE001


# 22-dic: INTERRUPTOR. La subida por la API queda APAGADA hasta que Jhossep dé el sí a la lista (temas/youtube_api.json
# {"activa": true}). Conectar canales sí se puede con el interruptor apagado (no sube nada).
ESPERADOS = {  # nombre corto -> nombre del canal en YouTube (se comprueba ANTES de guardar el permiso)
    "secretos_gamer": ["Secretos Gamer"], "secretos_gta6": ["Secretos de GTA 6"], "gta6secrets": ["GTA 6 Secrets"],
    "gta6de": ["GTA 6 Geheimnisse", "GTA6Geheimnis", "GTA 6 Geheimnis"], "gta6ar": ["أسرار GTA 6"]}
RUTA_A_CANAL = {"yt_gamer": "secretos_gamer", "yt_es": "secretos_gta6", "yt_gta6secrets": "gta6secrets", "yt_gta6de": "gta6de", "yt_gta6ar": "gta6ar"}


def activa():
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temas", "youtube_api.json")
    try: return bool(json.load(open(f)).get("activa"))
    except Exception: return False  # noqa: BLE001


def _norm(t):
    return re.sub(r"\s+", "", (t or "").lower())


def canal_seguro(c):
    return re.sub(r"[^a-z0-9_]", "_", c.lower())[:40] or "canal"


def conectar(canal):
    if not CID or not CSEC: sys.exit("Faltan los secretos YT_CLIENT_ID y YT_CLIENT_SECRET (pasos de Google Cloud).")
    d = post("https://oauth2.googleapis.com/device/code", {"client_id": CID, "scope": ALCANCE})
    if "user_code" not in d: sys.exit("Google no dio código: " + str(d.get("error")) + " " + str(d.get("error_description", ""))[:200])
    aviso(f"Código para conectar YouTube ({canal}): {d['user_code']}  -  ábrelo en {d['verification_url']} con la cuenta del canal. Vence en {d['expires_in'] // 60} min.",
          "Conectar YouTube")
    fin = time.time() + d["expires_in"]
    while time.time() < fin:
        time.sleep(d.get("interval", 5))
        t = post("https://oauth2.googleapis.com/token", {"client_id": CID, "client_secret": CSEC, "device_code": d["device_code"],
                                                          "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if "refresh_token" in t:
            nombre, cid = canal_de(t["access_token"], con_id=True)
            espera = ESPERADOS.get(canal_seguro(canal))
            if espera and _norm(nombre) not in [_norm(x) for x in espera]:  # 22-dic: no guardar el permiso de otro canal
                aviso(f"NO se guardó: elegiste el canal «{nombre}», pero este código era para {espera[0]}. Vuelve a correr conectar y elige ese canal.",
                      "YouTube: canal equivocado"); sys.exit("Canal equivocado: " + nombre)
            poner(f"permiso_{canal_seguro(canal)}.enc", ssl(t["refresh_token"]), "Permiso de YouTube (cifrado)")
            poner(f"canal_{canal_seguro(canal)}.txt", cid, "Canal de YouTube esperado")
            aviso(f"LISTO: YouTube conectado. Canal: {nombre}. Los videos largos se subirán en privado.", "YouTube conectado"); return
        if t.get("error") not in ("authorization_pending", "slow_down"): sys.exit("No se conectó: " + str(t.get("error")))
    sys.exit("El código venció sin usarse. Se puede volver a correr.")


def canal_de(token, con_id=False):
    try:
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=60) as r: it = json.loads(r.read())["items"][0]
        return (it["snippet"]["title"], it["id"]) if con_id else it["snippet"]["title"]
    except Exception as e: return ("?" + str(e)[:60], "") if con_id else "?" + str(e)[:60]  # noqa: BLE001


def acceso(canal):
    enc = leer(f"permiso_{canal_seguro(canal)}.enc")
    if not enc: sys.exit(f"El canal {canal} todavía no está conectado (falta correr 'conectar').")
    t = post("https://oauth2.googleapis.com/token", {"client_id": CID, "client_secret": CSEC, "refresh_token": ssl(enc, descifrar=True), "grant_type": "refresh_token"})
    if "access_token" not in t: sys.exit("Google no renovó el permiso: " + str(t.get("error")) + " (puede que toque conectar otra vez)")
    esperado = (leer(f"canal_{canal_seguro(canal)}.txt") or "").strip()
    _n, cid = canal_de(t["access_token"], con_id=True)
    if not esperado or cid != esperado: sys.exit(f"El permiso de {canal} no apunta al canal esperado: no subo nada.")
    return t["access_token"]


def leer_textos(f):
    s = open(f, encoding="utf-8").read()
    m = re.search(r"T[IÍ]TULO:\s*\n(.+?)\n\s*\n\s*DESCRIPCI[OÓ]N:\s*\n(.*)", s, re.S)
    titulo, desc = (m.group(1).strip(), m.group(2).strip()) if m else (s.strip().splitlines()[0], s)
    desc = "\n".join(l for l in desc.splitlines() if not l.startswith(("MARCA AL SUBIR", "CANAL:"))).strip()
    etiquetas = [x.lstrip("#") for x in re.findall(r"#\w+", desc)][:15]
    return titulo[:100], desc[:4900], etiquetas


def subir(canal, video, textos, miniatura=None, publicar_en=None, idioma="es", titulo_desc=None):
    """22-dic: SIEMPRE privacyStatus "private" (si no se manda, YouTube lo deja público). Con publicar_en (hora UTC ISO)
    YouTube lo pasa a público solo a esa hora. Declara siempre que no hay promoción pagada."""
    if not activa(): sys.exit("La subida por la API está APAGADA (temas/youtube_api.json). No subo nada.")
    token = acceso(canal); titulo, desc, tags = titulo_desc or leer_textos(textos)
    st = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    if publicar_en: st["publishAt"] = publicar_en
    cuerpo = {"snippet": {"title": titulo, "description": desc, "tags": tags, "categoryId": "20", "defaultLanguage": idioma},
              "status": st, "paidProductPlacementDetails": {"hasPaidProductPlacement": False}}
    tam = os.path.getsize(video)
    req = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status,paidProductPlacementDetails",
                                 json.dumps(cuerpo).encode(), {"Authorization": "Bearer " + token, "Content-Type": "application/json; charset=UTF-8",
                                                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(tam)})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: url = r.headers["Location"]
    except urllib.error.HTTPError as e:  # 23-dic: decir la razón (p. ej. uploadLimitExceeded) y dejar seguir a los otros canales
        sys.exit("YouTube no aceptó empezar la subida: " + str(e.code) + " " + e.read().decode("utf-8", "replace")[:600])
    pedazo, ini, vid = 64 * 1024 * 1024, 0, None
    with open(video, "rb") as f:
        while ini < tam:
            f.seek(ini); datos = f.read(pedazo); fin = ini + len(datos) - 1
            for intento in range(5):
                try:
                    rq = urllib.request.Request(url, datos, {"Content-Range": f"bytes {ini}-{fin}/{tam}", "Content-Length": str(len(datos))}, method="PUT")
                    with urllib.request.urlopen(rq, timeout=300) as r: vid = json.loads(r.read()).get("id"); ini = tam; break
                except urllib.error.HTTPError as e:
                    if e.code == 308:  # pedazo recibido, seguir desde donde dice Google
                        rango = e.headers.get("Range"); ini = int(rango.split("-")[1]) + 1 if rango else ini; break
                    if e.code in (401, 403, 400): sys.exit("YouTube rechazó la subida: " + str(e.code) + " " + e.read().decode("utf-8", "replace")[:300])
                    time.sleep(10 * (intento + 1))
                except Exception as e:  # noqa: BLE001
                    print("Corte de red, reintento:", str(e)[:80]); time.sleep(10 * (intento + 1))
            else: sys.exit("La subida se cortó varias veces.")
            print(f"Subido {min(ini, tam) / tam:.0%}")
    if not vid: sys.exit("YouTube no devolvió el video.")
    if miniatura and os.path.exists(miniatura):
        try:
            rq = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", open(miniatura, "rb").read(),
                                        {"Authorization": "Bearer " + token, "Content-Type": "image/jpeg"})
            urllib.request.urlopen(rq, timeout=120); print("Miniatura puesta.")
        except urllib.error.HTTPError as e:
            print("Miniatura no aceptada (YouTube pide verificar el canal con el teléfono para miniaturas propias):", e.code)
    if publicar_en:
        print("SUBIDO", canal, vid, "sale público el", publicar_en); return vid
    aviso(f"Video largo subido en PRIVADO a {canal}: {titulo}. Para publicarlo: YouTube Studio > Contenido > Visibilidad > Pública. https://studio.youtube.com/video/{vid}/edit",
          "Video largo subido (privado)")


def cola():
    """20-dic: sube en PRIVADO los largos que la línea dejó en la Release "largos-cola" y aún no se subieron.
    Solo a canales ya conectados; los demás esperan. No borra nada: anota lo subido en la rama privada."""
    if not activa(): print("Subida por la API APAGADA: la cola de largos espera."); return
    if not json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temas", "youtube_api.json"))).get("largos"): print("Cola de largos en pausa: espera el sí de Jhossep a su lista."); return
    hechos = json.loads(leer("subidos.json") or "[]")
    r = gh(f"repos/{REPO}/releases/tags/largos-cola", "--jq", "[.assets[].name]")
    if r.returncode: print("Todavía no hay largos en cola."); return
    nombres = json.loads(r.stdout or "[]")
    for n in sorted(x[:-4] for x in nombres if x.endswith(".mp4")):
        if n in hechos: continue
        subprocess.run(["gh", "release", "download", "largos-cola", "-R", REPO, "-p", n + "*", "-D", "cola", "--clobber"], check=True)
        canal = open(f"cola/{n}_canal.txt").read().strip()
        if not leer(f"permiso_{canal_seguro(canal)}.enc"): print("El canal", canal, "todavía no está conectado: espera", n); continue
        subir(canal, f"cola/{n}.mp4", f"cola/{n}_titulo.txt")
        hechos.append(n); poner("subidos.json", json.dumps(hechos), "Largo subido en privado: " + n)
        for f in os.listdir("cola"): os.remove(os.path.join("cola", f))
        break  # uno por corrida (cupo gratis de YouTube)


def hora_utc(fecha, hora):
    """'2026-12-23', '8:00 pm' (Bogotá, UTC-5) -> '2026-12-24T01:00:00Z'."""
    import calendar
    hh, mm, ap = re.match(r"(\d+):(\d+)\s*([ap]m)", hora.strip().lower()).groups()
    h24 = int(hh) % 12 + (12 if ap == "pm" else 0)
    t = calendar.timegm(time.strptime(fecha, "%Y-%m-%d")) + h24 * 3600 + int(mm) * 60 + 5 * 3600
    return time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime(t))


def shorts(lista, carpeta):
    """22-dic: sube los Shorts de una lista (lista.json de lote_noche/entregar_tanda) en PRIVADO con fecha de salida a la
    hora de Colombia de cada uno, al canal de su ruta. Anota lo subido en la rama privada (no repite)."""
    if not activa(): sys.exit("La subida por la API está APAGADA (temas/youtube_api.json). No subo nada.")
    hechos = json.loads(leer("shorts_subidos.json") or "{}")
    L = json.load(open(lista)); parados, nuevos = {}, []
    ya = time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime(time.time() + 3 * 3600))  # 30-dic: mínimo 3 h privado, para poder frenarlo
    for x in sorted(L["lista"], key=lambda x: hora_utc(x["fecha"], x["hora"])):
        canal = RUTA_A_CANAL[x["ruta"]]
        if x["clave"] in hechos or canal in parados or hora_utc(x["fecha"], x["hora"]) <= ya: continue
        if not leer(f"permiso_{canal}.enc"): print("Canal sin conectar:", canal, "espera", x["clave"]); continue
        cuando = hora_utc(x["fecha"], x["hora"])
        idioma = {"yt_gta6secrets": "en", "yt_gta6de": "de", "yt_gta6ar": "ar"}.get(x["ruta"], "es")
        tags = [t.lstrip("#") for t in re.findall(r"#\w+", x["descripcion"])][:15]
        try: vid = subir(canal, os.path.join(carpeta, x["archivo"]), None, publicar_en=cuando, idioma=idioma,
                         titulo_desc=(x["titulo"][:100], x["descripcion"][:4900], tags))
        except SystemExit as e:  # 30-dic: el tope diario de un canal no frena a los demás; lo que falte sigue al otro día
            parados[canal] = re.sub(r"\s+", " ", str(e))[:160]; print("PARADO", canal, parados[canal]); continue
        hechos[x["clave"]] = {"canal": canal, "video": vid, "sale": cuando, "titulo": x["titulo"], "k": x["clave"], "ruta": x["ruta"]}; nuevos.append(x)
        open(os.path.join(carpeta, "subidos.txt"), "a").write(x["clave"] + "\n")
        poner("shorts_subidos.json", json.dumps(hechos, ensure_ascii=False), "Short subido (privado con fecha): " + x["clave"])
    print("SHORTS SUBIDOS", len(nuevos), "PARADOS", parados)
    if nuevos: aviso("Programados en YouTube:\n" + "\n".join(f"{x['fecha'][5:]} {x['hora']} · {x['canal']}: {x['titulo'][:60]}" for x in nuevos)[:3500] + "\nSi no quieres alguno, bórralo en YouTube Studio antes de su hora o dile a Claude.", "YouTube: Shorts nuevos")


def verificar_shorts():
    """1-ene: lo mismo con los Shorts que todavía no salen."""
    ya = time.strftime("%Y-%m-%dT%H:%M:00Z", time.gmtime())
    verificar_largos({k: v for k, v in json.loads(leer("shorts_subidos.json") or "{}").items() if (v.get("sale") or "") > ya})


def verificar_largos(hechos=None):
    """24-dic: pregunta a YouTube cómo quedó cada largo subido: privado, fecha de salida, canal y "no es para niños"."""
    if hechos is None: hechos = json.loads(leer("largos_subidos.json") or "{}")
    llaves = {}
    for k, v in hechos.items():
        token = llaves[v["canal"]] = llaves.get(v["canal"]) or acceso(v["canal"])
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=status,snippet,contentDetails&id=" + v["video"], headers={"Authorization": "Bearer " + token})
        it = (json.loads(urllib.request.urlopen(req, timeout=60).read()).get("items") or [{}])[0]
        st, sn = it.get("status", {}), it.get("snippet", {})
        bien = st.get("privacyStatus") == "private" and (st.get("publishAt") or "")[:16] == (v.get("sale") or "")[:16] and st.get("madeForKids") is False
        print("BIEN" if bien else "MAL ", k, v["video"], sn.get("channelTitle"), st.get("privacyStatus"), st.get("publishAt"), "niños:", st.get("madeForKids"),
              st.get("uploadStatus"), it.get("contentDetails", {}).get("duration"), "|", sn.get("title"))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "verificar_largos": verificar_largos(); sys.exit(0)
    if len(sys.argv) >= 2 and sys.argv[1] == "verificar_shorts": verificar_shorts(); sys.exit(0)
    if len(sys.argv) >= 4 and sys.argv[1] == "shorts": shorts(sys.argv[2], sys.argv[3]); sys.exit(0)
    if len(sys.argv) >= 2 and sys.argv[1] == "cola": cola(); sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "conectar": conectar(sys.argv[2])
    elif len(sys.argv) >= 5 and sys.argv[1] == "subir":
        # 24-dic (lista de 12 largos con su sí): SALE="AAAA-MM-DD h:mm am/pm" (Bogotá) = privado con fecha de salida;
        # CLAVE = nombre del largo (no se sube dos veces); IDIOMA = es/de/ar.
        sale, clave = os.environ.get("SALE", "").strip(), os.environ.get("CLAVE", "").strip()
        hechos = json.loads(leer("largos_subidos.json") or "{}")
        if clave and clave in hechos: sys.exit(f"{clave} ya se subió ({hechos[clave]}): no lo repito.")
        cuando = hora_utc(*sale.split(" ", 1)) if sale else None
        vid = subir(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None, publicar_en=cuando, idioma=os.environ.get("IDIOMA", "es") or "es")
        if clave and vid:
            hechos[clave] = {"canal": sys.argv[2], "video": vid, "sale": cuando}
            poner("largos_subidos.json", json.dumps(hechos, ensure_ascii=False), "Largo subido (privado con fecha): " + clave)
    else: sys.exit(__doc__)
