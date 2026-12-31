"""22-dic: rehace para YouTube reels que se hicieron para páginas de venta (Facebook).
Quita del guion las frases de venta (WhatsApp, "juega los mejores juegos...", metas de me gusta), pone el cierre de
suscripción del canal en su idioma, limpia la publicación y deja el guion en reels/cola/<clave>_yt.json.
La fábrica lo vuelve a armar con voz nueva (voz_limpia) y tomas nuevas (el control de parecidos lo compara con el original).
Uso: python3 motor/rehacer_youtube.py clave1 clave2 ...   (o con --texto <archivo.json> para guiones reescritos a mano)"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revisor_texto as R

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIERRE = {
    "es": ("Suscríbete a Secretos Gamer para más.", "secretosgamer", "Suscríbete",
           ["SUSCRÍBETE A SECRETOS GAMER", "TRUCOS Y SECRETOS\\NDE TODOS LOS JUEGOS", "SUSCRÍBETE", "", "VIDEOS NUEVOS CADA DÍA"]),
    "de": ("Abonniere für mehr GTA 6 Geheimnisse.", "gta6de", "Abonniere",
           ["ABONNIEREN FÜR MEHR", "JEDEN TAG NEUE GTA 6 GEHEIMNISSE", "ABONNIEREN", "", "NEUE TRICKS JEDEN TAG"]),
    "ar": ("اشترك لمزيد من أسرار GTA 6.", "gta6ar", "اشترك", ["اشترك للمزيد", "أسرار GTA 6 كل يوم", "اشترك", "", "خدع جديدة كل يوم"]),  # 23-dic
    "en": ("Subscribe for more GTA 6 secrets.", "gta6secrets", "Subscribe",
           ["SUBSCRIBE FOR MORE", "GTA 6 SECRETS EVERY DAY", "SUBSCRIBE", "", "NEW TRICKS EVERY DAY"]),
}
QUITAR = re.compile(R.VENTA.pattern + r"|\b(cien|hundert|hundred|\d+)\s*(me gusta|likes)\b|abonniere|subscribe|suscr[ií]bete|"
                    r"s[ií]guenos|cierrenos|escr[ií]benos", re.I)


def frases(t):
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+", re.sub(r"\.\.+", ".", t)) if f.strip()]


def rehacer(C):
    idioma = C.get("idioma") or "es"
    voz, pagina, palabra, cierre = CIERRE[idioma]
    texto = " ".join(f for f in frases(C["texto"]) if not QUITAR.search(f))
    if idioma != "es": texto = re.sub(r"\s*[^.!?]*\b(Subscribe|Abonniere\w*)\b[^.!?]*(Secretos Gamer|Gamer Secrets)[^.!?]*[.!?]", "", texto).strip()  # 30-dic: decía dos cierres seguidos, uno con el nombre de otro canal
    if voz not in texto: texto += " " + voz  # 23-dic: el árabe ya trae su cierre: no se repite
    N = dict(C)
    N.update({"clave": C["clave"] + "_yt", "texto": texto, "pagina": pagina, "cierre": cierre, "palabra_cierre": palabra,
              "publicacion": R.limpiar_publicacion(C.get("publicacion", ""), True), "voz_elegida": False, "logo": "vacio.png",
              "rehecho_de": C["clave"], "motivo": "22-dic: versión para YouTube (voz nueva, sin venta, cierre de suscripción)"})
    N.pop("experimento_fondo", None); N.pop("fondo_espera", None)
    low = texto.lower()
    N["tarjetas"] = [t for t in C.get("tarjetas", []) if t.get("desde", "").lower() in low and t.get("hasta", "").lower() in low]
    for k in [k for k in N if k.startswith("palabra_") and k != "palabra_cierre"]:
        if N[k] and N[k].lower() not in low: N.pop(k)
    malos = R.problemas(texto, idioma, True)
    return N, malos


if __name__ == "__main__":
    args = sys.argv[1:]
    for a in args:
        f = a if a.endswith(".json") else os.path.join(RAIZ, "reels", "hechos", a + ".json")
        C = json.load(open(f))
        if C.get("listo_para_cola"):  # guion reescrito a mano: ya viene limpio
            N, malos = C, R.problemas(C["texto"], C.get("idioma") or "es", True); N.pop("listo_para_cola")
        else:
            N, malos = rehacer(C)
        if malos: print("NO PASA", N["clave"], malos); continue
        json.dump(N, open(os.path.join(RAIZ, "reels", "cola", N["clave"] + ".json"), "w"), ensure_ascii=False, indent=1)
        print("A LA COLA", N["clave"], "|", N["texto"][-90:])
