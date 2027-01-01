"""22-dic (el dueño: "modifiques los reels que ya tenemos hechos para que los subas esta noche ... No quiero reels repetitivos").
Arma la tanda para subir a YouTube Studio por Chrome desde su PC: solo reels que pasan el control de parecidos (ni retenidos,
ni arranque oscuro, ni parecidos entre sí), que Buffer no ha tomado, repartidos por canal (árabe primero) con 3 horas al día por
canal distintas de la hora de Buffer. Deja los videos, una lista (lista.json y lista.md) y una hoja con arranque, mitad y final.
Uso: python3 motor/lote_noche.py <carpeta rama videos (solo json/txt)> <carpeta destino> <fecha primer día AAAA-MM-DD> [dias]"""
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parecidos, revisor_texto
from shorts_del_dia import CANALES, titulo_limpio

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V, DEST, DIA0 = sys.argv[1], sys.argv[2], sys.argv[3]
DIAS = int(sys.argv[4]) if len(sys.argv) > 4 else 3
GTA = lambda k: re.sub(r"^(ar|en|de)_", "", k).startswith(("gta6_", "truco_grand_theft_auto_vi", "xbox_gta6", "m_grand_theft_auto_v", "r_grand_theft_auto_v", "hist_grand_theft_auto_vi"))


from parecidos import base_de, grupo_de, salidos  # 30-dic: el mismo guion no sale dos veces en el mismo canal


def horarios(ruta, horas, cupo):
    """Fechas y horas libres del canal: ni la misma hora de algo ya programado (90 min), ni más de 4 al día."""
    from youtube_largo import RUTA_A_CANAL, hora_utc
    import calendar
    seg = lambda z: calendar.timegm(time.strptime(z[:16], "%Y-%m-%dT%H:%M"))
    try: S = [seg(v["sale"]) for v in json.load(open(os.environ.get("SUBIDOS", "shorts_subidos.json"), encoding="utf-8")).values() if v.get("canal") == RUTA_A_CANAL[ruta] and v.get("sale")]
    except Exception: S = []  # noqa: BLE001
    out, d0 = [], calendar.timegm(time.strptime(DIA0, "%Y-%m-%d"))
    for d in range(DIAS):
        fecha = time.strftime("%Y-%m-%d", time.gmtime(d0 + d * 86400)); hoy = sum(1 for s in S if time.strftime("%Y-%m-%d", time.gmtime(s - 5 * 3600)) == fecha)
        for h in horas:
            if hoy < 4 and all(abs(seg(hora_utc(fecha, h)) - s) >= 5400 for s in S): out.append((fecha, h)); hoy += 1
    return out[:cupo]


def palabras_de(t): return {w for w in re.findall(r"[^\W_]{3,}", re.sub(r"#\w+|^[^:]*:", "", t.lower())) if w not in ("gta", "the", "der", "die", "das", "und", "los", "las", "una", "que", "con", "del", "auto", "grand", "theft")}


def titulos_salidos():
    try: S = json.load(open(os.environ.get("SUBIDOS", "shorts_subidos.json"), encoding="utf-8"))
    except Exception: return {}  # noqa: BLE001
    T = {}
    for v in S.values(): T.setdefault(v.get("ruta") or "", []).append(palabras_de(v.get("titulo") or ""))
    return T


def titulo_malo(t, idioma):
    """Letras de otro alfabeto o título en español en un canal de otro idioma."""
    if idioma == "ar": return bool(re.search(r"[^\W\d_A-Za-z\u0600-\u06FF\u0750-\u077F]", t)) or not re.search(r"[\u0600-\u06FF]", t)
    if idioma in ("en", "de"): return bool(re.search(r"\b(trucos?|secretos?|historia|dinero|juego|c[oó]mo|el|los|las|una?)\b", re.sub(r"^[^:]*: ", "", t), re.I)) and not re.search(r"\b(the|and|der|die|das|und|el (paso|dorado))\b", t, re.I)
    return False


def Cg_idioma(k):
    return parecidos.idioma_de(k)


def pagina(k):
    f = os.path.join(V, k + "_pagina.txt")
    return open(f).read().strip() if os.path.exists(f) else ""


