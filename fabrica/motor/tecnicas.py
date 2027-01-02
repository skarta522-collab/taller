"""LISTA CERRADA de técnicas de Shorts.
La usan dos programas: calidad/ojo_nocturno.py (Gemini marca cuáles ve en cada Short) y motor/piloto.py (cada guion prueba
UNA y la anota en "tecnica"). Las recetas son nuestras: de un video ajeno nunca pasa al guion una frase, solo un nombre de
esta lista y cuántas veces se vio. Para volver atrás: TECNICAS=no y TOPE_PISTA_S3=0."""
import glob, json, os, re, subprocess

# nombre: (cómo la reconoce Gemini, receta para el guion o "" si es solo de imagen)
LISTA = {
    "resultado_primero": ("en el primer segundo ya se ve o se dice el premio o resultado logrado, y después cuenta cómo",
                          "La primera frase muestra el premio ya conseguido; el resto cuenta el camino. No digas cómo se logra hasta el final."),
    "cifra_concreta": ("la primera frase trae un número concreto (dinero, segundos, cantidad)",
                       "La primera frase lleva una cifra concreta que salga en las notas. Si las notas no traen cifras, no la inventes: usa el objeto exacto."),
    "error_comun": ("dice que la mayoría lo hace mal o se lo salta",
                    "La primera frase señala lo que casi todos los jugadores pasan de largo en ese lugar, sin insultar ni inventar porcentajes."),
    "reto": ("reta al que mira a hacerlo, encontrarlo o aguantar hasta algo",
             "Reta al jugador con algo que pueda hacer hoy en el juego; la respuesta del final es cómo se supera."),
    "contraste": ("compara dos cosas: antes y después, fácil y difícil, pobre y rico",
                  "Pon frente a frente dos situaciones del mismo juego en las dos primeras frases, y al final di qué hace la diferencia."),
    "peligro": ("hay un peligro o una pérdida posible desde el comienzo",
                "Abre con lo que el jugador puede perder si no conoce el truco, y resuélvelo al final."),
    "pasos_contados": ("anuncia cuántos pasos o cosas son y los va contando",
                       "Di en la segunda frase cuántos pasos son y cuéntalos en orden; el último es el que da el premio."),
    "dato_escalonado": ("cada dato es más sorprendente que el anterior",
                        "Ordena los datos de menor a mayor sorpresa: cada frase nueva supera a la anterior."),
    "falso_final": ("parece que terminó y sale algo más",
                    "Justo antes de la respuesta parece que ya se acabó, y entonces falta una condición más."),
    "bucle": ("la última frase conecta con la primera y se puede ver otra vez seguido",
              "La última frase antes del cierre retoma una palabra o imagen de la primera, para que den ganas de verlo otra vez."),
    "pregunta_abierta": ("hace una pregunta al comienzo y la responde al final",
                         "La segunda frase deja una pregunta clara y la respuesta sale solo al final."),
    # solo de imagen o sonido: se cuentan, pero no cambian el texto del guion
    "prueba_en_pantalla": ("se ve dentro del juego que el truco funciona de verdad", ""),
    "corte_brusco": ("hay un cambio fuerte de imagen o de sonido antes del segundo 3", ""),
    "acercamiento": ("acerca la imagen al objeto en el momento en que lo nombra", ""),
    "pausa_antes_de_revelar": ("hay silencio o pausa justo antes de la respuesta", ""),
}
MIN_VIDEOS = 5          # una vez es casualidad: con 5 videos o más se prueba
TOPE_PISTA = int(os.environ.get("TOPE_PISTA_S3", "10"))   # primera pista entre los segundos 3 y 5 en los próximos 10
PISTA = "pista_s3"
YOUTUBE = ("secretosgamer", "gta6es", "gta6secrets", "gta6de", "gta6ar")


def _guiones(*carpetas):
    vistos = set()
    for d in carpetas:
        for x in glob.glob(os.path.join(d, "*.json")):
            if re.search(r"\.(fallo|tema_parecido|texto_malo)\.json$", x): continue
            try: C = json.load(open(x, encoding="utf-8"))
            except (OSError, ValueError): continue
            if isinstance(C, dict) and C.get("clave") not in vistos: vistos.add(C.get("clave")); yield C


