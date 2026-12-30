"""28-dic (el dueño: "si tienes horas de videos úsalas, así no sean de GTA. Pide hacer el guion de lo que tengamos"):
REGLA FIJA, sin Claude: 1) cuenta los clips libres por juego e idioma; 2) los guiones nuevos se piden solo de juegos con
clips para el reel completo; 3) un guion sin clips no se arma ni cuenta como cola: espera guardado en reels/cola y vuelve
solo cuando la despensa trae clips de su juego. No cambia el control de repetidos (fondos.elegir): solo mira antes.

    python3 motor/stock.py      cuenta cuántos guiones de la cola tienen clips y de qué juegos hay material
"""
import glob, json, math, os, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "motor"))
MINIMO = int(os.environ.get("STOCK_MINIMO", "20"))  # pedacitos libres para un reel de unos 45 s
VENDEN = ("nivelpro", "gamepassbogota", "kratox", "gpultimate", "nexseller", "mitienda")
_I = {}


def indices():
    if "I" not in _I:
        import despensa_clips
        _I["I"] = []; _I["ok"] = True
        for g in ("gta6", "varios"):
            try: _I["I"] += despensa_clips.leer_indice(g, estricto=True)
            except Exception as e: _I["ok"] = False; print("Stock: no pude leer la despensa", g, str(e)[:80])  # noqa: BLE001
    return _I["I"]


def se_sabe():
    """False si la despensa no respondió: entonces no se frena nada (la fábrica nunca se detiene por esto)."""
    indices(); return _I.get("ok", False)


def libres(juego, idioma="es", youtube=True, pagina=""):
    """Pedacitos de ESE juego que un reel de ese idioma (o de Facebook) puede usar sin repetir."""
    import despensa_clips
    return len(despensa_clips.candidatos(indices(), juego, idioma, youtube, pagina))


def necesita(C):
    """Pedacitos que pide el guion: una toma cada 2,6 s de voz, con un poco de sobra para las que el control rechaza."""
    n = len(str(C.get("texto", "")).split()); lg = C.get("idioma") or "es"
    seg = n / {"ar": 1.9, "de": 2.3}.get(lg, 2.5) + 5
    return max(MINIMO, math.ceil(seg / 2.6 * 1.2))


def tiene(C):
    """¿Este guion se puede armar hoy sin repetir fondo? 30-dic: los de ilustraciones quietas ("animado") también necesitan
    clips: el control de publicación los rechaza (23-dic) y gastaban la tanda en reels que nunca salían."""
    if C.get("animado") and os.environ.get("RESPALDO_ANIMADO", "no") == "si": return True
    import parecidos
    if not C.get("juego") and "gta6" in str(C.get("clave", "")): C = dict(C, juego="Grand Theft Auto VI")
    if not se_sabe(): return True
    if not C.get("juego"): return False  # sin juego no hay de dónde sacar clips
    return libres(C["juego"], C.get("idioma") or parecidos.idioma_de(C.get("clave", ""), C), parecidos.es_youtube(C), C.get("pagina", "")) >= necesita(C)


def tiene_archivo(f):
    try: return tiene(json.load(open(f)))
    except Exception: return True  # noqa: BLE001


def listos(patron="*.json"):
    """Guiones de la cola que sí tienen clips (los demás esperan ahí mismo, sin borrarse)."""
    return [f for f in glob.glob(os.path.join(RAIZ, "reels", "cola", patron)) if tiene_archivo(f)]


def juegos(idioma="es", youtube=True, pagina="", minimo=None):
    """Juegos con material para un reel completo, del que más tiene al que menos."""
    vistos = {}
    import fuentes
    for x in indices():
        k = fuentes.nombre_juego(x.get("juego"))
        if k and k not in vistos: vistos[k] = x["juego"]
    out = [(j, libres(j, idioma, youtube, pagina)) for j in vistos.values()]
    return [j for j, n in sorted(out, key=lambda t: -t[1]) if n >= (minimo or MINIMO + 4)]


if __name__ == "__main__":
    total = glob.glob(os.path.join(RAIZ, "reels", "cola", "*.json")); ok = listos()
    print(f"DESPENSA stock: {len(ok)} de {len(total)} guiones de la cola tienen clips; {len(indices())} pedacitos guardados")
    for lg in ("es", "ar", "en", "de"):
        J = juegos(lg); print(f"DESPENSA stock {lg}: {len(J)} juegos con material: " + ", ".join(f"{j} {libres(j, lg)}" for j in J))
    J = juegos("es", False, "nivelpro"); print("DESPENSA stock Facebook que vende: " + (", ".join(J) or "ninguno"))
