"""Kratox a la fábrica: cada día 3 reels de juegos que se venden en Kratox Games (gratis, sin Claude).

Usa el mismo piloto de siempre (motor/piloto.py: guion con Gemini, juez, voz Dalia, video, cierre de Kratox),
pero con su propia cola (reels/cola_kratox) y sus propios temas (temas/kratox.json), para no gastar
la cola de Nivel Pro ni tocar temas/temas.json.

Los temas salen del catálogo de la tienda (TIENDA/api/juegos, primero los destacados y más vendidos)
y del tráiler oficial de cada juego en Steam. Formato historia: cuenta de qué trata el juego sobre su tráiler.
Nunca dice precios. No publica nada: el aviso al celular trae el video y el botón Aprobar, como los demás.

Uso: python3 motor/kratox_diario.py      (variable REELS_POR_DIA, por defecto 3)
"""
import json, os, sys, glob, subprocess, types, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
os.environ.setdefault("REELS_POR_DIA", "3")
os.environ["PAGINAS_ROTACION"] = "kratox"
import piloto  # noqa: E402
from temas_auto import bajar, steam_video, limpio  # noqa: E402

# 20-dic: la dirección de la tienda no va en el código público: sale de la variable KRATOX_TIENDA o del archivo privado temas/kratox_tienda.txt
_FT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temas", "kratox_tienda.txt")
TIENDA = (os.environ.get("KRATOX_TIENDA") or (open(_FT).read().strip() if os.path.exists(_FT) else "")).rstrip("/")
TEMAS_K = os.path.join(RAIZ, "temas", "kratox.json")
COLA_K = os.path.join(RAIZ, "reels", "cola_kratox")
CUANTOS = 6  # temas listos con tráiler que se dejan preparados


def hechos():
    return {os.path.basename(f).split(".")[0] for f in glob.glob(os.path.join(piloto.HECHOS, "*.json"))}


def preparar_temas():
    """Deja en temas/kratox.json hasta CUANTOS juegos del catálogo con tráiler que aún no tengan reel."""
    ya = hechos()
    temas = json.load(open(TEMAS_K)) if os.path.exists(TEMAS_K) else []
    temas = [t for t in temas if t["clave"] not in ya and t.get("video")]
    if len(temas) >= CUANTOS:
        return temas
    try:
        catalogo = bajar(TIENDA + "/api/juegos")
    except Exception as e:  # noqa: BLE001
        print("No pude leer el catálogo de Kratox:", str(e)[:150]); return temas
    print("Catálogo de Kratox:", len(catalogo), "juegos")
    claves = {t["clave"] for t in temas}
    for j in catalogo:
        if len(temas) >= CUANTOS: break
        if j.get("tipo") == "Regalo" or not j.get("appid") or not j.get("titulo"): continue
        clave = "kratox_" + piloto.slug(j["titulo"], 40)
        if clave in ya or clave in claves: continue
        claves.add(clave)
        try:
            d = bajar(f"https://store.steampowered.com/api/appdetails?l=spanish&cc=CO&appids={j['appid']}")[str(j["appid"])]["data"]
        except Exception as e:  # noqa: BLE001
            print("Steam no dio datos de", j["titulo"], str(e)[:80]); continue
        video, desc = steam_video(d)
        if not video:
            print("Sin tráiler en Steam:", j["titulo"]); continue
        generos = ", ".join(g.get("description", "") for g in d.get("genres") or [])
        notas = (desc + (" Géneros: " + generos + "." if generos else "") + " " + limpio(d.get("about_the_game"), 700)
                 + " Este juego está disponible en la tienda Kratox Games.")
        temas.append({"clave": clave, "juego": j["titulo"], "tipo": "historia", "tema": "La historia de " + j["titulo"],
                      "serie": "LA HISTORIA DE " + j["titulo"].upper(), "notas": notas,
                      "credito": "Tráiler oficial de " + j["titulo"], "video": video, "musica": "aventura"})
        print("Tema Kratox:", j["titulo"])
    json.dump(temas, open(TEMAS_K, "w"), ensure_ascii=False, indent=1)
    return temas


def main():
    piloto.COLA, piloto.TEMAS = COLA_K, TEMAS_K
    piloto.ROTACION, piloto.TRUCOS_PAGINAS = ["kratox"], []
    real = subprocess.run

    def run(cmd, *a, **k):  # los temas de Kratox salen del catálogo: no se llama a temas_auto (que es de Game Pass)
        if isinstance(cmd, list) and any("temas_auto.py" in str(x) for x in cmd):
            return subprocess.CompletedProcess(cmd, 0)
        return real(cmd, *a, **k)
    piloto.subprocess = types.SimpleNamespace(run=run, CompletedProcess=subprocess.CompletedProcess)
    if not preparar_temas() and not glob.glob(os.path.join(COLA_K, "*.json")):
        sys.exit("No hay juegos de Kratox con tráiler para hacer reels.")
    piloto.main()


if __name__ == "__main__":
    main()