def elegir(raiz, *carpetas):
    """La técnica que le toca al próximo guion NUEVO de truco de YouTube, o "" si ninguna. Mientras falten guiones de la prueba de
    la pista temprana (esa se pone al armar, con poner_pista), ninguna: un solo cambio por guion. Después rota, de la menos usada
    a la más usada, las que Gemini vio en 5 o más Shorts exitosos (medidor/tecnicas.json)."""
    usadas = contar(*carpetas)
    if usadas.get(PISTA, 0) < TOPE_PISTA or os.environ.get("TECNICAS", "si") != "si": return ""
    try:
        subprocess.run(["git", "-C", raiz, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, capture_output=True, timeout=60)
        leer = lambda f: json.loads(subprocess.run(["git", "-C", raiz, "show", "FETCH_HEAD:medidor/" + f], capture_output=True, text=True).stdout or "{}")
        buenas, res = leer("tecnicas.json").get("probar", []), leer("tecnicas_resultado.json")
    except Exception as e: print("Sin tabla de técnicas:", str(e)[:80]); return ""  # noqa: BLE001
    # la que no sirvió en 3 videos o más se guarda y no se usa más
    malas = {k for k, v in res.items() if isinstance(v, dict) and v.get("videos", 0) >= 3 and v.get("nota", 1) < 0.8}
    L = [k for k in buenas if k in LISTA and LISTA[k][1] and k not in malas]
    return min(L, key=lambda k: (usadas.get(k, 0), L.index(k))) if L else ""


def contar(*carpetas):
    n = {}
    for C in _guiones(*carpetas):
        if C.get("tecnica"): n[C["tecnica"]] = n.get(C["tecnica"], 0) + 1
    return n


def receta(tecnica):
    """Lo que se agrega al pedido del guion."""
    if not LISTA.get(tecnica, ("", ""))[1]: return ""
    return "\n\nTÉCNICA DE ESTE GUION (una sola; si choca con una regla de arriba, manda la regla): " + LISTA[tecnica][1]


# ---------- primera pista entre los segundos 3 y 5 ----------
# Se pone al ARMAR, sobre un guion que ya pasó sus revisiones, y sin IA: el primer paso concreto del truco, que iba después de
# "Guarda este video", pasa a ir antes. Gancho + primera pista + "Guarda este video" + lo demás igual. No se escribe ni se inventa
# nada. (1-ene-2027: pedirle la frase a la IA gratis daba frases torcidas, copiadas o en otro idioma.) Si el guion no da, sale como estaba.
RITMO = {"ar": 1.7, "de": 2.2}   # palabras por segundo, medidas con las voces reales; las demás, 2,6
VAGO = re.compile(r"secreto|pocos (lo )?saben|casi nadie|no te imaginas|la mayor[ií]a|nobody|few (people|players)|secret|most players|kaum jemand|geheimnis|die meisten|سر |معظم", re.I)
_lim = lambda w: w.strip("¿?¡!.,:;…\"«»()“”„؟،؛-–")
_frases = lambda t: [f for f in re.split(r"(?<=[.!?…؟])\s+", t.strip()) if f]
_n = lambda f: len([w for w in f.split() if _lim(w)])
_plano = lambda x: x[0] if isinstance(x, list) else x


def _orden(C):
    """Nuevo orden de las frases para que la pista caiga a tiempo, o None si el guion no da."""
    F = _frases(C.get("texto", "")); r = RITMO.get(C.get("idioma"), 2.6)
    gp, rp = _plano(C.get("palabra_guarda") or "Guarda"), _plano(C.get("palabra_revelacion") or "Mira")
    ig = next((i for i, f in enumerate(F) if i and _lim(f.split()[0]) == _lim(gp)), None)
    ir = next((i for i, f in enumerate(F) if rp in [_lim(w) for w in f.split()]), None)
    if ig != 1 or ir is None or ir < 4: return None   # solo el caso claro: gancho, "Guarda", pasos, respuesta
    h, p = _n(F[0]), F[2]
    if h < 3 or h / r > 5: return None                # el gancho se come los 5 segundos
    if not 4 <= _n(p) <= 15 or (h + _n(p)) / r > 11: return None
    if re.search(r"[?؟:]", p) or VAGO.search(p): return None
    W = [_lim(w) for w in p.split()]
    if not any(re.search(r"\d", w) or len(w) >= 6 or (i and w[:1].isupper()) for i, w in enumerate(W)): return None   # algo con nombre
    return F, [0, 2, 1] + list(range(3, len(F)))


def poner_pista(C):
    """Copia del guion con la primera pista antes de "Guarda este video", o None."""
    r = _orden(C)
    if not r: return None
    F, orden = r; N = json.loads(json.dumps(C))
    N.update(texto=" ".join(F[i] for i in orden), texto_sin_pista=C["texto"], primera_pista=F[2], tecnica=PISTA)
    return _mover(N, F, orden)


def _mover(N, F, orden):
    """Las marcas del video son «la palabra X, la vez n»: si cambia el orden de las frases, se corrige la n."""
    viejo = [(i, j, _lim(w)) for i, f in enumerate(F) for j, w in enumerate(f.split())]
    nuevo = [(i, j, _lim(w)) for i in orden for j, w in enumerate(F[i].split())]
    def nueva(x):
        w, n = x if isinstance(x, list) else (x, 1)
        sitios = [(i, j) for i, j, t in viejo if t == w]
        if not isinstance(w, str) or len(sitios) < n: return x
        m = [(i, j) for i, j, t in nuevo if t == w].index(sitios[n - 1]) + 1
        return x if m == n else [w, m]
    for k, otro in (("palabra_guarda", "Guarda"), ("palabra_revelacion", "Mira"), ("palabra_cierre", "Juega")):
        if N.get(k) or k != "palabra_cierre": N[k] = nueva(N.get(k) or otro)
    for L, claves in ((N.get("tarjetas"), ("desde", "hasta")), (N.get("escenas"), ("palabra",)), (N.get("animado"), ("palabra",)), ([N.get("mapa")], ("desde", "hasta")),
                      (N.get("imagenes"), ("desde", "hasta", "palabra")), (N.get("momentos"), ("desde", "hasta", "palabra"))):
        for x in L if isinstance(L, list) else []:
            for k in claves if isinstance(x, dict) else ():
                if x.get(k) and x[k] != "cierre": x[k] = nueva(x[k])
    return N


def toca_pista(C, pagina, *carpetas):
    return bool(TOPE_PISTA > 0 and C.get("tipo") == "truco" and pagina in YOUTUBE and not C.get("tecnica") and not C.get("experimento") and _orden(C)
            and C.get("idioma") in (None, "", "es", "en", "de", "ar") and contar(*carpetas).get(PISTA, 0) < TOPE_PISTA)
