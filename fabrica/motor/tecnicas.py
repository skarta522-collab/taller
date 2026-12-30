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
VIEJA = re.compile(r'- En la segunda o tercera frase di: "Guarda este video para que no pierdas QUE_GUARDAR\."[^\n]*')
NUEVA = ('- PRIMERA PISTA ENTRE LOS SEGUNDOS 3 Y 5 (regla que manda sobre las demás): el gancho tiene de 6 a 10 palabras. La SEGUNDA frase, de 5 a 12\n'
         '  palabras, da la primera pista REAL y concreta del truco, sacada de las notas: un lugar, un objeto, un personaje, una hora o una condición\n'
         '  con su nombre. Nada de "hay un secreto" ni "pocos lo saben". Es solo la primera pista: la respuesta completa sigue al final.\n'
         '- La TERCERA frase es exactamente: "Guarda este video para que no pierdas QUE_GUARDAR." Nunca la digas antes de la primera pista.')


def _guiones(*carpetas):
    vistos = set()
    for d in carpetas:
        for x in glob.glob(os.path.join(d, "*.json")):
            if re.search(r"\.(fallo|tema_parecido|texto_malo)\.json$", x): continue
            try: C = json.load(open(x, encoding="utf-8"))
            except (OSError, ValueError): continue
            if isinstance(C, dict) and C.get("clave") not in vistos: vistos.add(C.get("clave")); yield C


def elegir(raiz, *carpetas):
    """La técnica que le toca al próximo guion de truco de YouTube, o "" si ninguna. Primero los 10 de la pista temprana;
    después rota, de la menos usada a la más usada, las que Gemini vio en 5 o más Shorts exitosos (medidor/tecnicas.json)."""
    usadas = {}
    for C in _guiones(*carpetas):
        if C.get("tecnica") and not C.get("origen"): usadas[C["tecnica"]] = usadas.get(C["tecnica"], 0) + 1   # las traducciones no cuentan aparte
    if usadas.get(PISTA, 0) < TOPE_PISTA: return PISTA
    if os.environ.get("TECNICAS", "si") != "si": return ""
    try:
        subprocess.run(["git", "-C", raiz, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, capture_output=True, timeout=60)
        leer = lambda f: json.loads(subprocess.run(["git", "-C", raiz, "show", "FETCH_HEAD:medidor/" + f], capture_output=True, text=True).stdout or "{}")
        buenas, res = leer("tecnicas.json").get("probar", []), leer("tecnicas_resultado.json")
    except Exception as e: print("Sin tabla de técnicas:", str(e)[:80]); return ""  # noqa: BLE001
    # la que no sirvió en 3 videos o más se guarda y no se usa más
    malas = {k for k, v in res.items() if isinstance(v, dict) and v.get("videos", 0) >= 3 and v.get("nota", 1) < 0.8}
    L = [k for k in buenas if k in LISTA and LISTA[k][1] and k not in malas]
    return min(L, key=lambda k: (usadas.get(k, 0), L.index(k))) if L else ""


def poner(reglas, tecnica):
    """Reglas del guion con la técnica puesta. Si no se puede poner, las devuelve iguales."""
    if tecnica == PISTA: return VIEJA.sub(lambda m: NUEVA, reglas, count=1)
    if tecnica in LISTA and LISTA[tecnica][1]: return reglas + "\n\nTÉCNICA DE ESTE GUION (una sola; si choca con una regla de arriba, manda la regla): " + LISTA[tecnica][1]
    return reglas


def problema(texto, tecnica):
    """"" si el guion cumple la pista temprana, o qué falla. A 2,6 palabras por segundo, 6 a 13 palabras de gancho son de 3 a 5 segundos."""
    if tecnica != PISTA: return ""
    F = [len(re.findall(r"\w+", f)) for f in re.split(r"(?<=[.!?…])\s+", texto.strip())]
    T = re.split(r"(?<=[.!?…])\s+", texto.strip())
    i = next((n for n, f in enumerate(T) if f.lstrip("¡¿ ").startswith("Guarda")), None)
    if i is None: return "falta «Guarda este video»"
    if i < 2: return "«Guarda este video» sale antes de la primera pista"
    if i > 3: return "«Guarda este video» sale tarde"
    if not 6 <= F[0] <= 13: return f"el gancho tiene {F[0]} palabras y la pista no cae entre los segundos 3 y 5"
    if sum(F[1:i]) > 16: return "la primera pista es muy larga"
    pista = " ".join(T[1:i])
    if re.search(r"(hay un secreto|pocos (lo )?saben|casi nadie|no te imaginas|algo que no)", pista, re.I): return "la primera pista no dice nada concreto"
    return ""
