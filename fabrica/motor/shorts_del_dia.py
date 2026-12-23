"""20-dic (el dueño: "Crea la página o la aplicación ya con todo. Que sean 4 toques, así como cuando enviamos WhatsApp").
Arma cada día la PÁGINA DE SHORTS: por canal de YouTube, 3 Shorts extra (además del 1 de Buffer), cada uno con su hora,
botón para copiar título y descripción, y botón para compartir el video directo a la app de YouTube (Android).
No publica nada: él sube y programa desde su celular. Los elegidos se anotan para que Buffer no los repita.
Uso: python3 motor/shorts_del_dia.py <carpeta rama videos> <carpeta salida>"""
import html, json, os, re, sys, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
DIA = os.path.join(RAIZ, "temas", "shorts_dia")
CANALES = [  # canal de YouTube, clave de ruta (igual que tiktok_buffer), horas sugeridas (Colombia), filtro
    ("Secretos Gamer", "yt_gamer", ["9:00 am", "1:00 pm", "8:00 pm"]),
    ("Secretos de GTA 6", "yt_es", ["9:30 am", "3:00 pm", "9:00 pm"]),
    ("GTA 6 Secrets", "yt_gta6secrets", ["10:00 am", "2:00 pm", "6:00 pm"]),
    ("GTA 6 Geheimnisse", "yt_gta6de", ["8:00 am", "12:30 pm", "4:00 pm"]),
    ("أسرار GTA 6", "yt_gta6ar", ["7:00 am", "11:30 am", "3:30 pm"]),
]
I = {"gta6secrets", "gta6de", "gta6ar", "secretosgamer", "gta6es"}


try:  # 22-dic: reels retenidos por parecerse a otros (temas/retenidos.json)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import parecidos; RETENIDOS = parecidos.retenidos()
except Exception: RETENIDOS = set()  # noqa: BLE001

def titulo_limpio(C, pub, idioma):
    """Título completo (sin cortar con "…"): el juego + el título corto del guion."""
    t = re.sub(r"\s*#\d+\b", "", (C.get("titulo") or "")).strip().rstrip(".")
    j = "GTA 6" if "gta6" in C.get("clave", "") or "grand_theft_auto_vi" in C.get("clave", "") else (C.get("juego") or "")
    if not t:
        t = re.split(r"(?<=[?.!])\s", pub.strip())[0]
    base = (f"{j}: {t}" if j and j.lower() not in t.lower() else t)[:85].strip()
    return base + " #Shorts"


def elegir(V, reservar=2):
    """reservar = cuántos de los más nuevos se dejan por canal para Buffer (1 al día), así Buffer nunca se queda sin Shorts."""
    E = json.load(open(os.path.join(V, "aprobados.json"))); R = json.load(open(os.path.join(V, "tiktok.json")))
    pag = lambda k: open(os.path.join(V, k + "_pagina.txt")).read().strip() if os.path.exists(os.path.join(V, k + "_pagina.txt")) else "nivelpro"
    gta6 = lambda k: k.startswith(("gta6_", "truco_grand_theft_auto_vi", "xbox_gta6"))
    filtros = {"yt_gamer": lambda k: not k.startswith("errocode_") and not gta6(k) and pag(k) not in I,
               "yt_es": lambda k: gta6(k) and pag(k) not in I,
               "yt_gta6secrets": lambda k: pag(k) == "gta6secrets", "yt_gta6de": lambda k: pag(k) == "gta6de", "yt_gta6ar": lambda k: pag(k) == "gta6ar"}
    usados = {k.split("#")[0] for k in R if "#yt" in k}
    out = []
    for nombre, clave, horas in CANALES:
        libres = [k for k in reversed(list(E.get("publicados", {})))
                  if "@" not in k and not k.startswith("prueba") and k not in usados and k not in RETENIDOS and (k + "#" + clave) not in R and filtros[clave](k)
                  and (os.path.exists(os.path.join(V, k + "_release.txt")) or os.path.exists(os.path.join(V, k + ".mp4")))]
        for n, k in enumerate(libres[reservar:reservar + len(horas)]):
            out.append({"canal": nombre, "ruta": clave, "hora": horas[n], "clave": k}); usados.add(k)
    return out


def main():
    V, S = sys.argv[1], sys.argv[2]
    import guardar_video
    hoy = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 5 * 3600))
    os.makedirs(DIA, exist_ok=True); fdia = os.path.join(DIA, hoy + ".json")
    L = json.load(open(fdia)) if os.path.exists(fdia) else elegir(V)
    R = json.load(open(os.path.join(V, "tiktok.json")))
    os.makedirs(os.path.join(S, "v"), exist_ok=True)
    for i, x in enumerate(L, 1):
        k = x["clave"]
        if "titulo" not in x:
            fp = os.path.join(V, k + "_publicacion.txt"); pub = open(fp).read().strip() if os.path.exists(fp) else ""
            fc = os.path.join(RAIZ, "reels", "hechos", k + ".json"); C = json.load(open(fc)) if os.path.exists(fc) else {"clave": k}
            x["titulo"] = titulo_limpio(C, pub, C.get("idioma")); x["descripcion"] = pub
        src = guardar_video.traer(V, k)
        x["video"] = f"v/{i:02d}.mp4"
        os.replace(src, os.path.join(S, x["video"])) if os.path.dirname(os.path.abspath(src)) != os.path.abspath(V) else __import__("shutil").copy(src, os.path.join(S, x["video"]))
        R[k + "#" + x["ruta"]] = {"manual": hoy, "nota": "lo sube el dueño desde la página de Shorts"}
    json.dump(L, open(fdia, "w"), ensure_ascii=False, indent=1)
    json.dump(R, open(os.path.join(V, "tiktok.json"), "w"), indent=1)
    plantilla = open(os.path.join(RAIZ, "motor", "pagina_shorts.html"), encoding="utf-8").read()
    datos = json.dumps({"fecha": hoy, "items": L}, ensure_ascii=False).replace("</", "<\\/")
    open(os.path.join(S, "index.html"), "w", encoding="utf-8").write(plantilla.replace("/*DATOS*/null", datos))
    print("PÁGINA LISTA", hoy, len(L), "shorts")


if __name__ == "__main__":
    main()
