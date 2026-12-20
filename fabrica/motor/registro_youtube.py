"""20-dic (el dueño: "Ten en cuenta cuáles sube Buffer y cuáles vas a subir tú"): REGISTRO ÚNICO DE YOUTUBE.
Un solo lugar (tiktok.json en la rama privada "videos") dice quién sube cada Short: Buffer, la página del celular o
Claude por Chrome cuando el PC esté prendido. Un video asignado a uno nunca se asigna a otro.
Uso: python3 motor/registro_youtube.py <carpeta rama videos> registro      -> escribe registro_youtube.json (para leer)
     python3 motor/registro_youtube.py <carpeta rama videos> lote DIAS     -> aparta Shorts para Chrome (3 por canal y día)"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shorts_del_dia import CANALES, elegir, titulo_limpio  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOMBRE = {c[1]: c[0] for c in CANALES}


def registro(V):
    R = json.load(open(os.path.join(V, "tiktok.json"))); out = []
    for k, v in R.items():
        if "#yt_" not in k or not isinstance(v, dict): continue
        clave, ruta = k.split("#", 1)
        quien = "buffer" if v.get("buffer") else ("chrome" if v.get("chrome") else ("pagina-celular" if v.get("manual") else "?"))
        hora = v.get("hora")
        out.append({"video": clave, "canal": NOMBRE.get(ruta, ruta), "sube": quien,
                    "fecha_hora": time.strftime("%Y-%m-%d %H:%M", time.gmtime(hora - 5 * 3600)) if isinstance(hora, (int, float)) else (v.get("chrome") or v.get("manual") or v.get("cuando", "")),
                    "estado": v.get("estado", "programado" if v.get("buffer") else "pendiente")})
    out.sort(key=lambda x: (x["fecha_hora"], x["canal"]))
    json.dump(out, open(os.path.join(V, "registro_youtube.json"), "w"), ensure_ascii=False, indent=1)
    print("Registro:", len(out), "videos de YouTube")


def lote(V, dias):
    R = json.load(open(os.path.join(V, "tiktok.json"))); L = []
    hoy = time.time() - 5 * 3600
    for d in range(1, dias + 1):
        fecha = time.strftime("%Y-%m-%d", time.gmtime(hoy + d * 86400))
        for x in elegir(V, reservar=dias + 1):
            k = x["clave"]; fp = os.path.join(V, k + "_publicacion.txt"); pub = open(fp).read().strip() if os.path.exists(fp) else ""
            fc = os.path.join(RAIZ, "reels", "hechos", k + ".json"); C = json.load(open(fc)) if os.path.exists(fc) else {"clave": k}
            x.update({"fecha": fecha, "titulo": titulo_limpio(C, pub, C.get("idioma")), "descripcion": pub})
            R[k + "#" + x["ruta"]] = {"chrome": fecha + " " + x["hora"], "nota": "lo sube Claude por Chrome (YouTube Studio) cuando el PC esté prendido"}
            json.dump(R, open(os.path.join(V, "tiktok.json"), "w"), indent=1)  # se aparta de una vez: Buffer ya no lo toma
            L.append(x)
    json.dump(L, open(os.path.join(V, "lote_chrome.json"), "w"), ensure_ascii=False, indent=1)
    print("Lote para Chrome:", len(L), "Shorts en", dias, "días")


if __name__ == "__main__":
    V, modo = sys.argv[1], sys.argv[2]
    if modo == "lote": lote(V, int(sys.argv[3]) if len(sys.argv) > 3 else 3)
    registro(V)