def canal_de(k):
    p = pagina(k)
    if p == "gta6ar" or k.startswith("ar_"): return "yt_gta6ar"
    if p == "gta6de" or k.startswith("de_"): return "yt_gta6de"
    if p == "gta6secrets" or k.startswith("en_"): return "yt_gta6secrets"
    if p == "gta6es": return "yt_es"
    if GTA(k) and p != "secretosgamer": return "yt_es"
    return "yt_gamer"


def main():
    R = json.load(open(os.path.join(V, "tiktok.json")))
    ret = parecidos.retenidos()
    try: quitados = set(json.load(open(os.path.join(V, "aprobados.json"), encoding="utf-8")).get("retirados", []))  # 1-ene: lo que el dueño rechazó en su aviso no sale en YouTube
    except FileNotFoundError: quitados = set()
    H = {}
    for f in os.listdir(parecidos.REG):
        try: H[f[:-5]] = json.load(open(os.path.join(parecidos.REG, f)))
        except Exception: pass  # noqa: BLE001
    # 23-dic (el dueño: "Tal vez la revisión está muy exigente. Subámoslos así"): REVISION=flexible deja pasar con AVISO lo
    # que se arregla solo o no hace daño (arranque oscuro, cierre, logo, texto de venta, gancho viejo, ilustraciones), y
    # sigue bloqueando lo que él pidió (parecidos, tomas repetidas en el canal, datos vencidos, fallos que lo inutilizan).
    # En flexible, los apartados para el PC ("chrome") vuelven a la lista: son justo los que esperan la subida.
    FLEX = os.environ.get("REVISION") == "flexible"
    # 30-dic: lo apartado para subir desde el PC hace más de 3 días y que nunca se subió vuelve a estar libre
    viejo = lambda x: str(x.get("chrome") or "9")[:10] < time.strftime("%Y-%m-%d", time.gmtime(time.time() - 3 * 86400))
    usados = {x.split("#")[0] + "#" + x.split("#")[1] for x in R if "#yt" in x and not (isinstance(R[x], dict) and (R[x].get("buffer_fallido") or ((FLEX or viejo(R[x])) and R[x].get("chrome") and not R[x].get("buffer") and not R[x].get("api") and not R[x].get("video"))))}
    avisos = {}  # 22-dic: lo que Buffer no logró subir sigue libre
    elegidos, fuera = {c[1]: [] for c in CANALES}, []
    orden = sorted(H, key=lambda k: -H[k].get("ts", 0))  # lo más nuevo primero
    tomados, ya, vistos, nacio, fechados = [], salidos(R), set(), {}, titulos_salidos()
    for x in H: nacio[base_de(x)] = min(nacio.get(base_de(x), 9e9), H[x].get("ts", 9e9))
    for k in orden:
        if k.startswith(("errocode_", "prueba", "kratox_")) or not os.path.exists(os.path.join(V, k + "_release.txt")): continue
        c = canal_de(k)
        if k in quitados: fuera.append((k, "el dueño lo rechazó")); continue
        if k in ret: fuera.append((k, "retenido por parecerse a otro")); continue
        if (k + "#" + c) in usados or any(x.startswith(k + "#yt") for x in usados): fuera.append((k, "ya lo tomó Buffer o la página del celular")); continue
        marca = (base_de(k), grupo_de(c))
        if marca in ya or marca in vistos: fuera.append((k, "mismo guion que otro que ya salió o ya está en la lista")); continue
        if H[k].get("v") != 2: fuera.append((k, "huella vieja (sin revisar con el control nuevo)")); continue
        m = parecidos.arranque_flojo(H[k])
        if m:
            if FLEX: avisos.setdefault(k, []).append(m + " (se aclara solo en la entrega)")
            else: fuera.append((k, m)); continue
        fc = os.path.join(RAIZ, "reels", "hechos", k + ".json")  # 22-dic: revisor de textos (lo que dijo el narrador)
        Cg = json.load(open(fc)) if os.path.exists(fc) else {}
        if Cg.get("texto"):
            mt = revisor_texto.problemas(re.sub(r"\.\.+", ".", Cg["texto"]), Cg.get("idioma") or "es", True)
            if mt:
                if FLEX: avisos.setdefault(k, []).append("texto: " + "; ".join(mt))
                else: fuera.append((k, "texto: " + "; ".join(mt))); continue
        if Cg and Cg.get("logo", "logo_np.png") not in ("vacio.png",):
            if FLEX: avisos.setdefault(k, []).append("cierre con logo de Nivel Pro")
            else: fuera.append((k, "cierre con logo de Nivel Pro")); continue
        if Cg.get("animado"):
            if FLEX: avisos.setdefault(k, []).append("ilustraciones quietas")
            else: fuera.append((k, "ilustraciones quietas (no pasan revisión)")); continue
        if Cg.get("tipo") == "noticia" and time.time() - nacio[base_de(k)] > 3 * 86400: fuera.append((k, "noticia vieja")); continue
        fp = os.path.join(V, k + "_publicacion.txt")
        if titulo_malo(titulo_limpio(Cg or {"clave": k}, open(fp, encoding="utf-8").read() if os.path.exists(fp) else k, Cg.get("idioma")), Cg.get("idioma")): fuera.append((k, "título en otro idioma o con letras raras")); continue
        mias = palabras_de(titulo_limpio(Cg or {"clave": k}, k, Cg.get("idioma")))
        if any(p and mias and len(p & mias) >= 2 and len(p & mias) / min(len(p), len(mias)) >= 0.6 for p in fechados.get(c, [])): fuera.append((k, "título casi igual a uno que ya salió")); continue
        igual = next((t for t in tomados if (H[t].get("idioma") or parecidos.idioma_de(t)) == (H[k].get("idioma") or parecidos.idioma_de(k))  # 22-dic: uno por idioma
                      and (parecidos.comparar(H[k], H[t]) or parecidos.comparar(H[t], H[k]))), None)
        if igual: fuera.append((k, "se parece a " + igual)); continue
        tomados.append(k); elegidos[c].append(k); vistos.add(marca)
    lista = []
    base = lambda k: re.sub(r"_(v\d+|yt)$", "", re.sub(r"^(ar|en|de)_", "", k))
    dias_de = {}  # 22-dic: las versiones de un mismo video (otro idioma) salen en días distintos
    for nombre, c, horas in CANALES:
        turnos = horarios(c, horas, len(horas) * DIAS); cupo = len(turnos)
        resto, orden_c = list(elegidos[c][:cupo]), []
        for i in range(len(resto)):
            d = turnos[i][0]
            j = next((n for n, k in enumerate(resto) if d not in dias_de.get(base(k), set())), 0)
            k = resto.pop(j); orden_c.append(k); dias_de.setdefault(base(k), set()).add(d)
        for i, k in enumerate(orden_c):
            fecha, hora = turnos[i]
            fp = os.path.join(V, k + "_publicacion.txt"); pub = open(fp).read().strip() if os.path.exists(fp) else ""
            fc = os.path.join(RAIZ, "reels", "hechos", k + ".json"); C = json.load(open(fc)) if os.path.exists(fc) else {"clave": k}
            lista.append({"canal": nombre, "ruta": c, "fecha": fecha, "hora": hora, "clave": k,
                          "titulo": titulo_limpio(C, pub, C.get("idioma")), "descripcion": revisor_texto.traducir_creditos(revisor_texto.limpiar_publicacion(pub, True), Cg_idioma(k)), "archivo": k + ".mp4", **({"aviso": avisos[k]} if k in avisos else {})})
        for k in elegidos[c][cupo:]: fuera.append((k, f"sobra (más de {cupo} para {nombre} en {DIAS} días)"))
    os.makedirs(DEST, exist_ok=True)
    json.dump({"lista": lista, "fuera": fuera}, open(os.path.join(DEST, "lista.json"), "w"), ensure_ascii=False, indent=1)
    print("LISTOS", len(lista), {c[0]: len([x for x in lista if x["ruta"] == c[1]]) for c in CANALES})
    print("FUERA", len(fuera))


if __name__ == "__main__":
    main()
