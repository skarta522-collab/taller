"""20-dic (el dueño: "quiero más videos largos" y "Sí, las dos líneas"): LÍNEA DE VIDEOS LARGOS.
Arma una recopilación horizontal de 8 a 10 reels ya publicados de un mismo tema, con NARRACIÓN PROPIA entre partes
(intro, una frase por cada parte y cierre) para que YouTube no la tome como contenido reutilizado.
El video queda en la Release privada "largos-cola" con su título y descripción; la fábrica lo sube en PRIVADO cuando
la conexión de YouTube esté lista (youtube_largo.py). Nunca publica nada por su cuenta.
Uso: python3 motor/linea_largos.py <carpeta de la rama videos>"""
import json, os, re, subprocess, sys, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
USADOS = os.path.join(RAIZ, "temas", "largos_usados.json")
HECHOS = os.path.join(RAIZ, "reels", "hechos")

TEMAS = [  # se turnan: cada corrida toma el siguiente que tenga material suficiente
    {"id": "gta6", "canal": "secretos_gta6", "filtro": lambda k: k.startswith("gta6_") or k.startswith("truco_grand_theft_auto_vi"),
     "titulo": "GTA 6: {n} trucos y secretos que casi nadie conoce", "portada": "{n} SECRETOS GTA 6", "hashtags": "#GTA6 #GTAVI #Trucos #Secretos #ViceCity"},
    {"id": "historias", "canal": "secretos_gamer", "filtro": lambda k: k.startswith("hist_") or k.startswith("m_"),
     "titulo": "{n} historias de videojuegos que no te contaron", "portada": "{n} HISTORIAS", "hashtags": "#Videojuegos #Historias #Gaming #Secretos"},
    {"id": "trucos", "canal": "secretos_gamer", "filtro": lambda k: k.startswith("truco_") or k.startswith("kratox_"),
     "titulo": "{n} trucos y secretos de tus juegos favoritos", "portada": "{n} TRUCOS", "hashtags": "#Trucos #Videojuegos #Gaming #Secretos"},
]

NARRA = """Eres el narrador de un video largo de YouTube en español latino que junta varios cortos de videojuegos.
Escribe una intro de 2 frases (gancho: una escena curiosa que deje una pregunta, sin "sabías que"), una frase corta para presentar
cada parte (empieza con "Número N:" y deja curiosidad sin revelar el final) y un cierre de 2 frases que invite a suscribirse.
Partes (título y primeras líneas de cada guion):
PARTES
Devuelve SOLO JSON {"titulo": "título de YouTube de máx 90 letras, primero lo que la gente busca", "intro": "...",
 "partes": ["Número 1: ...", ...], "cierre": "...", "descripcion": "2 o 3 frases para la descripción"}"""


def main():
    V = sys.argv[1] if len(sys.argv) > 1 else "v"
    import guardar_video, piloto
    E = json.load(open(os.path.join(V, "aprobados.json")))
    usados = json.load(open(USADOS)) if os.path.exists(USADOS) else {"claves": [], "videos": []}
    turno = len(usados["videos"]) % len(TEMAS)
    for paso in range(len(TEMAS)):
        T = TEMAS[(turno + paso) % len(TEMAS)]
        cand = [k for k in E.get("publicados", {}) if "@" not in k and not k.startswith("prueba") and T["filtro"](k) and k not in usados["claves"]
                and os.path.exists(os.path.join(HECHOS, k + ".json"))]
        if len(cand) >= 6: break
    else:
        print("Todavía no hay 6 reels nuevos de ningún tema para un video largo."); return
    cand = cand[-10:]
    G = {k: json.load(open(os.path.join(HECHOS, k + ".json"))) for k in cand}
    partes = "\n".join(f"{i}. {G[k].get('titulo', k)}: {G[k].get('texto', '')[:200]}" for i, k in enumerate(cand, 1))
    n = piloto.gemini(NARRA.replace("PARTES", partes)) or {}
    items = []
    for i, k in enumerate(cand):
        try: archivo = guardar_video.traer(V, k)
        except Exception as e: print("No bajó", k, str(e)[:80]); continue  # noqa: BLE001
        if not os.path.exists(archivo): continue
        narr = (n.get("partes") or [])[i] if i < len(n.get("partes") or []) else f"Número {len(items) + 1}: {G[k].get('titulo', '')}."
        items.append({"archivo": os.path.abspath(archivo), "nombre": G[k].get("titulo", k)[:40], "narracion": narr, "clave": k})
    if len(items) < 6: print("Muy pocas partes bajaron:", len(items)); return
    L = {"titulo": (n.get("titulo") or T["titulo"].format(n=len(items)))[:95], "portada": T["portada"].format(n=len(items)),
         "intro": n.get("intro", ""), "cierre": "Suscríbete para más cada semana", "outro": n.get("cierre", "Suscríbete para más."),
         "descripcion": (n.get("descripcion", "") + "\n\nNarración y edición hechas con IA. Créditos de cada tráiler a sus dueños.").strip(),
         "hashtags": T["hashtags"], "items": items}
    nombre = time.strftime("%Y%m%d") + "_" + T["id"]
    os.makedirs("largo", exist_ok=True); json.dump(L, open("largo/lista.json", "w"), ensure_ascii=False, indent=1)
    subprocess.run(["python3", os.path.join(RAIZ, "motor", "recopilacion.py"), os.path.abspath("largo/lista.json"), os.path.abspath(f"largo/{nombre}.mp4")],
                   cwd="largo", check=True)
    Y = json.load(open(f"largo/{nombre}_youtube.json"))
    open(f"largo/{nombre}_titulo.txt", "w").write(f"TÍTULO:\n{Y['titulo']}\n\nDESCRIPCIÓN:\n{Y['descripcion']}\n")
    open(f"largo/{nombre}_canal.txt", "w").write(T["canal"] + "\n")
    usados["claves"] += [x["clave"] for x in items]; usados["videos"].append({"nombre": nombre, "canal": T["canal"], "min": Y["duracion_min"], "ts": time.time()})
    json.dump(usados, open(USADOS, "w"), ensure_ascii=False, indent=1)
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as o: o.write(f"largo={nombre}\n")
    print("LARGO LISTO", nombre, Y["duracion_min"], "min ->", T["canal"])


if __name__ == "__main__":
    main()
