# Piloto automático: cada día hace UN reel sin Claude.
# 1) Toma el siguiente guion de reels/cola/ (orden alfabético).
# 2) Si la cola está vacía y hay clave de Gemini (secreto GEMINI_API_KEY), Gemini escribe el guion
#    con el siguiente tema de temas/temas.json que tenga video.
# 3) Hace el reel con motor/hacer_reel.py, mueve el guion a reels/hechos/ y deja el texto para publicar.
# Publicar NO es automático: el video llega al celular para que tú lo revises y lo subas.
import json, os, sys, glob, re, shutil, subprocess, time, http.client, urllib.error, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLA, HECHOS, TEMAS = (os.path.join(RAIZ, x) for x in ("reels/cola", "reels/hechos", "temas/temas.json"))
RESERVA = os.path.join(RAIZ, "reels", "reserva")  # 17-dic: guiones escritos por Claude que solo se usan si Gemini falla y la cola está vacía

REGLAS = """Eres el guionista de Nivel Pro (Colombia). Escribe el guion de un reel vertical de 20 a 60 segundos (tú decides según lo que necesite el truco),
narrado por una voz latina, que enseña un truco o secreto REAL de un videojuego para que la gente guarde el video y lo haga después.
Reglas:
- Español latino sencillo y con energía. La primera frase es el gancho: máximo 8 palabras, se dice en menos de 2 segundos y
  abre una duda que solo se resuelve al final (la gente hoy se va a los 4 segundos: el gancho tiene que retenerla).
  Sin saludos ni presentaciones: arranca directo con lo más impactante.
  Varía el gancho de un reel a otro. GANCHOS_RECIENTES
METODO
- En la segunda o tercera frase di: "Guarda este video para que no pierdas QUE_GUARDAR." (lo que se pierde se adapta a este truco).
- Explica el truco paso a paso, en el orden en que se hace: qué hacer, dónde, a qué hora o en qué momento, y qué se necesita
  (botón, objeto, nivel, estado del personaje). Frases cortas, una acción por frase.
- Una frase de revelación que empiece con la palabra "Mira" (ej. "Mira lo que pasa.").
- Termina exactamente con: "Juega los mejores juegos en tu consola o PC. Escríbenos al WhatsApp."
- Nunca digas precios, "suscripción", Xbox ni Game Pass. Usa SOLO lo que digan las notas: nunca inventes lugares, horas, botones ni resultados.
- Largo según el contenido: truco simple 50-75 palabras; truco con pasos o varias partes hasta 150 palabras. Nunca menos de 45
  (menos de 10 segundos no paga). Ritmo rápido, sin relleno: cada frase deja con ganas de la siguiente.
Devuelve SOLO JSON con estas claves:
 "titulo": título corto (máx 5 palabras),
 "texto": el guion completo,
 "tarjetas": lista de 3 a 6 APOYOS VISUALES que salen en pantalla mientras la voz los dice, los que este truco necesite
   (no siempre un mapa: puede ser el lugar, la hora, el botón, el objeto, el momento o el estado). Cada uno es
   {"texto": máx 5 palabras que empiecen con DÓNDE:, HORA:, BOTÓN:, NECESITAS:, CUÁNDO:, ESTADO: o PASO 1:, PASO 2:…,
    "desde": UNA palabra exacta del guion donde aparece, "hasta": UNA palabra exacta del guion, posterior, donde desaparece},
 "publicacion": texto para la publicación: EMPIEZA con una pregunta corta que dé curiosidad, luego 1 frase con 1 emoji + "Guarda este video para que no pierdas ...", y AL FINAL "Truco: " y el crédito si las notas lo dan + 4 hashtags)."""

# 20-dic (pedido del dueño: método del video https://youtu.be/TPDYXvPwMk8, el mismo que ya usa Errocode):
# 1) la primera frase deja una pregunta con una ESCENA rara, curiosa o preocupante (nada de "¿sabías que...?" ni datos de enciclopedia);
# 2) el guion se escribe al revés: primero la respuesta y después el gancho; la respuesta va al final;
# 3) algo nuevo cada 10 a 15 segundos y una última puerta justo antes de la respuesta. Si no cumple el orden, se rechaza.
METODO = """- MÉTODO OBLIGATORIO (en este orden de trabajo):
  a) PRIMERO decide la RESPUESTA (dónde está, cómo se hace, qué se consigue o el remate de la historia) y escríbela en "respuesta".
  b) DESPUÉS escribe el gancho: la primera frase es una ESCENA rara, curiosa o preocupante que deja una pregunta en la cabeza
     (ej. "Un barco hundido brilla bajo el agua de noche.", "Este policía no te persigue: te espera."). PROHIBIDO empezar con
     "¿Sabías", "Sabías", "Casi nadie sabe", "¿Recuerdas", "Hoy te" o un dato de enciclopedia (fechas, ventas, récords).
  c) Cada 25 a 35 palabras (10 a 15 segundos) entra algo NUEVO que complica la historia (un peligro, una condición, un
     detalle que no cuadra). Justo antes de la respuesta abre una ÚLTIMA PUERTA ("Pero hay un detalle...", "Y falta lo mejor...").
  d) La RESPUESTA va al final: la frase de revelación con "Mira" y la respuesta salen en el último tercio, justo antes del cierre.
     Nunca la digas antes: la gente desliza cuando ya sabe la respuesta.
  Devuelve además "respuesta" (1 frase) y "giros": lista de 2 a 4 trozos EXACTOS del guion (3 a 6 palabras cada uno),
  en orden, donde empieza cada novedad; el último es la última puerta."""

def cumple_metodo(g, cierre):
    """20-dic: revisa que el guion siga el orden del método. Devuelve "" si cumple, o el problema."""
    texto = g.get("texto", ""); W = palabras(texto)
    primera = re.split(r"(?<=[.!?])\s+", texto.strip())[0].lower().lstrip("¿¡ ")
    if re.match(r"(sab[ií]as|casi nadie sabe|recuerdas|hoy te|en este video)", primera): return "el gancho empieza con una fórmula prohibida"
    fin = len(W) - len(palabras(cierre)) if cierre and cierre in texto else len(W)
    if "Mira" not in W: return "falta la revelación con Mira"
    if W.index("Mira") < fin * 0.55: return "la respuesta sale muy temprano"
    giros = [x for x in g.get("giros", []) if isinstance(x, str) and x.strip()]
    pos = []
    for x in giros:
        i = texto.lower().find(x.lower().strip(" .,!¿?"))
        if i < 0: return "un giro no está en el guion"
        pos.append(len(palabras(texto[:i])))
    if not pos:  # 20-dic: las IA de respaldo a veces no devuelven "giros": se revisa por frases (una frase nueva cada 15 s)
        pos = [len(palabras(texto[:m.start()])) for m in re.finditer(r"(?<=[.!?…])\s+", texto)]
        pos = [p for p in pos if 0 < p < W.index("Mira")]
        if len(pos) < 3: return "faltan giros (algo nuevo cada 10-15 s)"
    if len(pos) < 2: return "faltan giros (algo nuevo cada 10-15 s)"
    if pos != sorted(pos): return "los giros no van en orden"
    marcas = [0] + pos + [W.index("Mira")]
    if max(b - a for a, b in zip(marcas, marcas[1:])) > 42: return "pasan más de 15 segundos sin algo nuevo"
    return ""

_MODELOS = []
_AVISO_CUPO = set()

# Páginas de destino. Cada reel va a UNA página, con su cierre. Se reparten en rotación (variable PAGINAS_ROTACION).
CIERRE_VOZ = "Juega los mejores juegos en tu consola o PC. Escríbenos al WhatsApp."
PAGINAS = {
    "nivelpro": {"nombre": "Nivel Pro", "voz_cierre": CIERRE_VOZ, "logo": "logo_np.png",
                 "cierre": ["SÍGUENOS PARA MÁS", "CIENTOS DE JUEGOS\\NEN TU CONSOLA O PC", "ESCRÍBENOS AL WHATSAPP",
                            "320 279 9422", "ACTIVADO EN MINUTOS · GARANTÍA Y SOPORTE"]},
    "gamepassbogota": {"nombre": "Game pass bogota", "voz_cierre": CIERRE_VOZ, "logo": "vacio.png",
                       "cierre": ["SÍGUENOS PARA MÁS", "CIENTOS DE JUEGOS\\NEN TU CONSOLA O PC", "ESCRÍBENOS AL WHATSAPP", "322 471 3455"]},
    # 17-dic: Kratox también necesita seguidores; usa el WhatsApp 320 de Game pass colombia (su sí 2:40 pm)
    "kratox": {"nombre": "Kratox Games", "voz_cierre": "Juega los mejores juegos en Kratox Games. Síguenos y escríbenos al WhatsApp.",
               "logo": "vacio.png", "cierre": ["SÍGUENOS PARA MÁS JUEGOS", "ENCUÉNTRALOS EN\\NKRATOX GAMES", "ESCRÍBENOS AL WHATSAPP",
                                               "320 279 9422", "Y VISITA NUESTRA PÁGINA"]},
}
# 19-dic: canales de YouTube por idioma. Solo usan guiones ya traducidos (nunca escriben uno nuevo en español).
IDIOMAS = {"gta6secrets": ["SUBSCRIBE FOR MORE", "GTA 6 SECRETS EVERY DAY", "SUBSCRIBE", "", "NEW TRICKS EVERY DAY"],
           "gta6de": ["ABONNIEREN FÜR MEHR", "JEDEN TAG NEUE GTA 6 GEHEIMNISSE", "ABONNIEREN", "", "NEUE TRICKS JEDEN TAG"],
           "gta6ar": ["اشترك للمزيد", "أسرار GTA 6 كل يوم", "اشترك", "", "خدع جديدة كل يوم"]}
for _p, _c in IDIOMAS.items(): PAGINAS[_p] = {"nombre": _p, "voz_cierre": "", "logo": "vacio.png", "cierre": _c}
PAGINAS["gpultimate"] = dict(PAGINAS["nivelpro"], nombre="Colombia game pass Ultimate", logo="vacio.png")
# 20-dic: Nexseller y Mi Tiendita Digital reciben reels PROPIOS (las copias del mismo reel en otra página de Meta no se ven)
for _p, _n in (("nexseller", "Nexseller"), ("mitienda", "Mi Tiendita Digital")):
    PAGINAS[_p] = {"nombre": _n, "voz_cierre": "Síguenos para más juegos y trucos.", "logo": "vacio.png",
                   "cierre": ["SÍGUENOS PARA MÁS", "TRUCOS Y JUEGOS\\NTODOS LOS DÍAS", "SÍGUENOS", "", "NUEVO CONTENIDO CADA DÍA"]}
# 19-dic: Secretos Gamer (YouTube, en español): no va a Facebook; recibe todo lo demás.
# 21-dic (el dueño: "Ese de aprender inglés con GTA no es que me haya gustado mucho"): NO hacer más el formato
# "aprender inglés con videojuegos"; esos turnos van a trucos e historias. FORMATOS_PROHIBIDOS lo bloquea en la cola.
FORMATOS_PROHIBIDOS = ("ingles_", "learn_", "aprende_ingles")
PAGINAS["secretosgamer"] = {"nombre": "Secretos Gamer", "voz_cierre": "Suscríbete a Secretos Gamer para más.", "logo": "vacio.png",
                            "cierre": ["SUSCRÍBETE A SECRETOS GAMER", "TRUCOS Y SECRETOS\\NDE TODOS LOS JUEGOS", "SUSCRÍBETE", "", "VIDEOS NUEVOS CADA DÍA"]}

# 23-dic: Secretos de GTA 6 (YouTube, español, solo GTA 6). No va a Facebook; no comparte tomas con Secretos Gamer.
PAGINAS["gta6es"] = {"nombre": "Secretos de GTA 6", "voz_cierre": "Suscríbete a Secretos de GTA 6 para más.", "logo": "vacio.png",
                     "cierre": ["SUSCRÍBETE A SECRETOS DE GTA 6", "TRUCOS Y SECRETOS\\NDE GTA 6", "SUSCRÍBETE", "", "VIDEOS NUEVOS CADA DÍA"]}
_SIN_GTA = [os.environ.get("SIN_GTA") == "si"]  # 23-dic: si ya no queda GTA 6 libre, la corrida pasa a otros juegos grandes
_es_gta = lambda C: "grand theft auto vi" in str(C.get("juego", "")).lower() or "gta6" in C.get("clave", "") or "grand_theft_auto_vi" in C.get("clave", "")

def poner_whatsapp():
    """Agrega al cierre el número del botón de WhatsApp de cada página (lo lee publicar.py desde Facebook)."""
    try:
        subprocess.run(["git", "-C", RAIZ, "fetch", "-q", "--depth", "1", "origin", "videos"], check=True, timeout=60)
        txt = subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:whatsapp_paginas.json"], capture_output=True, text=True).stdout
        for k, num in (json.loads(txt) if txt.strip() else {}).items():
            if k in PAGINAS and len(PAGINAS[k]["cierre"]) == 3 and "WHATSAPP" in " ".join(PAGINAS[k]["cierre"]):  # solo si no tiene número
                d = re.sub(r"\D", "", num)
                d = d[2:] if d.startswith("57") and len(d) == 12 else d
                PAGINAS[k]["cierre"] = PAGINAS[k]["cierre"][:3] + [f"{d[:3]} {d[3:6]} {d[6:]}" if len(d) == 10 else num]
    except Exception as e:  # noqa: BLE001
        print("Sin números de WhatsApp de las páginas:", str(e)[:120])

# 23-dic: cada corrida empezaba la rotación en nivelpro; con 3 reels por corrida, gpultimate, Nexseller y Mi Tiendita
# casi nunca recibían (0 reels hechos para Nexseller y Mi Tiendita). Ahora el arranque cambia cada hora.
_ROT0 = int(time.time() // 3600)
ROTACION = [x.strip() for x in (os.environ.get("PAGINAS_ROTACION") or "nivelpro,gamepassbogota,kratox,gpultimate,nexseller,mitienda,gta6secrets,gta6de,gta6ar,secretosgamer").split(",") if x.strip() in PAGINAS] or ["nivelpro"]
REGLAS_HISTORIA = """Eres el guionista de Nivel Pro (Colombia). Escribe el guion de un reel vertical de 30 a 40 segundos,
narrado por una voz latina, que cuenta la historia de un videojuego sobre su tráiler oficial (cinemáticas).
Reglas:
- Español latino sencillo, tono épico y con suspenso.
- Abre con un gancho de máximo 8 palabras (menos de 2 segundos) que PROMETA algo concreto en el primer segundo:
  un dato o récord ("El tráiler que rompió todos los récords"), un secreto ("Nadie vio este detalle de..."), una pregunta
  que se responde al final ("¿Sabías por qué...?") o "La historia que no te han contado de...". NO uses "¿Recuerdas cuando...?"
  (18-dic, pedido del dueño: la gente se iba a los 3 segundos). Sin saludos: directo, y guarda lo más sorprendente para el final.
  GANCHOS_RECIENTES
METODO
- Cuenta de qué trata: quién es el protagonista, qué está en juego y qué lo hace especial. Usa SOLO lo que digan las notas.
- Una frase de revelación que empiece con la palabra "Mira" (ej. "Mira lo que le espera.").
- Termina exactamente con: "Juega los mejores juegos en tu consola o PC. Escríbenos al WhatsApp."
- Nunca digas precios, "suscripción", Xbox ni Game Pass. Nunca inventes datos que no estén en las notas.
- Entre 65 y 90 palabras. Ritmo rápido, sin relleno.
Devuelve SOLO JSON con estas claves:
 "titulo": título corto (máx 5 palabras),
 "texto": el guion completo,
 "tarjetas": lista de 3 a 5 objetos {"texto": máx 5 palabras, "desde": UNA palabra exacta del guion donde aparece, "hasta": UNA palabra exacta del guion, posterior, donde desaparece},
 "publicacion": texto para la publicación: EMPIEZA con una pregunta corta que dé curiosidad, luego 1 frase con 1 emoji, y AL FINAL el crédito del tráiler + 4 hashtags sin nombrar Game Pass ni Xbox)."""

class LlaveMala(Exception):
    """La llave no sirve para el plan gratis (permiso negado o llave inválida): no se insiste con ella en esta corrida."""

_LLAVES_MALAS, _TURNO, _MODELOS_POR = set(), [0], {}

# 19-dic (pedido del dueño: "empieza usando las mejores y mientras se van acabando pasas a las otras"):
# la fábrica prueba las IA de la MEJOR a la de menos calidad, y baja a la siguiente solo cuando una se acaba o falla.
# Orden inicial por calidad para guiones en español (rankings públicos de dic-2026 y pruebas propias):
#   1 Gemini Flash (el más nuevo)  2 OpenRouter gratis (GLM 5.3, Nemotron 3 Ultra; su "openrouter/free" elige solo el mejor libre)
#   3 GLM 4.5 Flash de Z.ai  4 Gemini Flash-Lite  5 Gemma (la más grande)  6 SambaNova (si hay llave)
# El medidor reordena solo con lo que funciona de verdad (medidor/ia_orden.json en la rama datos-medidor).
CADENA_DEFECTO = ["gemini_flash", "openrouter", "glm", "gemini_lite", "gemma", "cloudflare", "sambanova", "groq"]
_IA_ULTIMA, _CADENA = [""], []
CONTEO = {"armados": 0, "hechos": 0, "antes": 0, "terminados_rechazados": 0, "causas": {}}  # 23-dic: número diario (temas/conteo_armado/)
def anotar_causa(c): CONTEO["causas"][c] = CONTEO["causas"].get(c, 0) + 1  # 28-dic: por qué no salió cada reel (lo lee respaldos.py)

def cadena():
    if _CADENA: return _CADENA
    orden = [x.strip() for x in os.environ.get("IA_ORDEN", "").split(",") if x.strip()]
    if not orden:
        try:
            subprocess.run(["git", "-C", RAIZ, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, capture_output=True, timeout=60)
            orden = json.loads(subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/ia_orden.json"], capture_output=True, text=True, check=True).stdout).get("orden", [])
        except Exception: orden = []  # noqa: BLE001
    _CADENA.extend([x for x in orden if x in CADENA_DEFECTO] + [x for x in CADENA_DEFECTO if x not in orden])
    # 21-dic (prueba real): cuando Gemini Flash se queda sin cupo, Flash-Lite y Gemma de la misma llave siguen
    # respondiendo; OpenRouter y GLM gratis se agotan antes. Lite va justo después de Flash.
    if "gemini_flash" in _CADENA and "gemini_lite" in _CADENA:
        _CADENA.remove("gemini_lite"); _CADENA.insert(_CADENA.index("gemini_flash") + 1, "gemini_lite")
    print("Orden de las IA:", " > ".join(_CADENA)); return _CADENA

FILTROS = {"gemini_flash": lambda m: "gemma" not in m and "lite" not in m, "gemini_lite": lambda m: "lite" in m, "gemma": lambda m: "gemma" in m}
RESPALDOS = {"openrouter": "OPENROUTER_API_KEY", "glm": "GLM_API_KEY", "sambanova": "SAMBANOVA_API_KEY", "groq": "GROQ_API_KEY", "cloudflare": "CLOUDFLARE_AI_TOKEN"}

def gemini(prompt):
    """Pide un guion (JSON) a la mejor IA disponible, siguiendo la cadena. Guarda en _IA_ULTIMA cuál respondió."""
    error = None
    for nivel in cadena():
        try:
            r = _gemini_llaves(prompt, FILTROS[nivel]) if nivel in FILTROS else respaldo_ia(prompt, RESPALDOS.get(nivel))
        except Exception as e:  # noqa: BLE001
            error = e; print("IA", nivel, "falló:", type(e).__name__, str(e)[:100]); continue
        if r is not None:
            if not _IA_ULTIMA[0].startswith(nivel): _IA_ULTIMA[0] = nivel
            return r
    if error: raise error
    return None

def _gemini_llaves(prompt, filtro=None):
    """17-dic: dos llaves gratis (GEMINI_API_KEY y GEMINI_API_KEY_2) se turnan una llamada cada una, así rinde el doble.
    Si una falla, se queda sin cupo o no responde, sigue la otra. Una llave que Google rechaza se deja de usar en la corrida."""
    # 21-dic: la llave 2 dice 403 desde el 20-dic (sin plan gratis): fuera de la cadena salvo USAR_GEMINI_2=si
    llaves = [(n, k) for n, k in (("1", os.environ.get("GEMINI_API_KEY", "").strip()), ("2", os.environ.get("GEMINI_API_KEY_2", "").strip() if os.environ.get("USAR_GEMINI_2") == "si" else ""))
              if k and k not in _LLAVES_MALAS]
    if not llaves: return None
    i = _TURNO[0] % len(llaves); _TURNO[0] += 1
    error = None
    for n, k in llaves[i:] + llaves[:i]:
        try:
            r = _gemini(prompt, k, filtro)
            if r is not None: return r
        except LlaveMala as e:
            _LLAVES_MALAS.add(k); error = e; print("Llave", n, "de Gemini no sirve en el plan gratis, la dejo esta corrida:", str(e)[:160])
        except Exception as e:  # noqa: BLE001
            error = e; print("Llave", n, "de Gemini falló (", type(e).__name__, str(e)[:100], "): pruebo la otra si hay")
    if error: raise error
    return None

_RESPALDO_MALO = set()
def respaldo_ia(prompt, solo=None):
    """19-dic: IA de respaldo gratis cuando Gemini (y Gemma) no responden: Groq (GROQ_API_KEY) y GLM de Z.ai (GLM_API_KEY).
    Hablan el formato de OpenAI. Solo se usan si el dueño guardó la llave como secreto; si no, no pasa nada."""
    def pedir(url, llave, modelo):
        cuerpo = {"model": modelo, "temperature": 0.8, "messages": [{"role": "user", "content": prompt + "\n\nResponde SOLO con el JSON, sin texto antes ni después."}]}
        req = urllib.request.Request(url, json.dumps(cuerpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + llave, "User-Agent": "fabrica-reels"})
        t = json.load(urllib.request.urlopen(req, timeout=90))["choices"][0]["message"]["content"]
        t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
        i = min([x for x in (t.find("{"), t.find("[")) if x >= 0] or [0]); j = max(t.rfind("}"), t.rfind("]"))
        return json.loads(t[i:j + 1])
    opciones = [("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions",
                 [os.environ.get("GROQ_MODELO", "")] + ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "qwen/qwen3-32b"]),
                # 19-dic prueba real: glm-4.5-flash y glm-4.6v-flash responden gratis; 4.7-flash a veces dice "saturado"; 5.3 es de pago
                ("GLM_API_KEY", "https://api.z.ai/api/paas/v4/chat/completions",
                 [os.environ.get("GLM_MODELO", "")] + ["glm-4.5-flash", "glm-4.6v-flash", "glm-4.7-flash"]),
                # GitHub Models se probó el 19-dic: ya no responde (solo devuelve "OK"); no se usa
                ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions",  # EE. UU., modelos gratis (:free), sin tarjeta
                 [os.environ.get("OPENROUTER_MODELO", "")] + ["z-ai/glm-5.3:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "openrouter/free"]),
                # 23-dic: Cloudflare Workers AI (ya conectado para imágenes; plan gratis 10.000 neurons/día, no cobra):
                # respaldo de texto cuando Gemini, OpenRouter y GLM se quedan sin cupo (tandas en inglés, alemán y árabe vacías)
                ("CLOUDFLARE_AI_TOKEN", "https://api.cloudflare.com/client/v4/accounts/" + os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip() + "/ai/v1/chat/completions",
                 [os.environ.get("CLOUDFLARE_MODELO_TEXTO", "")] + ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-4-scout-17b-16e-instruct", "@cf/qwen/qwen3-30b-a3b-fp8"]),
                ("SAMBANOVA_API_KEY", "https://api.sambanova.ai/v1/chat/completions",  # EE. UU., nivel gratis, sin tarjeta
                 [os.environ.get("SAMBANOVA_MODELO", "")] + ["Meta-Llama-3.3-70B-Instruct", "gpt-oss-120b", "DeepSeek-V3.1"])]
    for nombre, url, modelos in opciones:
        if solo and nombre != solo: continue
        llave = os.environ.get(nombre, "").strip()
        if not llave: continue
        if nombre == "CLOUDFLARE_AI_TOKEN":
            if not os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(): continue
            try:  # freno al cupo gratis (temas/recursos.json), compartido con las imágenes
                sys.path.insert(0, os.path.join(RAIZ, "motor")); import recursos
                if not recursos.puede("cloudflare_texto"): print("Cloudflare texto: cupo del día casi lleno"); continue
                recursos.contar("cloudflare_texto")
            except Exception: pass  # noqa: BLE001
        for m in [x for x in modelos if x]:
            if (nombre, m) in _RESPALDO_MALO: continue
            try:
                r = pedir(url, llave, m); print("Respaldo de IA usado:", nombre.split("_")[0], m)
                _IA_ULTIMA[0] = {"OPENROUTER_API_KEY": "openrouter", "GLM_API_KEY": "glm", "SAMBANOVA_API_KEY": "sambanova", "CLOUDFLARE_AI_TOKEN": "cloudflare"}.get(nombre, nombre) + ":" + m
                return r
            except urllib.error.HTTPError as e:
                cuerpo_e = ""
                try: cuerpo_e = e.read().decode(errors="ignore")[:400]
                except Exception: pass  # noqa: BLE001
                print("Respaldo", nombre.split("_")[0], m, "respondió", e.code)
                if e.code in (400, 404): _RESPALDO_MALO.add((nombre, m))
                if e.code in (401, 403): break
                # 21-dic: cupo del día agotado (OpenRouter "free-models-per-day") o saldo (GLM 1113): no reintentar en esta corrida
                if e.code == 429 and any(x in cuerpo_e for x in ("per-day", "per day", "1113", "balance")):
                    for mm in modelos: _RESPALDO_MALO.add((nombre, mm))
                    break
            except Exception as e:  # noqa: BLE001
                print("Respaldo", nombre.split("_")[0], m, "falló:", str(e)[:100])
    return None

def _gemini(prompt, clave, filtro=None):
    if not clave: return None
    _MODELOS = _MODELOS_POR.setdefault(clave, [])  # cada llave lleva su propia lista (el cupo es por llave)
    if not _MODELOS:  # el nombre del modelo cambia con el tiempo: se elige el Flash más nuevo disponible para ESTA llave
        try:
            sys.path.insert(0, os.path.join(RAIZ, "calidad")); import juez_gemini as jg
            antes, jg.CLAVE = jg.CLAVE, clave
            try: _MODELOS.extend([os.environ["GEMINI_MODELO"]] if os.environ.get("GEMINI_MODELO") else jg.elegir_modelo())
            finally: jg.CLAVE = antes
        except Exception as e:  # noqa: BLE001
            print("No pude listar modelos:", str(e)[:120])
        for m in ("gemini-flash-latest", "gemini-flash-lite-latest"):  # respaldos conocidos (el lite tiene más cupo diario)
            if m not in _MODELOS: _MODELOS.append(m)
        # 19-dic: Gemma va con la MISMA llave pero tiene su propio cupo gratis, mucho más grande (~14.400 pedidos/día):
        # cuando Flash y Lite se acaban, los guiones siguen saliendo con Gemma en vez de parar.
        try:
            lista = json.load(urllib.request.urlopen(urllib.request.Request(
                "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": clave}), timeout=30))
            gem = [m["name"].split("/")[-1] for m in lista.get("models", []) if "gemma" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])]
            tam = lambda n: max([int(x) for x in re.findall(r"(\d+)b", n)] or [0])
            ver = lambda n: [int(x) for x in re.findall(r"gemma-(\d+)", n)] or [0]
            for m in sorted(gem, key=lambda n: (ver(n), tam(n)), reverse=True)[:2]:
                if m not in _MODELOS: _MODELOS.append(m)
        except Exception as e:  # noqa: BLE001
            print("No pude listar Gemma:", str(e)[:100])
    error = None
    usar = [m for m in _MODELOS if not filtro or filtro(m)]
    if not usar: return None
    t0 = time.time(); TOPE = float(os.environ.get("GEMINI_TOPE_SEG", "150"))  # 21-dic: la tanda de las 3:20 am se trabó 75 min
    # esperando a Gemini saturado (cada modelo esperaba 20 y 60 s). Ahora, pasado el tope, salta a la IA de respaldo.
    for modelo in usar:  # si un modelo está saturado, esperar y reintentar, luego probar el siguiente
        if time.time() - t0 > TOPE: print("Gemini no responde a tiempo: paso a la IA de respaldo"); break
        gemma = "gemma" in modelo  # Gemma no acepta el modo JSON: se le pide en el texto y se recorta la respuesta
        cuerpo = {"contents": [{"parts": [{"text": prompt + ("\n\nResponde SOLO con el JSON, sin texto antes ni después." if gemma else "")}]}],
                  "generationConfig": {"temperature": 0.8} if gemma else {"responseMimeType": "application/json", "temperature": 0.8}}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        lentos = 0  # 17-dic: los "no contestó" gastaban hasta 5 min por llamada y la corrida salió con 2 de 5 reels
        for espera in (0, 20, 60):
            if lentos >= 2: print("Gemini lento en", modelo, "- paso al siguiente modelo"); break
            if time.time() - t0 + espera > TOPE: break
            time.sleep(espera)
            try:
                req = urllib.request.Request(url, json.dumps(cuerpo).encode(), {"Content-Type": "application/json", "x-goog-api-key": clave})
                r = json.load(urllib.request.urlopen(req, timeout=45))
                t = r["candidates"][0]["content"]["parts"][0]["text"]
                if gemma:
                    i = min([x for x in (t.find("{"), t.find("[")) if x >= 0] or [0]); j = max(t.rfind("}"), t.rfind("]"))
                    t = t[i:j + 1]
                return json.loads(t)
            except (KeyError, IndexError, ValueError) as e:  # respuesta vacía o JSON roto: reintentar
                error = e; print("Respuesta rara de", modelo, "-", str(e)[:120]); continue
            except urllib.error.HTTPError as e:
                error = e
                if e.code == 404: print("Modelo no disponible:", modelo); break  # nombre viejo: probar el siguiente
                if e.code in (400, 401, 403):
                    detalle = e.read().decode(errors="ignore")[:600]
                    if any(x in detalle for x in ("API_KEY_INVALID", "PERMISSION_DENIED", "free tier is not available", "API key not valid")):
                        raise LlaveMala(re.sub(r"\s+", " ", detalle)[:300])
                    if e.code == 400: print("Modelo rechazó la petición:", modelo, detalle[:120]); break
                if e.code == 429:
                    detalle = e.read().decode(errors="ignore")[:2000]
                    if "PerDay" in detalle or "per day" in detalle.lower():  # cupo del día agotado: no sirve esperar
                        print("Cupo diario agotado en", modelo)
                        if modelo != _MODELOS[-1]: _MODELOS.remove(modelo)  # no volver a gastar intentos en él esta corrida
                        if os.environ.get("NTFY_TEMA") and not _AVISO_CUPO and "lite" in _MODELOS[-1]:  # un solo aviso por corrida
                            _AVISO_CUPO.add(modelo)
                            try: urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + os.environ["NTFY_TEMA"], ("Se acabó el cupo diario gratis de " + modelo + ". Sigo con el modelo de respaldo gratis (lite); el cupo vuelve a las 3 am hora Colombia. No hay que hacer nada.").encode(), {"Title": "Cupo gratis de IA"}), timeout=20)
                            except Exception: pass  # noqa: BLE001
                        break
                if e.code not in (429, 500, 503): raise
            except (OSError, http.client.HTTPException) as e:  # Gemini no contestó a tiempo o se cortó la conexión: reintentar
                error = e; print("Gemini no contestó (", modelo, "):", str(e)[:120])
                lentos += 1
    if error: raise error
    return None

def lo_que_funciona():
    """Lo que el medidor aprendió de los reels publicados (rama datos-medidor). Vacío si aún no hay."""
    try:
        subprocess.run(["git", "-C", RAIZ, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, timeout=60)
        md = subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/lo_que_funciona.md"], capture_output=True, text=True).stdout
        js = subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/lo_que_funciona.json"], capture_output=True, text=True).stdout
        yt = subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/youtube.md"], capture_output=True, text=True).stdout  # 28-dic: hoja semanal de YouTube
        aj = subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/tecnicas.md"], capture_output=True, text=True).stdout  # ojo nocturno: solo números y nombres de una lista cerrada
        return "\n\n".join(x.strip() for x in (md, yt, aj) if x.strip()), (json.loads(js) if js.strip() else {})
    except Exception as e:  # noqa: BLE001
        print("Sin datos del medidor:", str(e)[:120]); return "", {}

_TENDENCIAS = []
def tendencias():
    """19-dic (aprobado por el dueño): qué juegos están subiendo HOY según IGDB (Twitch), gratis con TWITCH_CLIENT_ID y
    TWITCH_CLIENT_SECRET. La fábrica pone primero los temas de esos juegos. Sin llaves, no cambia nada."""
    if _TENDENCIAS: return _TENDENCIAS
    cid, sec = os.environ.get("TWITCH_CLIENT_ID", "").strip(), os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
    if not cid or not sec: return []
    try:
        import urllib.parse
        tok = json.load(urllib.request.urlopen(urllib.request.Request("https://id.twitch.tv/oauth2/token?" + urllib.parse.urlencode(
            {"client_id": cid, "client_secret": sec, "grant_type": "client_credentials"}), b"", method="POST"), timeout=30))["access_token"]
        cab = {"Client-ID": cid, "Authorization": "Bearer " + tok, "Content-Type": "text/plain"}
        def igdb(ruta, q): return json.load(urllib.request.urlopen(urllib.request.Request("https://api.igdb.com/v4/" + ruta, q.encode(), cab), timeout=30))
        pop = igdb("popularity_primitives", "fields game_id,value,popularity_type; where popularity_type = 2; sort value desc; limit 30;")
        ids = ",".join(str(p["game_id"]) for p in pop)
        nombres = {g["id"]: g["name"] for g in igdb("games", f"fields name; where id = ({ids}); limit 30;")} if ids else {}
        _TENDENCIAS.extend(nombres[p["game_id"]] for p in pop if p["game_id"] in nombres)
        print("Juegos en tendencia (IGDB):", ", ".join(_TENDENCIAS[:10]))
    except Exception as e: print("IGDB no respondió:", str(e)[:100])  # noqa: BLE001
    return _TENDENCIAS

def palabras(t): return [w.strip("¿?¡!.,:;…\"") for w in t.split()]

# Regla del dueño: si algo no funciona o funciona poco, intentar cosas nuevas siempre.
# 1 de cada CADA reels hechos por Gemini es un EXPERIMENTO con una sola cosa distinta; el medidor lo compara.
CADA = int(os.environ.get("EXPERIMENTO_CADA", "2"))  # 17-dic: 1 de cada 2, para aprender rápido qué retiene
EXPERIMENTOS = {
    # 17-dic, ganchos que le gustan al dueño: pregunta al inicio y la respuesta solo al final (la gente se queda para saberla)
    "pregunta_respuesta_final": "Abre con una pregunta intrigante de máximo 8 palabras y NO la respondas hasta la última frase antes del cierre; en medio, crea suspenso.",
    "sabias_este_truco": "Abre con \"¿Sabías este truco para...?\" (di para qué sirve, no cómo se hace) y revela el cómo solo al final.",
    # 17-dic, pedido del dueño: "dónde encontrar dinero, carros, cosas o lugares": la gente se queda para saber la ubicación
    "donde_esta_al_final": "Abre prometiendo DÓNDE encontrar algo valioso (dinero, un carro, un arma, un objeto o un lugar secreto) sin decir dónde, y revela la ubicación exacta solo al final.",
    "lista_al_final": "Abre prometiendo algo concreto (\"3 cosas que...\" o \"el secreto número 1 está al final\") y deja lo mejor para el final.",
    "corto_15s": "Hazlo muy corto: entre 35 y 45 palabras (unos 15 a 18 segundos), nunca menos de 30 palabras.",
    "gancho_pregunta_directa": "Abre con una pregunta directa al que mira (ej. \"¿Tú sabías esto?\") en vez de los ganchos de siempre.",
    "revelacion_primero": "Empieza mostrando la revelación o lo más impactante en la primera frase, y después explica.",
    "dato_sorprendente": "Abre con un dato o número sorprendente que esté en las notas.",
    "reto_al_publico": "Abre retando al que mira (ej. \"Te reto a encontrar esto\") y cierra preguntando si lo logró.",
    "musica_suspenso": "",  # mismo guion; cambia la música
    "musica_libre": "",  # 19-dic (aprobado por el dueño): música nueva de Openverse, solo dominio público (CC0/PDM); el medidor dice si rinde
}
_hechos_hoy = [0]

def elegir_experimento(datos):
    malos = set(datos.get("experimentos_malos", []))
    import random
    op = [k for k in EXPERIMENTOS if k not in malos] or list(EXPERIMENTOS)
    return random.choice(op)

# Trucos y secretos (pedido del dueño: lo que más espera). Todo gratis y sin búsqueda de Google de Gemini (esa no es gratis):
# 1) Gemini propone trucos conocidos del juego grande con menos trucos (lista temas/juegos_grandes.txt).
# 2) Cada truco se CONFIRMA en la wiki de jugadores del juego (Fandom) y, si hay, en guías de jugadores de Steam.
#    Los pasos salen SOLO del texto de la wiki (nada inventado). Crédito: la wiki y el autor de la guía.
# 3) Cada truco lleva el apoyo visual que necesite (no siempre mapa) y su frase "Guarda este video para que no pierdas ...".
TRUCOS_PAGINAS = [x.strip() for x in os.environ.get("TRUCOS_PAGINAS", "nivelpro,kratox,gamepassbogota,gpultimate,nexseller,mitienda").split(",") if x.strip()]  # 18-dic: los trucos son los que más vistas traen
PROPONER = """Eres experto en el videojuego "JUEGO". Propón 4 trucos, secretos o easter eggs REALES y conocidos de ese juego,
de los que la gente quiere guardar para hacerlos después (prefiere DÓNDE ENCONTRAR dinero, carros, armas u objetos escondidos; ubicación secreta, arma u objeto escondido, evento a cierta hora,
código, dinero o experiencia fácil, final secreto). YA_HECHOS
Devuelve SOLO JSON: {"wiki": "subdominio de la wiki del juego en Fandom (ej. gta.fandom.com)",
 "candidatos": [{"truco": "título corto en español", "buscar": "2 a 4 palabras en inglés para buscarlo en la wiki",
                 "palabras": ["2 o 3 palabras en inglés que deben aparecer en el artículo"]}]}"""
ESCRIBIR = """Con SOLO este texto de la wiki de jugadores de "JUEGO", explica el truco "TRUCO" en español.
No agregues nada que no esté en el texto. Si el texto no explica cómo hacerlo, devuelve {"encontrado": false}.
TEXTO DE LA WIKI:
TEXTO
Devuelve SOLO JSON: {"encontrado": true, "pasos": "paso a paso exacto: qué hacer, dónde, a qué hora o en qué momento, qué se necesita",
 "resultado": "qué pasa o qué se gana", "guarda": "lo que no se debe perder de este truco, para completar 'Guarda este video para que no pierdas ...' (ej. la ubicación, el código, la hora exacta, el mapa)",
 "plataformas": "dónde funciona, si el texto lo dice"}"""

ESCENAS = """Este es el guion de un reel de un truco del videojuego "JUEGO":
GUION
Haz la lista de las COSAS concretas que la voz nombra y que el público tiene que VER en pantalla justo cuando se nombran:
el premio u objeto que se gana (obligatorio, primero), armas, vehículos, personajes, niveles o misiones y lugares.
Entre 2 y 6, en el orden en que se dicen. No pongas cosas que el guion no nombra.
Devuelve SOLO JSON: {"escenas": [{"palabra": "UNA palabra exacta del guion, escrita igual, en el momento en que se nombra esa cosa",
 "buscar": "nombre de esa cosa en inglés, como se llama en la wiki del juego",
 "etiqueta": "nombre corto en español para mostrar en pantalla (máx 4 palabras)",
 "tipo": "objeto, arma, vehiculo, personaje, nivel o lugar",
 "dibujo": "descripción en inglés de cómo se ve esa cosa en el juego (para recrearla si no hay foto)"}]}"""

def foto_wiki(wiki, buscar):
    """Foto principal del artículo de la wiki que se llama como la cosa (el arma, el vehículo, el nivel...). (url, título) o None."""
    import urllib.parse
    wiki = re.sub(r"^https?://|/.*$", "", (wiki or "").strip())
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.fandom\.com", wiki): return None
    api = f"https://{wiki}/api.php?format=json&"
    claves = [w for w in re.findall(r"[a-z0-9]{3,}", buscar.lower()) if w not in ("the", "and", "halo", "gta")] or [buscar.lower()]
    for r in _web(api + "action=query&list=search&srlimit=5&srsearch=" + urllib.parse.quote(buscar)).get("query", {}).get("search", []):
        if not any(c in r["title"].lower() for c in claves): continue  # el artículo tiene que ser de ESA cosa
        pg = _web(api + "action=query&prop=pageimages&piprop=thumbnail&pithumbsize=720&titles=" + urllib.parse.quote(r["title"]))
        for x in pg.get("query", {}).get("pages", {}).values():
            u = (x.get("thumbnail") or {}).get("source")
            if u and not re.search(r"\.(svg|gif)(/|\?|$)", u, re.I): return u, r["title"]
    return None

_IMG_SIN_CUPO = set()

def crear_imagen(descripcion, juego, tipo, destino, referencia=None, texto_libre=None):
    """17-dic (el dueño: "tienes Gemini para crear lo que no aparezca"): recrea la cosa con Gemini, solo con el plan gratis.
    Un lugar se recrea como vista ilustrativa, nunca como mapa. True si quedó la imagen."""
    import base64
    lugar = tipo in ("nivel", "lugar")
    texto = (f"An illustrative in-game style scene of {descripcion} from the video game {juego}. Not a map, no arrows, no text."
             if lugar else f"A high quality in-game style picture of {descripcion} from the video game {juego}, centered, clear background.")
    texto += " No text, no letters, no logos, no watermark."
    if texto_libre: texto = texto_libre
    partes = [{"text": texto}]
    if referencia:  # la foto de la wiki solo como referencia de cómo se ve: la imagen que sale es nueva
        try:
            import base64 as b64
            with urllib.request.urlopen(urllib.request.Request(referencia, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                datos, tipo_mime = r.read(), (r.headers.get("Content-Type") or "image/jpeg").split(";")[0]
            if tipo_mime.startswith("image/") and len(datos) < 6_000_000:
                partes = [{"inlineData": {"mimeType": tipo_mime, "data": b64.b64encode(datos).decode()}},
                          {"text": "Use the attached picture only as a reference of what it looks like. Create a NEW original image "
                                   "(new angle and composition, do not copy it). " + texto}]
        except Exception as e: print("Referencia no bajó:", str(e)[:60])  # noqa: BLE001
    for n, k in (("1", os.environ.get("GEMINI_API_KEY", "").strip()), ("2", os.environ.get("GEMINI_API_KEY_2", "").strip() if os.environ.get("USAR_GEMINI_2") == "si" else "")):
        if not k or k in _LLAVES_MALAS or k in _IMG_SIN_CUPO: continue
        try:
            lista = _web_llave("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", k).get("models", [])
        except Exception as e: print("Sin lista de modelos de imagen (llave", n, "):", str(e)[:80]); continue  # noqa: BLE001
        modelos = sorted([m["name"].split("/")[-1] for m in lista if "image" in m["name"] and "flash" in m["name"] and "imagen" not in m["name"]
                          and "generateContent" in m.get("supportedGenerationMethods", [])], reverse=True)
        for modelo in modelos:
            cuerpo = {"contents": [{"parts": partes}], "generationConfig": {"responseModalities": ["IMAGE"]}}
            try:
                r = _web_llave(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", k, cuerpo)
            except urllib.error.HTTPError as e:
                print("Gemini no creó la imagen (", modelo, "llave", n, "):", e.code, re.sub(r"\s+", " ", e.read().decode(errors="ignore"))[:140])
                if e.code in (429, 403): _IMG_SIN_CUPO.add(k); break  # 20-dic: sin cupo de imágenes: no insistir en esta corrida
                continue
            except Exception as e: print("Gemini no creó la imagen:", str(e)[:80]); continue  # noqa: BLE001
            for parte in (r.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
                if parte.get("inlineData", {}).get("data"):
                    os.makedirs(os.path.dirname(destino), exist_ok=True)
                    open(destino, "wb").write(base64.b64decode(parte["inlineData"]["data"])); print("Imagen recreada con", modelo); return True
    return imagen_cloudflare(texto, destino)

ANIMADO = """Este es el guion de un reel del videojuego "JUEGO":
GUION
Divide el guion en 6 a 8 momentos seguidos. Para cada momento escribe una ilustración NUEVA estilo animación (como un
cuadro de una serie animada o un cómic cinematográfico, colores vivos, mucha acción), que muestre lo que dice la voz en ese
momento (el lugar, el objeto, el carro, el dinero, el peligro). Nunca personajes reales ni logos.
Devuelve SOLO JSON {"momentos": [{"palabra": "UNA palabra exacta del guion donde empieza el momento",
 "dibujo": "descripción en inglés de la ilustración, 1 o 2 frases"}]}"""

def imagenes_animadas(C, juego):
    """20-dic (prueba aprobada por el dueño): reel de "imágenes animadas" gratis. Gemini o Cloudflare crean ilustraciones
    nuevas de cada momento del guion; hacer_reel.py las anima con zoom, paneo y cortes. No usa tráilers ni gasta créditos."""
    e = gemini(ANIMADO.replace("JUEGO", juego).replace("GUION", C["texto"]))
    W = palabras(C["texto"]); out = []
    carpeta = os.path.join(RAIZ, "trabajo", "animado", C["clave"])
    for i, m in enumerate((e or {}).get("momentos", [])[:8]):
        if m.get("palabra") not in W or not m.get("dibujo"): continue
        destino = os.path.join(carpeta, f"a{i}.png")
        texto = ("Cinematic animated cartoon illustration, vivid colors, dynamic action, wide 16:9 composition, inspired by the world of "
                 f"the video game {juego}: {m['dibujo']} No text, no letters, no logos, no watermark, no real people.")
        if crear_imagen(m["dibujo"], juego, "animado", destino, texto_libre=texto): out.append({"palabra": m["palabra"], "img": destino})
    print("Imágenes animadas creadas:", len(out))
    return out if len(out) >= 4 else None

def imagen_cloudflare(texto, destino):
    """19-dic: respaldo de imágenes con Cloudflare Workers AI (FLUX, plan gratis: unos 10.000 "neurons" al día; en el plan
    gratis no se cobra: si se acaba el cupo, solo responde error). Usa CLOUDFLARE_AI_TOKEN y CLOUDFLARE_ACCOUNT_ID."""
    import base64, uuid
    tok, cuenta = os.environ.get("CLOUDFLARE_AI_TOKEN", "").strip(), os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not tok or not cuenta: return False
    try:  # 21-dic: freno de recursos (temas/recursos.json): al 90 % del cupo diario, no se pide más
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import recursos
        if not recursos.puede("cloudflare_flux"): print("Cloudflare: cupo del día casi lleno, no pido más"); return False
        recursos.contar("cloudflare_flux")
    except Exception: pass  # noqa: BLE001
    base = f"https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/run/"
    for modelo in [m for m in (os.environ.get("CLOUDFLARE_MODELO_IMAGEN", ""), "@cf/black-forest-labs/flux-2-dev", "@cf/black-forest-labs/flux-1-schnell") if m]:
        try:
            if "flux-2" in modelo:  # FLUX 2 en Workers AI recibe formulario (multipart)
                b = uuid.uuid4().hex; campos = {"prompt": texto, "width": "768", "height": "768", "steps": "20"}
                cuerpo = "".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in campos.items()) + f"--{b}--\r\n"
                req = urllib.request.Request(base + modelo, cuerpo.encode(), {"Authorization": "Bearer " + tok, "Content-Type": f"multipart/form-data; boundary={b}"})
            else:
                req = urllib.request.Request(base + modelo, json.dumps({"prompt": texto, "steps": 8}).encode(), {"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                datos, tipo = r.read(), r.headers.get("Content-Type", "")
            if "json" in tipo:
                j = json.loads(datos); img = (j.get("result") or {}).get("image")
                if not img: print("Cloudflare sin imagen (", modelo, "):", str(j.get("errors"))[:120]); continue
                datos = base64.b64decode(img)
            if len(datos) < 5000: continue
            os.makedirs(os.path.dirname(destino) or ".", exist_ok=True); open(destino, "wb").write(datos)
            print("Imagen recreada con Cloudflare", modelo); return True
        except urllib.error.HTTPError as e:
            print("Cloudflare no creó la imagen (", modelo, "):", e.code, re.sub(r"\s+", " ", e.read().decode(errors="ignore"))[:140].replace(tok, "***"))
        except Exception as e:  # noqa: BLE001
            print("Cloudflare falló (", modelo, "):", str(e)[:100])
    return False

def _web_llave(url, clave, cuerpo=None):
    req = urllib.request.Request(url, json.dumps(cuerpo).encode() if cuerpo else None, {"Content-Type": "application/json", "x-goog-api-key": clave})
    with urllib.request.urlopen(req, timeout=120) as r: return json.load(r)

def escenas_del_truco(texto, t):
    """Cada cosa que la voz nombra sale en pantalla con su foto y su nombre en ese momento. None si falta alguna."""
    e = gemini(ESCENAS.replace("JUEGO", t["juego"]).replace("GUION", texto))
    dichas = {w.lower(): w for w in palabras(texto)}
    salida = []
    for i, x in enumerate((e or {}).get("escenas", [])[:6]):
        pal = (x.get("palabra") or "").strip("¿?¡!.,:;…\"")
        if pal.lower() not in dichas:
            pal = next((w for w in palabras(texto) if pal and pal.lower() in w.lower()), "")
        if not pal: print("Escena sin palabra del guion, la quito:", x.get("etiqueta")); continue
        f = None
        try: f = foto_wiki(t.get("wiki", ""), x.get("buscar", ""))
        except Exception as er: print("Wiki sin foto de", x.get("buscar"), str(er)[:60])  # noqa: BLE001
        esc = {"palabra": dichas.get(pal.lower(), pal), "etiqueta": (x.get("etiqueta") or x.get("buscar", ""))[:30], "tipo": x.get("tipo", "")}
        # 17-dic (el dueño): crear imágenes propias tomando de referencia lo que hay en la red; la foto sola es el respaldo
        ruta = os.path.join("reels", "fotos", t["clave"], f"{i}.png")
        if crear_imagen(x.get("dibujo") or x.get("buscar", ""), t["juego"], x.get("tipo", ""), os.path.join(RAIZ, ruta), f[0] if f else None):
            esc["img"] = ruta; esc["recreada"] = True; esc["referencia"] = f[1] if f else ""
        elif f:
            esc["img"] = f[0]; esc["fuente"] = "wiki: " + f[1]
        if "img" not in esc:
            print("No hay foto ni recreación de", esc["etiqueta"], "- no hago este guion"); return None
        salida.append(esc)
    if len(salida) < 2: print("Muy pocas escenas con foto:", len(salida)); return None
    print("Escenas del truco:", [(x["palabra"], x["etiqueta"], "recreada" if x.get("recreada") else "foto") for x in salida])
    return salida

def slug(t, n):
    t = t.lower()
    for a, b in zip("áéíóúñü", "aeiounu"): t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:n]

def _web(url, js=True):
    import urllib.parse  # noqa: F401
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (fabrica de reels)"}), timeout=40) as r:
        b = r.read().decode("utf-8", "ignore")
    return json.loads(b) if js else b

def pagina_wiki(wiki, titulo):
    """Texto limpio de una página de la wiki de Fandom."""
    import urllib.parse
    wt = _web(f"https://{wiki}/api.php?format=json&action=parse&redirects=1&prop=wikitext&page=" + urllib.parse.quote(titulo))["parse"]["wikitext"]["*"]
    txt = re.sub(r"\{\{[^{}]*\}\}|<[^>]+>|\[\[(?:File|Image|Archivo):[^\]]*\]\]", " ", wt)
    txt = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", txt); return re.sub(r"'{2,}|={2,}|\s+", " ", txt)

def wiki_texto(wiki, buscar, palabras):
    """Busca en la wiki de Fandom y devuelve (título, trozo de texto) donde aparecen las palabras, o None."""
    import urllib.parse
    wiki = re.sub(r"^https?://|/.*$", "", wiki.strip())
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.fandom\.com", wiki): return None
    api = f"https://{wiki}/api.php?format=json&"
    res = _web(api + "action=query&list=search&srlimit=3&srsearch=" + urllib.parse.quote(buscar)).get("query", {}).get("search", [])
    for r in res:
        txt = pagina_wiki(wiki, r["title"])
        bajo = txt.lower(); hits = [bajo.find(p.lower()) for p in palabras if p and bajo.find(p.lower()) >= 0]
        if len(hits) >= min(2, len(palabras)):
            c = max(0, min(hits) - 600); return r["title"], txt[c:c + 3500]
    return None

SEMILLAS = ("secret", "easter egg", "hidden location", "how to unlock", "treasure", "collectibles", "best weapon", "tips")

def paginas_de_wiki(wiki, juego, ya=(), maximo=3):
    """30-dic, plan B de los trucos: la IA inventaba nombres que la wiki no tiene (0 de 12 confirmados y la tanda salía vacía).
    Aquí es al revés: se parte de páginas que SÍ existen en la wiki y la IA solo explica lo que dice ese texto."""
    import urllib.parse, random, fuentes as fm
    wiki = re.sub(r"^https?://|/.*$", "", (wiki or "").strip())
    if fm.mismo_juego(juego, "Grand Theft Auto VI"): wiki = "gta.fandom.com"
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.fandom\.com", wiki): return []
    s = _SAGA_W.match(fm.nombre_juego(juego)); extra = juego + " " if s or wiki == "gta.fandom.com" else ""  # wiki de toda la saga: se busca con el nombre del juego
    vistos, out = {str(x).lower() for x in ya}, []
    for semilla in random.sample(SEMILLAS, 4):
        res = _web(f"https://{wiki}/api.php?format=json&action=query&list=search&srlimit=6&srsearch=" + urllib.parse.quote(extra + semilla)).get("query", {}).get("search", [])
        for x in res:
            t = x["title"]
            if t.lower() in vistos or re.search(r"/|history|update|patch|soundtrack|achievement|trophies|credits|cast|voice|list of|^category|glitch|cheat|online", t, re.I): continue
            vistos.add(t.lower())
            try: w = (t, pagina_wiki(wiki, t)[:3500])
            except Exception: continue  # noqa: BLE001
            if len(w[1]) < 400: continue
            if fm.de_otro_juego(juego, w[0] + " " + w[1]): continue
            out.append(w); break
        if len(out) >= maximo: break
    return out
_SAGA_W = re.compile(r"^(.*?[a-z])\s+(?:[0-9]+|[ivx]+)$")

def imagenes_wiki(wiki, titulo, palabras, maximo=4):
    """17-dic: el truco tiene que VERSE (el objeto, el carro, el lugar o el mapa), no solo el tráiler.
    Devuelve las imágenes propias del artículo de la wiki que habla del truco (URLs de 720 px), las que más
    se parecen al truco primero. Lista vacía si el artículo no trae imágenes útiles."""
    import urllib.parse
    wiki = re.sub(r"^https?://|/.*$", "", wiki.strip())
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.fandom\.com", wiki): return []
    api = f"https://{wiki}/api.php?format=json&"
    nombres = _web(api + "action=parse&prop=images&page=" + urllib.parse.quote(titulo)).get("parse", {}).get("images", [])
    malos = re.compile(r"icon|logo|badge|flag|button|placeholder|rarity|star|signature|avatar|banner|wordmark|\.(svg|gif|webm|ogg|ogv|mp3)$", re.I)
    nombres = [n for n in nombres if not malos.search(n) and re.search(r"\.(png|jpe?g|webp)$", n, re.I)]  # solo fotos (no videos)
    claves = [w.lower() for p in palabras for w in re.findall(r"[A-Za-z0-9]{3,}", p or "")]
    lugar = re.compile(r"map|location|loc\b|ubicaci|where|spawn|chest|barn|hidden|secret", re.I)
    def puntos(n):
        b = n.lower(); return sum(2 for c in claves if c in b) + (3 if lugar.search(b) else 0)
    especifico = len(nombres) <= 12  # artículo de una sola cosa: todas sus imágenes sirven
    elegidas = sorted([n for n in nombres if especifico or puntos(n) > 0], key=puntos, reverse=True)[:10]
    if not elegidas: return []
    info = _web(api + "action=query&prop=imageinfo&iiprop=url|size&iiurlwidth=720&titles="
                + urllib.parse.quote("|".join("File:" + n for n in elegidas))).get("query", {}).get("pages", {})
    por = {}
    for pg in info.values():
        for ii in pg.get("imageinfo", []):
            if ii.get("width", 0) >= 400 and ii.get("height", 0) >= 220 and ii.get("width", 0) / max(1, ii.get("height", 1)) < 3.2:
                por[pg.get("title", "").split(":", 1)[-1].replace(" ", "_")] = ii.get("thumburl") or ii.get("url")
    return [por[n.replace(" ", "_")] for n in elegidas if n.replace(" ", "_") in por][:maximo]

def guia_steam(appid, buscar, palabras):
    """Guía de jugadores en Steam que hable del truco: devuelve (título, autor, dirección) o None."""
    import urllib.parse, html as H
    if not appid: return None
    pg = _web(f"https://steamcommunity.com/app/{appid}/guides/?browsefilter=toprated&searchText=" + urllib.parse.quote(buscar), js=False)
    for bloque in pg.split("sharedfiles/filedetails/?id=")[1:]:
        m = re.match(r"(\d+).*?workshopItemTitle[^>]*>([^<]+)<.*?workshopItemAuthorName[^>]*>(?:by&nbsp;|por&nbsp;)?([^<]+)<", bloque, re.S)
        if m and any(p.lower() in H.unescape(m.group(2)).lower() for p in palabras):
            return H.unescape(m.group(2)).strip(), H.unescape(m.group(3)).strip(), "https://steamcommunity.com/sharedfiles/filedetails/?id=" + m.group(1)
    return None

def imagenes_foros(gs, juego, buscar, palabras, maximo=4):
    """17-dic (pedido del dueño: "en foros se encuentran fotos y ubicaciones"): capturas de jugadores del mismo truco.
    1) la guía de Steam que ya confirmó el truco; 2) publicaciones con foto en Reddit. Lista vacía si no hay."""
    import urllib.parse
    fotos = []
    if gs and len(gs) > 2:
        try:
            pg = _web(gs[2], js=False)
            fotos += [u.replace("&amp;", "&") for u in re.findall(r'(https://(?:steamuserimages-a\.akamaihd\.net|images\.steamusercontent\.com)/ugc/[^"\'\s<>]+)', pg)]
        except Exception as e: print("Guía de Steam sin fotos:", str(e)[:80])  # noqa: BLE001
    try:
        q = urllib.parse.quote(f"{juego} {buscar}")
        r = _web(f"https://www.reddit.com/search.json?q={q}&type=link&sort=top&limit=25")
        claves = [w.lower() for p in palabras for w in re.findall(r"[A-Za-z0-9]{4,}", p or "")]
        for c in r.get("data", {}).get("children", []):
            d = c.get("data", {}); u = d.get("url_overridden_by_dest") or d.get("url") or ""
            if d.get("over_18") or not re.match(r"https://i\.redd\.it/\w+\.(?:png|jpe?g)$", u): continue
            if any(k in (d.get("title", "") + " " + d.get("subreddit", "")).lower() for k in claves): fotos.append(u)
    except Exception as e: print("Reddit no respondió:", str(e)[:80])  # noqa: BLE001
    vistas = []
    for u in fotos:
        if u not in vistas: vistas.append(u)
    return vistas[:maximo]

# 28-dic 1:23 am (el dueño: "Sí, cambia la mezcla"): 3 trucos por cada historia en los guiones NUEVOS de YouTube, porque en los
# canales nuevos un truco normal hace 346 vistas y una historia 38. Facebook y TikTok no cambian. Se cuenta con la marca "mezcla"
# de cada guion (sin archivo aparte, para que dos tandas a la vez no choquen). Para volver atrás: TRUCOS_POR_HISTORIA=0.
TRUCOS_POR_HISTORIA = int(os.environ.get("TRUCOS_POR_HISTORIA", "3"))
YT_ESCRIBE = ("secretosgamer", "gta6es")  # los que escriben guion propio; árabe, inglés y alemán salen de traducir_hechos
def mezcla_de(pagina):
    """(trucos, historias) escritos para esa página desde el cambio; las noticias cuentan como historia."""
    n, vistos = [0, 0], set()
    for d in (COLA, HECHOS, RESERVA):
        for x in glob.glob(os.path.join(d, "*.json")):
            try: C = json.load(open(x))
            except Exception: continue  # noqa: BLE001
            if not isinstance(C, dict) or not C.get("mezcla") or C.get("pagina") != pagina or C.get("clave") in vistos: continue
            vistos.add(C.get("clave")); n[0 if C.get("tipo") == "truco" else 1] += 1
    return n

def toca_truco(pagina):
    t, h = mezcla_de(pagina)
    return t < TRUCOS_POR_HISTORIA * (h + 1)

def juegos_con_clips(idioma="es", pagina=""):
    """28-dic: juegos con clips libres para un reel completo. None si la despensa no respondió (no se frena nada)."""
    try:
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import stock, parecidos
        if not stock.se_sabe(): return None
        J = stock.juegos(idioma, parecidos.es_youtube({"pagina": pagina, "idioma": idioma if idioma != "es" else None}), pagina)
        return [j for j in J if not prohibido_en(pagina, {"juego": j})]
    except Exception as e: print("Stock no disponible:", str(e)[:80]); return None  # noqa: BLE001

def con_clips(x):
    """28-dic: ¿este guion (archivo o guion) tiene hoy clips de su juego? Los que no, esperan en la cola sin borrarse."""
    try:
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import stock
        return stock.tiene(x) if isinstance(x, dict) else stock.tiene_archivo(x)
    except Exception as e: print("Stock no disponible:", str(e)[:80]); return True  # noqa: BLE001

def nuevo_truco(temas, hechos, juego=None, pagina="", idioma="es"):
    """Agrega a la cola UN tema de truco confirmado (juegos grandes primero, rotando). Devuelve el tema o None."""
    import urllib.parse, random
    sys.path.insert(0, os.path.join(RAIZ, "motor")); from temas_auto import video_de as steam, bajar, XBOX_IDS
    import fuentes, fuentes as fuentes_m   # más abajo "fuentes" pasa a ser la lista del truco
    grandes = [l.strip() for l in open(os.path.join(RAIZ, "temas", "juegos_grandes.txt")) if l.strip() and not l.startswith("#")]
    todos = [t for t in temas if t.get("tipo") == "truco"]
    cuenta = {g: sum(1 for t in todos if t.get("juego") == g) for g in grandes}
    # Pedido del dueño 17-dic: "necesitamos más de GTA 6, el 5 casi no lo juegan ya".
    peso = {"Grand Theft Auto VI": 3, "Grand Theft Auto V": 0.25}
    orden = sorted(grandes, key=lambda x: (cuenta[x] + 1) / peso.get(x, 1))[:3]  # menos trucos (con peso) va primero
    con = juegos_con_clips(idioma, pagina)  # 28-dic (el dueño: "pide hacer el guion de lo que tengamos"): solo juegos con clips para el reel completo
    if con is not None:
        conocidos = [g for g in grandes if any(fuentes.mismo_juego(g, x) for x in con)]
        orden = sorted(conocidos, key=lambda x: (cuenta[x] + 1) / peso.get(x, 1))[:3]
        if not orden: print("Ningún juego conocido tiene clips para un truco nuevo en", pagina); return None
        print("Juegos con clips para un truco nuevo:", orden)
    elif juego: orden = [juego]  # 28-dic: Secretos de GTA 6 pide truco de GTA 6
    if os.environ.get("FORZAR_JUEGO"): orden = [os.environ["FORZAR_JUEGO"]]  # reels de prueba
    for g in orden:
        video, _ = steam(g)
        if not video and con is not None: video = "despensa:" + g  # sin tráiler en tiendas: los clips salen de la despensa
        if not video: print("Sin video en Steam para truco:", g); continue
        try: appid = None if g in XBOX_IDS else (bajar("https://store.steampowered.com/api/storesearch/?l=spanish&cc=CO&term=" + urllib.parse.quote(g)).get("items") or [{}])[0].get("id")
        except Exception: appid = None  # noqa: BLE001
        ya = [t["tema"] for t in todos if t.get("juego") == g]
        p = gemini(PROPONER.replace("JUEGO", g).replace("YA_HECHOS", ("No repitas estos: " + "; ".join(ya)) if ya else "")
                   + (("\nEl PRIMER candidato tiene que ser este truco: " + os.environ["FORZAR_TRUCO"]) if os.environ.get("FORZAR_TRUCO") else ""))
        p = p if isinstance(p, dict) else {}
        def _candidatos():
            for c in p.get("candidatos", []): yield c, None
            try: P = paginas_de_wiki(p.get("wiki", ""), g, ya)  # 30-dic, plan B: solo se llega aquí si ninguno de los de arriba sirvió
            except Exception as e: print("Wiki no respondió:", str(e)[:100]); P = []  # noqa: BLE001
            print("Plan B de trucos:", len(P), "páginas de la wiki para", g)
            for w in P: yield {"truco": w[0], "buscar": w[0], "palabras": [w[0].split()[0]]}, w
        for c, w in _candidatos():
            try: w = w or wiki_texto(p.get("wiki", ""), c.get("buscar", ""), c.get("palabras", []))
            except Exception as e: print("Wiki no respondió:", str(e)[:100]); w = None  # noqa: BLE001
            if not w: print("No confirmado en la wiki:", g, "-", c.get("truco")); continue
            try: gs = guia_steam(appid, c.get("buscar", ""), c.get("palabras", []))
            except Exception as e: print("Guías de Steam no respondieron:", str(e)[:100]); gs = None  # noqa: BLE001
            # 17-dic: el truco tiene que VERSE: fotos de la wiki y de los foros (guía de Steam, Reddit); sin fotos se elige otro truco
            try: imgs = imagenes_wiki(p.get("wiki", ""), w[0], c.get("palabras", []) + [c.get("buscar", "")])
            except Exception as e: print("Imágenes de la wiki no respondieron:", str(e)[:100]); imgs = []  # noqa: BLE001
            if len(imgs) < 4: imgs += [u for u in imagenes_foros(gs, g, c.get("buscar", ""), c.get("palabras", [])) if u not in imgs]
            imgs = imgs[:4]
            print("Fotos de referencia del truco:", len(imgs), "(cada cosa que nombre la voz se busca o se crea después, una por una)")
            r = gemini(ESCRIBIR.replace("JUEGO", g).replace("TRUCO", c.get("truco", "")).replace("TEXTO", w[1]))
            if not r or not r.get("encontrado") or len(r.get("pasos", "")) < 60: print("La wiki no explica cómo hacerlo:", c.get("truco")); continue
            # 20-dic: la wiki de GTA mezcla juegos: un "truco de GTA 6" que habla de GTA V (Franklin, Michael, Trevor) no sirve
            otro_j = (g != "Grand Theft Auto VI" and fuentes_m.de_otro_juego(g, w[0] + " " + w[1])) or fuentes_m.de_otro_juego(g, json.dumps(r, ensure_ascii=False) + " " + w[0] + " " + w[1])  # 30-dic: lo mismo con el texto entero de la wiki
            if otro_j: print("Descartado: la fuente", otro_j, "-", c.get("truco")); continue
            if g == "Grand Theft Auto VI" and re.search(r"\b(GTA ?(V|5|Online)|Grand Theft Auto V\b|Franklin|Michael|Trevor|Los Santos)\b", json.dumps(r, ensure_ascii=False) + w[0]):
                print("Descartado: la fuente habla de otro GTA, no de GTA 6:", c.get("truco")); continue
            fuentes = [f"Wiki de jugadores {p['wiki']} ({w[0]})"] + ([f"Guía de Steam \"{gs[0]}\" de {gs[1]}"] if gs else [])
            credito = (gs[1] + " (guía de Steam) y " if gs else "") + "la wiki de jugadores de " + g
            if any("redd.it" in u for u in imgs): fuentes.append("Fotos de jugadores en Reddit"); credito += " (fotos de jugadores en Reddit)"
            t = {"clave": "truco_" + slug(g, 22) + "_" + slug(c.get("truco", "x"), 18), "juego": g, "tipo": "truco",
                 "tema": c.get("truco", ""), "guarda": r.get("guarda") or "este truco",
                 "notas": f"{r['pasos']} Resultado: {r.get('resultado', '')} Plataformas: {r.get('plataformas', '')}"
                          f" (Confirmado en: {'; '.join(fuentes)}.)",
                 "credito": credito, "video": video, "fuentes": fuentes, "auto_truco": True, "imagenes": imgs, "wiki": p.get("wiki", ""),
                 "musica": random.choice(["aventura", "suspenso"])}  # variar la música entre trucos
            if t["clave"] in hechos or any(x["clave"] == t["clave"] for x in temas): continue
            temas.insert(0, t); json.dump(temas, open(TEMAS, "w"), ensure_ascii=False, indent=1)
            print("Truco nuevo:", g, "-", t["tema"], "| fuentes:", fuentes)
            if "meta de me gusta" in os.environ.get("FORZAR_TRUCO", ""):  # el truco prometido sale una sola vez; el resto de la tanda sigue normal
                os.environ.pop("FORZAR_TRUCO", None); os.environ.pop("FORZAR_JUEGO", None)
            return t
    return None

def ganchos_recientes():
    """Primeras frases de los últimos trucos hechos, para que el gancho no se repita."""
    fr = []
    for f in sorted(glob.glob(os.path.join(HECHOS, "*.json")), key=os.path.getmtime, reverse=True):
        try: C = json.load(open(f))
        except Exception: continue  # noqa: BLE001
        if True:  # 18-dic: también las historias, para que el gancho no se repita en ninguna
            fr.append(re.split(r"(?<=[.?!])\s+", C.get("texto", "").strip())[0])
        if len(fr) >= 5: break
    return ("No empieces parecido a estos ganchos recientes: " + " | ".join(fr)) if fr else ""

def guion_desde_tema(pagina="nivelpro"):
    P = PAGINAS[pagina]
    if not os.path.exists(TEMAS): return None
    temas = json.load(open(TEMAS))
    aprendido, datos = lo_que_funciona()
    ganan = [j.lower() for j in datos.get("juegos", [])]
    tend = [j.lower() for j in tendencias()]
    temas.sort(key=lambda t: (0 if any(j in t.get("juego", "").lower() for j in ganan) else 1,  # primero los juegos que mejor funcionan
                              0 if t.get("juego") and any(j and (j in t["juego"].lower() or t["juego"].lower() in j) for j in tend) else 1))  # luego los que suben hoy
    contexto = ("\n\nLO QUE MEJOR HA FUNCIONADO EN NUESTROS REELS (datos medidos; úsalo para elegir el gancho, el largo y el estilo, "
                "pero no copies frases y no inventes datos):\n" + aprendido) if aprendido and "pocos reels" not in aprendido else ""
    hechos = {os.path.basename(f).split(".")[0] for f in glob.glob(os.path.join(HECHOS, "*.json"))}
    hechos |= {os.path.basename(f)[:-5].removeprefix("zz_") for f in glob.glob(os.path.join(COLA, "*.json"))}  # ya en la despensa
    if True:  # siempre: temas_auto pone primero los juegos grandes y saca de la cola los poco conocidos (sin Claude)
        try:
            subprocess.run(["python3", os.path.join(RAIZ, "motor", "temas_auto.py"), "6"], timeout=300)
            temas = json.load(open(TEMAS)); temas.sort(key=lambda t: 0 if any(j in t.get("juego", "").lower() for j in ganan) else 1)
        except Exception as e:  # noqa: BLE001
            print("No pude buscar temas nuevos:", str(e)[:120])
    con = juegos_con_clips("es", pagina)
    if con is not None:
        import fuentes
        _tiene = lambda t: any(fuentes.mismo_juego(t.get("juego"), x) for x in con)
        antes = len(temas); temas_sin = [t for t in temas if not _tiene(t)]; temas_con = [t for t in temas if _tiene(t)]
        print("Temas con clips:", len(temas_con), "de", antes)
    quiere_truco = toca_truco(pagina) if TRUCOS_POR_HISTORIA and pagina in YT_ESCRIBE else pagina in TRUCOS_PAGINAS
    solo_gta = pagina == "gta6es" and not _SIN_GTA[0]
    del_juego = lambda t: ("grand theft auto vi" in str(t.get("juego", "")).lower()) if solo_gta else True
    # 17-dic: un truco solo sirve si muestra el truco (imágenes de la wiki, mapa, momentos o gameplay propio), no solo el tráiler
    # Un truco nuevo ya no necesita fotos antes del guion: cada cosa que nombra la voz
    # se busca o se crea despues (escenas). Solo se salta si ya fallo eso (sin_fotos).
    muestra = lambda t: t.get("tipo") != "truco" or not t.get("sin_fotos")
    if quiere_truco and (os.environ.get("FORZAR_JUEGO") or not any(t.get("tipo") == "truco" and t.get("video") and muestra(t) and del_juego(t) and (con is None or _tiene(t)) and t["clave"] not in hechos for t in temas)):
        try: nuevo_truco(temas, hechos, "Grand Theft Auto VI" if solo_gta else None, pagina)
        except Exception as e: print("No pude buscar un truco nuevo:", type(e).__name__, str(e)[:150])  # noqa: BLE001
    temas.sort(key=lambda t: 0 if (t.get("tipo") == "truco") == quiere_truco else 1)  # trucos a Nivel Pro y Kratox
    exp = os.environ.get("FORZAR_EXPERIMENTO") or None  # para reels de prueba
    if exp not in EXPERIMENTOS: exp = None  # "noticias" u otro valor que no es un gancho
    if not exp and CADA > 0 and _hechos_hoy[0] % CADA == CADA - 1:
        exp = elegir_experimento(datos); print("EXPERIMENTO:", exp)
    _hechos_hoy[0] += 1
    for t in temas:
        if t["clave"] in hechos or not t.get("video"): continue
        if con is not None and not _tiene(t): continue  # 28-dic: no entra a la cola un guion sin clips
        # 23-dic (el dueño: "no importa el nombre del canal. Subimos lo que nos funcione"): Secretos de GTA 6 va con GTA 6
        # primero y, cuando no queda GTA 6 libre, con otros juegos grandes, igual que los demás canales
        if pagina == "gta6es" and not _SIN_GTA[0] and "grand theft auto vi" not in str(t.get("juego", "")).lower(): continue
        if _SIN_GTA[0] and "grand theft auto vi" in str(t.get("juego", "")).lower(): continue
        if not muestra(t): print("Truco sin imágenes del truco, lo salto:", t["clave"]); continue
        if t.get("serie_cap"):  # 20-dic: serie por capítulos: va en orden y con datos de la wiki de jugadores
            sc = t["serie_cap"]
            if sc.get("anterior") and sc["anterior"] not in hechos: continue
            if not t.get("notas"):
                try: w = wiki_texto(sc.get("wiki", "gta.fandom.com"), sc["buscar"], sc.get("palabras", [sc["buscar"]]))
                except Exception as e: w = None; print("Wiki no respondió para la serie:", str(e)[:80])  # noqa: BLE001
                if not w: print("Sin datos en la wiki para", t["clave"], "- espera."); continue
                t["notas"] = w[1][:2500] + f" (Fuente: wiki de jugadores {sc.get('wiki', 'gta.fandom.com')}, {w[0]}.)"
                t["credito"] = t.get("credito") or "la wiki de jugadores de GTA"
        tec = ""  # una sola técnica nueva por guion de truco de YouTube, anotada en "tecnica" (motor/tecnicas.py)
        if t.get("tipo") == "truco" and pagina in YT_ESCRIBE and not exp and not t.get("serie_cap"):
            try: import tecnicas; tec = tecnicas.elegir(RAIZ, COLA, HECHOS, RESERVA); print("TÉCNICA:", tec or "ninguna")
            except Exception as e: print("Sin técnica:", str(e)[:80])  # noqa: BLE001
        for intento in range(3):
            reglas = (REGLAS_HISTORIA if t.get("tipo") == "historia" else REGLAS).replace(CIERRE_VOZ, P["voz_cierre"])
            reglas = reglas.replace("QUE_GUARDAR", t.get("guarda", "este truco")).replace("GANCHOS_RECIENTES", ganchos_recientes()).replace("METODO", METODO)
            if tec: reglas += tecnicas.receta(tec)
            if t.get("serie_cap"):
                sc = t["serie_cap"]
                reglas += (f"\n- SERIE: este es el CAPÍTULO {sc['n']} de {sc['total']} de la serie \"{sc['serie']}\". La primera frase sigue siendo la escena rara;"
                           f" la segunda dice \"Capítulo {sc['n']}\". Justo antes del cierre di: \"En el capítulo {sc['n'] + 1}: {sc['siguiente']}.\""
                           if sc.get("siguiente") else f"\n- SERIE: este es el ÚLTIMO capítulo ({sc['n']}) de la serie \"{sc['serie']}\"; dilo en la segunda frase.")
            prueba = ("\n\nEXPERIMENTO (solo en este reel; si choca con una regla de arriba, manda el experimento): " + EXPERIMENTOS[exp]) if exp and EXPERIMENTOS[exp] else ""
            g = gemini(reglas + ("" if exp else contexto) + prueba + "\n\nJuego: " + t["juego"] + "\nTema: " + t["tema"] + "\nNotas (fuente): " + t.get("notas", "")
                       + ("\nCrédito: " + t["credito"] if t.get("credito") else ""))
            if not g: return None
            W = palabras(g["texto"])
            ok = "Mira" in W and (t.get("tipo") == "historia" or "Guarda" in W)
            problema = cumple_metodo(g, P["voz_cierre"])  # 20-dic: la revisión rechaza el guion que no sigue el método
            if problema: print("Guion rechazado (método):", problema); ok = False
            if ok:  # el juez: otra llamada a Gemini califica el guion contra las reglas
                j = gemini("Eres un editor exigente de reels de videojuegos. Califica de 1 a 10 este guion según estas reglas"
                           " y según si engancha en los primeros 3 segundos, deja una pregunta con una escena, trae algo nuevo cada 10-15 s"
                           " y guarda la respuesta para el final. Devuelve SOLO JSON {\"nota\": n, \"problema\": \"...\"}.\n\nREGLAS:\n"
                           + reglas + prueba + "\n\nGUION:\n" + g["texto"])
                print("Juez:", j)
                ok = j and j.get("nota", 0) >= 7
            g["tarjetas"] = [c for c in g.get("tarjetas", []) if c.get("desde") in W and c.get("hasta") in W]
            if ok and t.get("tipo") == "truco" and len(g["tarjetas"]) < 2 and intento < 2:
                print("Pocos apoyos visuales en pantalla (", len(g["tarjetas"]), "): repito el guion."); ok = False
            if ok: break
        else:
            print("Gemini no cumplió las reglas para", t["clave"]); continue
        escenas = None
        if t.get("tipo") == "truco" and t.get("auto_truco"):  # 17-dic: lo que dice la voz tiene que verse en pantalla
            try: escenas = escenas_del_truco(g["texto"], t)
            except Exception as e: print("No pude armar las escenas:", type(e).__name__, str(e)[:120])  # noqa: BLE001
            if not escenas:
                print("Truco sin fotos de lo que se nombra, no lo hago:", t["clave"]); t["sin_fotos"] = True
                json.dump(temas, open(TEMAS, "w"), ensure_ascii=False, indent=1); continue
        C = {"clave": t["clave"], "serie": t.get("serie", ("LA HISTORIA DE " if t.get("tipo") == "historia" else "SECRETOS DE ") + t["juego"].upper()), "titulo": g["titulo"],
             "video": (t.get("tipo") == "historia" and not t["video"].startswith("rama:") and clip_xbox(t.get("juego"))) or t["video"], "credito": t.get("credito", ""), "voz": elegir_voz(t["clave"], t.get("tipo")), "musica": t.get("musica", "aventura"),
             "texto": g["texto"], "palabra_revelacion": "Mira", "tarjetas": g["tarjetas"],
             "publicacion": g.get("publicacion", ""), "hecho_por": "gemini", "metodo": "pregunta-giros-respuesta", "giros": g.get("giros", []),
             "pagina": pagina, "cierre": P["cierre"], "logo": P["logo"], "tipo": t.get("tipo", "truco"), "juego": t.get("juego", ""), "mezcla": "28-dic"}
        if t.get("tipo") == "truco" and t.get("credito") and t["credito"].split()[0] not in C["publicacion"]:
            C["publicacion"] += "\nTruco: " + t["credito"]  # crédito al jugador siempre
        if t.get("mapa"): C["mapa"] = t["mapa"]
        if t.get("imagenes"): C["imagenes"] = t["imagenes"]
        if escenas: C["escenas"] = escenas
        if t.get("momentos"): C["momentos"] = t["momentos"]
        if tec: C["tecnica"] = tec
        if exp:
            C["experimento"] = exp
            if exp == "musica_suspenso": C["musica"] = "suspenso"
            if exp == "musica_libre": C["musica"] = "libre"
        if os.environ.get("FORZAR_ANIMADO") == "si":  # 20-dic: prueba de reels con imágenes animadas (gratis)
            try:
                anim = imagenes_animadas(C, t["juego"])
                if anim: C["animado"] = anim; C["escenas"] = []; C.pop("imagenes", None)
                else: print("No salieron suficientes imágenes animadas para", t["clave"]); continue
            except Exception as e: print("Imágenes animadas falló:", str(e)[:120]); continue  # noqa: BLE001
        os.makedirs(COLA, exist_ok=True)
        f = os.path.join(COLA, "zz_" + t["clave"] + ".json")
        C["ia"] = _IA_ULTIMA[0] or "guardado"  # 19-dic: qué IA lo escribió (el medidor compara cuál rinde más)
        json.dump(C, open(f, "w"), ensure_ascii=False, indent=1)
        return f
    return None

def elegir_voz(clave, tipo=None):
    """17-dic 7:14 pm: el dueño eligió Alonso, Paloma y Jorge como narradores principales, rotando.
    Dalia queda solo en una minoría de historias (1 de cada 5) para comparar. El medidor compara vistas por narrador.
    FORZAR_VOZ sirve para reels de prueba."""
    if os.environ.get("FORZAR_VOZ"): return os.environ["FORZAR_VOZ"]
    import hashlib
    n = int(hashlib.md5(str(clave).encode()).hexdigest(), 16)
    if tipo == "historia" and n % 5 == 0: return "dalia"
    return ("alonso", "paloma", "jorge")[(n // 5) % 3]

def ordenar_pie(pub, texto=""):
    """18-dic (medidor: el pie que empieza con "Descubre… Tráiler oficial" suena a anuncio): el pie de foto
    empieza con una pregunta y los créditos (tráiler, truco) van al final, antes de los hashtags."""
    try:
        tags = list(dict.fromkeys(re.findall(r"#\w+", pub)))
        sin = re.sub(r"\s*#\w+", " ", pub)
        frases = [f.strip() for f in re.split(r"(?<=[.!?…])\s+|\n+", sin) if f.strip()]
        es_credito = lambda f: re.search(r"tr[aá]iler oficial|^\W*truco:|^\W*cr[eé]dito", f, re.I)
        cred = [f for f in frases if es_credito(f)]
        cuerpo = [f for f in frases if f not in cred]
        if cuerpo and not cuerpo[0].rstrip().endswith("?"):
            q = next((x.strip() for x in re.split(r"(?<=[.!?])\s+", texto) if x.strip().endswith("?")), "")
            if q and len(q) <= 110: cuerpo.insert(0, q)
        return " ".join(cuerpo) + ("\n" + " ".join(cred) if cred else "") + ("\n" + " ".join(tags) if tags else "")
    except Exception:  # noqa: BLE001
        return pub

def pagina_de_guion(f):
    try: return json.load(open(f)).get("pagina", "nivelpro")
    except Exception: return None  # noqa: BLE001

def clip_xbox(juego):
    """18-dic: si el dueño subió un clip PROPIO de ese juego (Xbox -> OneDrive -> rama privada clips-xbox), se usa una sola vez.
    Si no hay clips o la rama no existe, devuelve "" y la fábrica sigue con tráileres, web y Gemini."""
    if not juego: return ""
    try:
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "clips-xbox"], cwd=RAIZ, capture_output=True, timeout=120, check=True)
        indice = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:clips.json"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout)
    except Exception: return ""  # noqa: BLE001
    usados_f = os.path.join(RAIZ, "temas", "clips_usados.txt")
    usados = set(open(usados_f).read().split()) if os.path.exists(usados_f) else set()
    norm = lambda t: set(re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split())
    for c in sorted(indice, key=lambda c: c.get("fecha", ""), reverse=True):
        if not (norm(juego) <= norm(c.get("juego")) or norm(c.get("juego")) <= norm(juego)) or not norm(c.get("juego")): continue
        if c["archivo"] in usados and os.environ.get("CLIPS_UNA_VEZ") == "si": continue  # 20-dic: un clip sirve para varios reels (cortes distintos)
        open(usados_f, "a").write(c["archivo"] + "\n"); print("Clip propio de Xbox para", juego, ":", c["archivo"])
        return "rama:clips-xbox/" + c["archivo"]
    return ""

def completar(f):
    """Los guiones escritos a mano (Claude) traen el juego pero no el video ni el cierre: se completan aquí, sin Gemini.
    Devuelve False si no hay video para ese juego (el guion se queda para otro día)."""
    C = json.load(open(f))
    P = PAGINAS.get(C.get("pagina", "nivelpro"), PAGINAS["nivelpro"])
    cambio = False
    if not C.get("video") and C.get("juego") and C.get("tipo") != "truco":
        C["video"] = clip_xbox(C["juego"]); cambio = bool(C["video"])
    if not C.get("video") and C.get("juego"):
        sys.path.insert(0, os.path.join(RAIZ, "motor"))
        import temas_auto
        C["video"] = temas_auto.video_de(C["juego"])[0]; cambio = True
        if not C["video"] and con_clips(C): C["video"] = "despensa:" + C["juego"]  # 28-dic
        if not C["video"]: print("Sin video para", C["juego"], ": este guion espera."); return False
    if C.get("voz") in (None, "", "dalia", "salome", "gonzalo") and not C.get("voz_elegida"):  # 17-dic: Alonso/Paloma
        C["voz"] = elegir_voz(C.get("clave") or os.path.basename(f), C.get("tipo")); C["voz_elegida"] = True; cambio = True
    for k, v in (("cierre", P["cierre"]), ("logo", P["logo"]), ("voz", "alonso" if not C.get("idioma") else C.get("voz")), ("palabra_revelacion", "Mira"), ("musica", "aventura")):
        if not C.get(k) or (k == "cierre" and C[k] != v): C[k] = v; cambio = True  # el cierre siempre el de hoy de la página
    if cambio: json.dump(C, open(f, "w"), ensure_ascii=False, indent=1)
    return True

def de_reserva(pagina):
    """Plan C (17-dic): Gemini falló y no hay guiones en la cola: pasa a la cola uno de la reserva (primero los de esta página)."""
    r = sorted(glob.glob(os.path.join(RESERVA, "*.json")))
    r = [x for x in r if con_clips(x)]  # 28-dic
    r = [x for x in r if pagina_de_guion(x) == pagina and _sirve_para(pagina, x)] or [x for x in r if _sirve_para(pagina, x)]
    if not r: return None
    os.makedirs(COLA, exist_ok=True)
    f = os.path.join(COLA, os.path.basename(r[0])); shutil.move(r[0], f); _tomar_para(pagina, f)
    print("Uso un guion de la reserva:", os.path.basename(f)); return f

def espera_fondo(f):
    """20-dic: un guion rechazado por fondo repetido espera 24 h en la cola (hasta que haya video libre del juego)."""
    # 23-dic: 24 h frenaban 23 guiones en árabe; la despensa trae pedacitos nuevos varias veces al día, así que se
    # reintenta a las 6 h (el bloqueo de tomas repetidas sigue igual de duro). FONDO_ESPERA_H lo cambia.
    try: return time.time() - json.load(open(f)).get("fondo_espera", 0) < float(os.environ.get("FONDO_ESPERA_H", "6")) * 3600
    except Exception: return False  # noqa: BLE001

# 28-dic: las páginas que venden no llevan juegos de Microsoft ni de Rockstar (reglas de uso de esas editoras).
VENDEN = {"nivelpro", "gamepassbogota", "kratox", "gpultimate", "nexseller", "mitienda"}
sys.path.insert(0, os.path.join(RAIZ, "motor")); from fuentes import NO_VENTA as _MS_RS  # 30-dic: la lista vive en fuentes.py; publicar.py usa la misma

def prohibido_en(pagina, C):
    return pagina in VENDEN and bool(_MS_RS.search(" ".join(str(C.get(k, "")) for k in ("juego", "titulo", "clave", "video")).replace("_", " ")))

def _idioma_pag(pg): return pg if pg in IDIOMAS else "es"

class _Tarde(Exception): pass

def _con_tope(seg, fn, *a):
    """28-dic: corta una tarea que se alarga (Gemini sin cupo buscando temas) para que la tanda guarde lo hecho."""
    import signal
    def _h(*_): raise _Tarde(f"pasaron {seg} s")
    viejo = signal.signal(signal.SIGALRM, _h); signal.alarm(seg)
    try: return fn(*a)
    finally: signal.alarm(0); signal.signal(signal.SIGALRM, viejo)

_SIN_CUPO = [False]  # 28-dic: si Gemini ya falló en esta corrida, no se vuelve a esperar por él

def de_reserva_hay(pagina):
    return any(_sirve_para(pagina, x) and con_clips(x) for x in glob.glob(os.path.join(RESERVA, "*.json")))

def _sirve_para(pagina, x):
    """28-dic: un guion de la cola sirve para esta página si es del mismo idioma y no está prohibido en ella (sin GTA si ya no queda)."""
    try: C = json.load(open(x))
    except Exception: return False  # noqa: BLE001
    if _idioma_pag(C.get("pagina", "nivelpro")) != _idioma_pag(pagina) or prohibido_en(pagina, C): return False
    if pagina in VENDEN and C.get("pagina") not in VENDEN and re.search(r"suscr|canal", C.get("texto", ""), re.I): return False  # su texto habla del canal de YouTube
    return not (_SIN_GTA[0] and _es_gta(C))

def _tomar_para(pagina, x):
    C = json.load(open(x))
    if C.get("pagina") != pagina: C["pagina_original"] = C.get("pagina"); C["pagina"] = pagina; json.dump(C, open(x, "w"), ensure_ascii=False, indent=1)
    return x

def pista_temprana(f, pagina):
    """Prueba de 10 trucos de YouTube: la primera pista suena entre los segundos 3 y 5 y "Guarda este video" va después. Sin IA."""
    import tecnicas
    C = json.load(open(f))
    if not tecnicas.toca_pista(C, pagina, COLA, HECHOS, RESERVA): return
    json.dump(tecnicas.poner_pista(C), open(f, "w"), ensure_ascii=False, indent=1); print("PISTA TEMPRANA en", C.get("clave"))

def uno(pagina="nivelpro"):
    try: import candado; candado.libre()  # 1-ene: un candado viejo de git dejaba la tanda sin clips ni datos
    except Exception: pass  # noqa: BLE001
    try: import despensa_clips; despensa_clips._US.clear()  # 28-dic: el reel anterior ya gastó clips: se cuentan otra vez
    except Exception: pass  # noqa: BLE001
    pendientes = [x for x in sorted(glob.glob(os.path.join(COLA, "*.json"))) if not espera_fondo(x) and not os.path.basename(x).startswith(FORMATOS_PROHIBIDOS) and con_clips(x)]
    # 17-dic: primero un guion ya escrito para ESTA página (la despensa); si no hay, Gemini escribe uno.
    # Plan B: si Gemini falla (sin cupo, caído), se usa cualquier guion ya escrito de la despensa.
    propios = [x for x in pendientes if pagina_de_guion(x) == pagina and _sirve_para(pagina, x)]
    if _SIN_GTA[0]:  # 23-dic: sin GTA 6 libre, otros juegos (también Secretos de GTA 6)
        try: propios = [x for x in propios if not _es_gta(json.load(open(x)))]
        except Exception: pass  # noqa: BLE001
    if pagina in IDIOMAS and not propios: print("No hay guiones traducidos para", pagina); return None
    if len(propios) > 1:  # 22-dic: que una página no muestre dos reels seguidos del mismo juego y el mismo estilo
        try:
            ult = [json.load(open(x)) for x in sorted(glob.glob(os.path.join(HECHOS, "*.json")), key=os.path.getmtime)[-40:] if not x.endswith(".fallo.json")]
            ult = [c for c in ult if c.get("pagina") == pagina][-2:]
            ya = {(c.get("juego"), c.get("tipo")) for c in ult}; ya_j = {c.get("juego") for c in ult[-1:]}
            def _peso(x):
                try: c = json.load(open(x))
                except Exception: return 2  # noqa: BLE001
                return (2 if (c.get("juego"), c.get("tipo")) in ya else 1 if c.get("juego") in ya_j else 0)
            propios.sort(key=_peso)
        except Exception as e: print("Orden por variedad no aplicado:", str(e)[:80])  # noqa: BLE001
    if propios: f = propios[0]
    elif (pagina in VENDEN or _SIN_CUPO[0]) and de_reserva_hay(pagina):  # 28-dic: primero los guiones ya escritos; Gemini sin cupo gastaba la hora entera buscando temas
        f = de_reserva(pagina)
    elif _SIN_CUPO[0]:
        otros = [x for x in pendientes if _sirve_para(pagina, x)]
        if not otros: print("Sin cupo de Gemini y sin guion para", pagina); return None
        f = _tomar_para(pagina, otros[0])
    else:
        try: f = _con_tope(int(os.environ.get("TOPE_TEMA_S", "900")), guion_desde_tema, pagina)
        except Exception as e:  # noqa: BLE001
            # 28-dic: antes tomaba el primer guion de la cola aunque fuera de otro idioma (una tanda de Facebook armaba reels en árabe)
            _SIN_CUPO[0] = True
            otros = [x for x in pendientes if _sirve_para(pagina, x)]
            f = de_reserva(pagina) or (_tomar_para(pagina, otros[0]) if otros else None)
            if f: print("Gemini falló (", type(e).__name__, "): uso un guion ya escrito para", pagina)
            else: print("Gemini falló y no hay guion que sirva para", pagina, ": paso a la siguiente página."); return None
        if f and prohibido_en(pagina, json.load(open(f))):  # tema nuevo de Microsoft o Rockstar: se guarda para Secretos Gamer
            _tomar_para("secretosgamer", f); print("Juego de Microsoft o Rockstar: lo guardo para Secretos Gamer y busco otro para", pagina)
            otros = [x for x in pendientes if _sirve_para(pagina, x)]
            f = de_reserva(pagina) or (_tomar_para(pagina, otros[0]) if otros else None)
        if not f: f = de_reserva(pagina)
    if not f: return None
    if not completar(f):
        otros = [x for x in pendientes if x != f and os.path.exists(x) and _sirve_para(pagina, x) and completar(x)]
        if not otros: return None
        f = _tomar_para(pagina, otros[0])
    try: poner_meta(f); serie_y_comentario(f)
    except Exception as e: print("Meta o serie no puesta:", str(e)[:80])  # noqa: BLE001
    try: pista_temprana(f, pagina)
    except Exception as e: print("Pista no puesta:", type(e).__name__, str(e)[:80])  # noqa: BLE001
    C = json.load(open(f))
    try:  # 23-dic: revisar ANTES de armar: un tema o gancho casi igual a otro del mismo idioma no se arma (se aparta, no se bota)
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import parecidos
        if parecidos.ya_salio(C):
            os.makedirs(HECHOS, exist_ok=True); shutil.move(f, os.path.join(HECHOS, C["clave"] + ".ya_salio.json"))
            print("YA SALIÓ en su canal, no se repite:", C["clave"]); CONTEO["antes"] += 1; return ""
        otro = parecidos.guion_parecido(C)
        if otro:
            os.makedirs(HECHOS, exist_ok=True); shutil.move(f, os.path.join(HECHOS, C["clave"] + ".tema_parecido.json"))
            print("TEMA PARECIDO antes de armar:", C["clave"], "se parece a", otro); CONTEO["antes"] += 1; return ""
    except Exception as e: print("Control de tema no corrió:", str(e)[:80])  # noqa: BLE001
    if C.get("animado") and os.environ.get("RESPALDO_ANIMADO", "si") != "si":  # 30-dic: con clips del juego, no con ilustraciones quietas (no se publican)
        for x in ("animado", "experimento_fondo", "wan"): C.pop(x, None)
        json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); print("Cambio las ilustraciones quietas por clips del juego:", C["clave"])
    try:  # 30-dic: guion para YouTube con la frase de venta de otra página: se limpia aquí y no se bota
        if C.get("pagina") in ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es"):
            import revisor_texto, rehacer_youtube
            malos = revisor_texto.problemas(C["texto"], C.get("idioma") or "es", True)
            if malos and all(m.startswith("venta en YouTube") for m in malos):
                N, quedan = rehacer_youtube.rehacer(C)
                if not quedan: N["clave"], N["voz"], N["voz_elegida"] = C["clave"], C.get("voz"), C.get("voz_elegida", True); C = N; json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); print("Le quité la frase de venta a", C["clave"])
    except Exception as e: print("No pude limpiar la venta:", str(e)[:80])  # noqa: BLE001
    CONTEO["armados"] += 1
    env_r = dict(os.environ)
    for intento in range(3):  # reintentar 2 veces si falla (internet, servicio de voz, video que no baja)
        r = subprocess.run(["python3", os.path.join(RAIZ, "motor", "hacer_reel.py"), f], env=env_r, stderr=subprocess.PIPE, text=True, errors="replace")
        if r.stderr: print(r.stderr[-3000:].rstrip(), flush=True)  # 28-dic: se guarda para saber el motivo
        if r.returncode == 0: break
        if r.returncode in (9, 10) and intento < 2:  # 23-dic: terminado pero parecido u oscuro: otra vez con OTRAS tomas, no se bota
            CONTEO["terminados_rechazados"] += 1; env_r["FONDOS_OTRAS"] = str(intento + 1)
            print("Terminado y rechazado (", "parecido" if r.returncode == 10 else "arranque oscuro", "): lo rearmo con otras tomas"); continue
        if r.returncode == 7 and intento < 2 and not env_r.get("FONDOS_INTENTOS"):  # 24-dic: antes de rendirse, busca con más paciencia y otras tomas
            env_r["FONDOS_INTENTOS"] = "150"; env_r["FONDOS_OTRAS"] = "b"; print("Fondo repetido: busco otra vez con más tomas de la despensa"); continue
        if r.returncode == 7 and not C.get("animado") and os.environ.get("RESPALDO_ANIMADO", "si") == "si":
            # 21-dic ("nada repetitivo"): si no queda video libre, el mismo truco sale con imágenes propias animadas
            # (ilustraciones nuevas de cada momento + movimiento), que nunca repiten fondo.
            try:
                anim = imagenes_animadas(C, C.get("juego") or "Grand Theft Auto VI")
                if anim:
                    C["animado"] = anim; C["experimento_fondo"] = "animado_por_fondo_repetido"
                    json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); print("Fondo repetido: lo hago con imágenes animadas propias."); continue
            except Exception as e: print("Respaldo animado falló:", str(e)[:100])  # noqa: BLE001
        if r.returncode == 8:  # 22-dic: texto dañado (revisor_texto): no se reintenta, se aparta para rehacer el guion
            os.makedirs(HECHOS, exist_ok=True); shutil.move(f, os.path.join(HECHOS, C["clave"] + ".texto_malo.json"))
            anotar_causa("texto_danado"); print("TEXTO DAÑADO", C["clave"]); return ""
        if r.returncode == 7 and _es_gta(C) and not _SIN_GTA[0]:
            _SIN_GTA[0] = True; print("Ya no queda GTA 6 libre: el resto de la corrida va con otros juegos grandes.")
        if r.returncode == 7:  # 20-dic: fondo repetido: no se reintenta; el guion queda en la cola para otro día
            anotar_causa("sin_tomas_libres"); C["fondo_espera"] = time.time(); json.dump(C, open(f, "w"), ensure_ascii=False, indent=1)
            print("Fondo repetido: dejo", C["clave"], "en la cola para cuando haya video libre."); return ""
        print(f"Intento {intento + 1} falló para", C["clave"]); time.sleep(30)
    os.makedirs(HECHOS, exist_ok=True)
    if r.returncode != 0:  # no se pudo (video caído, etc.): se aparta para no trabarse
        import respaldos; por = respaldos.causa(r.returncode, r.stderr or ""); anotar_causa(por)
        if (por in respaldos.TEMPORAL or por == "codigo_roto") and C.get("esperas_tecnicas", 0) < 4:
            # 28-dic: si se cayó la voz, un servicio o el programa, el guion no tiene la culpa: vuelve a la cola y se intenta en unas 2 h
            C["esperas_tecnicas"] = C.get("esperas_tecnicas", 0) + 1; C["fondo_espera"] = time.time() - (float(os.environ.get("FONDO_ESPERA_H", "6")) - 2) * 3600
            json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); print("FALLA PASAJERA (", por, "):", C["clave"], "vuelve a la cola"); return ""
        shutil.move(f, os.path.join(HECHOS, C["clave"] + ".fallo.json")); print("FALLO", C["clave"]); return ""
    shutil.move(f, os.path.join(HECHOS, C["clave"] + ".json"))
    shutil.rmtree(os.path.join(RAIZ, "reels", "escenas", C["clave"]), ignore_errors=True)  # 20-dic: escenas ya usadas
    pub = ordenar_pie(C.get("publicacion") or (C["titulo"] + ". Guarda este video para cuando lo intentes."), C.get("texto", ""))
    try:  # 22-dic: limpia Fuentes repetido, letras raras, relleno y (en YouTube) venta y hashtags de páginas
        import revisor_texto
        pub = revisor_texto.limpiar_publicacion(pub, C.get("pagina") in ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es"))
    except Exception as e: print("revisor de texto:", str(e)[:80])  # noqa: BLE001
    fc = os.path.join(RAIZ, "salida", C["clave"] + "_creditos.txt")  # 20-dic: créditos de cada fuente del fondo
    if os.path.exists(fc) and open(fc).read().strip():
        pub += "\nCréditos de video: " + "; ".join(x for x in open(fc).read().split("\n") if x.strip()) + "."
    jt = (C.get("juego") or C.get("serie") or C.get("clave", "")).lower()
    try:  # 20-dic: el aviso que pide cada editora sale de la lista central temas/fuentes.json
        import fuentes; av = fuentes.aviso(jt)
        if av and av not in pub: pub += "\n" + av
    except Exception as e: print("Aviso de editora no puesto:", str(e)[:60])  # noqa: BLE001
    try:  # 22-dic: créditos y avisos en el idioma del canal
        import revisor_texto; pub = revisor_texto.traducir_creditos(pub, C.get("idioma"))
    except Exception as e: print("Créditos sin traducir:", str(e)[:60])  # noqa: BLE001
    with open(os.path.join(RAIZ, "salida", C["clave"] + "_publicacion.txt"), "w") as o: o.write(pub + "\n")
    with open(os.path.join(RAIZ, "salida", C["clave"] + "_pagina.txt"), "w") as o: o.write(C.get("pagina", "nivelpro") + "\n")
    print("HECHO", C["clave"]); return C["clave"]

def despensa(n):
    """Plan B (17-dic): justo después de que Gemini renueva su cupo (3 am Colombia), escribe n guiones y los
    deja en reels/cola/. Las corridas que arman reels usan primero esos guiones, así un día con Gemini caído
    o sin cupo igual salen reels."""
    escritos, fallas = [], 0
    ya = sum(1 for x in glob.glob(os.path.join(COLA, "*.json")) if con_clips(x))  # 28-dic: los que esperan clips no cuentan como cola llena
    if ya >= 2 * n:  # 17-dic: si la cola ya tiene guiones de sobra (p. ej. los escritos por Claude), no gastar Gemini
        print("DESPENSA llena:", ya, "guiones en la cola; hoy no gasto Gemini.")
        with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as o: o.write("guiones=0\n")
        return
    t_ini = time.time()
    for i in range(n + 3):
        if len(escritos) >= n or fallas >= 2: break
        if time.time() - t_ini > 45 * 60: print("Se acabó el tiempo de la despensa: guardo lo escrito."); break  # 21-dic
        pag = ROTACION[(i + _ROT0) % len(ROTACION)]
        try:
            f = guion_desde_tema(pag)
        except Exception as e:  # noqa: BLE001
            fallas += 1; print("Gemini no pudo escribir (", type(e).__name__, str(e)[:120], ")"); continue
        if f: escritos.append(os.path.basename(f)); print("GUION", pag, os.path.basename(f))
    print("DESPENSA", len(escritos), "guiones nuevos;", len(glob.glob(os.path.join(COLA, "*.json"))), "en total.")
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as o:
        o.write("guiones=" + str(len(escritos)) + "\n")

TRADUCIR = """Traduce este guion de un reel de videojuegos (truco, historia o noticia) del español al IDIOMA, natural, como lo diría un creador nativo de Shorts de videojuegos.
Devuelve JSON con: "titulo" (máx 45 letras), "texto" (la narración completa traducida), "palabras" (lista: para cada palabra clave original, la
palabra EXACTA del texto traducido que la reemplaza, una sola palabra tal como aparece en "texto", en el mismo orden), "etiquetas" (lista con cada
etiqueta traducida en MAYÚSCULAS, mismo orden), "guarda" (la palabra con que empieza la frase de guardar el video), "mira" (la palabra con que
empieza la frase que muestra el mapa o los códigos), "publicacion" (texto para la publicación de YouTube Shorts con 1 pregunta y hashtags, incluye #Shorts).
Reglas: cambia la frase final de WhatsApp por "CIERRE". Los números de códigos dilos en palabras. No inventes datos nuevos.
EXTRA_IDIOMA
Palabras clave originales: PALABRAS
Etiquetas originales: ETIQUETAS
Texto original: TEXTO"""
IDIOMA_DE = {"en": ("inglés", "gta6secrets", ["en_andrew", "en_brian", "en_ava"], "Subscribe for more GTA 6 secrets.", "GTA 6 SECRETS"),
             "de": ("alemán", "gta6de", ["de_conrad", "de_florian", "de_seraphina"], "Abonniere für mehr GTA 6 Geheimnisse.", "GTA 6 GEHEIMNISSE"),
             "ar": ("árabe estándar", "gta6ar", ["ar_hamed", "ar_shakir", "ar_zariyah"], "اشترك لمزيد من أسرار GTA 6.", "أسرار GTA 6")}

def arreglar_palabras_traduccion(N, toks, lim):
    """22-dic: los reels de historia traducidos fallaban todos ("La palabra X no está en el texto narrado"): sus tarjetas
    y marcas seguían con palabras en español. Las tarjetas se quitan; Guarda y Mira se ponen en palabras que sí existen."""
    N.pop("tarjetas", None)
    if N.get("palabra_guarda") and lim(N["palabra_guarda"]) not in toks: N.pop("palabra_guarda", None)
    if not N.get("palabra_revelacion") or lim(N["palabra_revelacion"]) not in toks:
        cand = [t for t in toks[int(len(toks) * 0.65):int(len(toks) * 0.85)] if len(t) > 2 and toks.count(t) == 1]
        N["palabra_revelacion"] = cand[0] if cand else toks[int(len(toks) * 0.7)]
    if N.get("palabra_cierre") and lim(N["palabra_cierre"]) not in toks:
        cand = [t for t in toks[int(len(toks) * 0.88):] if len(t) > 2 and toks.count(t) == 1]
        N["palabra_cierre"] = cand[0] if cand else toks[-3]
    m = N.get("mapa")
    if m:
        if lim(str(m.get("desde", ""))) not in toks: m["desde"] = N["palabra_revelacion"]
        if lim(str(m.get("hasta", ""))) not in toks: m["hasta"] = N["palabra_cierre"]

def turnos_traducir(base, ya, minimo=4):
    """28-dic: da (guion, idioma) uno por uno. Primero el idioma con menos guiones esperando (en empate, árabe: 21-dic, "podrías
    hacer más en árabe"); en ese idioma, truco o historia según la mezcla 3 a 1. Si falta el tipo que toca, solo usa el otro
    cuando al idioma le quedan menos de `minimo` guiones, para que ningún canal se quede vacío."""
    prio = [x.strip() for x in os.environ.get("IDIOMAS_PRIORIDAD", "ar,en,de").split(",")]; solo = os.environ.get("TRADUCIR_SOLO"); probados = set()
    while True:
        espera = {lg: sum(1 for x in glob.glob(os.path.join(COLA, lg + "_*.json")) if con_clips(x)) for lg in IDIOMA_DE}  # 28-dic: solo los que tienen clips
        for lg in sorted(IDIOMA_DE, key=lambda x: (espera[x], prio.index(x) if x in prio else 9)):
            if solo and lg not in solo.split(","): continue
            libres = [C for C in base if f"{lg}_{C['clave']}" not in ya and (lg, C["clave"]) not in probados
                      and con_clips(dict(C, idioma=lg, pagina=IDIOMA_DE[lg][1]))]  # 28-dic: se traduce lo que tiene clips libres en ese idioma
            if TRUCOS_POR_HISTORIA:
                toca = toca_truco(IDIOMA_DE[lg][1]); bien = [C for C in libres if (C.get("tipo") == "truco") == toca]
                libres = bien or (libres if espera[lg] < minimo else [])
            if libres: probados.add((lg, libres[0]["clave"])); yield libres[0], lg; break
        else: return

def traducir_hechos(maximo=2):
    """19-dic (pedido del dueño): cada truco de GTA 6 en español sale también en inglés y alemán, con el mismo video
    (escenas, mapas e imágenes) y solo otra voz y otros subtítulos. Traduce con Gemini o, si no hay cupo, con Gemma."""
    hechos = 0
    ya = set()
    for d in (COLA, HECHOS, os.path.join(RAIZ, "reels/idiomas_pendientes")):
        for x in glob.glob(os.path.join(d, "*.json")):
            ya.add(os.path.basename(x).split(".")[0])
            try:
                o = json.load(open(x)).get("origen")
                if o: ya.add(os.path.basename(x)[:2] + "_" + o)
            except Exception: pass  # noqa: BLE001
    # 21-dic MULTIPLICADOR: se traducen primero los trucos que más vistas y guardados tuvieron (medidor/ultimo.json)
    vistas = []
    try:
        subprocess.run(["git", "-C", RAIZ, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, capture_output=True, timeout=60)
        vistas = json.loads(subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/ultimo.json"], capture_output=True, text=True).stdout or "[]")
    except Exception: pass  # noqa: BLE001
    def puntos(f):
        try: C = json.load(open(f))
        except Exception: return 0  # noqa: BLE001
        cab = [x[:30].lower() for x in (C.get("titulo", ""), C.get("publicacion", ""), C.get("texto", "")) if len(x) > 12]
        return max([(v.get("vistas") or 0) + 20 * ((v.get("guardados") or 0) + (v.get("compartidos") or 0)) for v in vistas
                    if any(c and c in str(v.get("texto", "")).lower() for c in cab)] or [0])
    todos = sorted(glob.glob(os.path.join(HECHOS, "*.json")), key=os.path.getmtime, reverse=True)  # 28-dic: sin tope de 80 (en la nube todos tienen la misma fecha y quedaban trucos sin mirar)
    def _gta(f):
        try: return "vi" in str(json.load(open(f)).get("juego", "")).lower().split()[-1:]
        except Exception: return False  # noqa: BLE001
    base = []
    for f in sorted(todos, key=lambda f: (not _gta(f), -puntos(f))):  # 23-dic: GTA 6 primero
        try: C = json.load(open(f))
        except Exception: continue
        if C.get("idioma") or C.get("tipo") not in ("truco", "noticia", "historia") or os.path.basename(f).startswith(FORMATOS_PROHIBIDOS) or f.endswith((".fallo.json", ".tema_parecido.json", ".texto_malo.json")) or C.get("clave", "").startswith(("errocode_", "kratox_")): continue
        try:  # 22-dic: lo retenido por parecerse a otro no se traduce
            import parecidos
            if C.get("clave") in parecidos.retenidos(): continue
        except Exception: pass  # noqa: BLE001
        base.append(C)
    if True:  # 28-dic: el turno (idioma y truco o historia) lo da turnos_traducir; antes era un guion a la vez en los tres idiomas
        for C, lg in turnos_traducir(base, ya):
            if hechos >= maximo: break
            es_gta = "vi" in str(C.get("juego", "")).lower().split()[-1:]
            nombre, pag, voces, cierre, serie = IDIOMA_DE[lg]
            # 22-dic (el dueño: "en árabe ... podemos subir los reels de otros juegos ... para hacer pruebas"): el canal árabe
            # recibe también otros juegos; 23-dic: inglés y alemán también (GTA 6 primero).
            if not es_gta:  # 23-dic (el dueño): los canales de GTA 6 también llevan otros juegos grandes, GTA 6 primero
                cierre, serie = {"ar": ("اشترك لمزيد من أسرار الألعاب.", "أسرار الألعاب"), "en": ("Subscribe for more gaming secrets.", "GAMING SECRETS"),
                                 "de": ("Abonniere für mehr Gaming-Geheimnisse.", "GAMING GEHEIMNISSE")}[lg]
            clave = f"{lg}_{C['clave']}"
            if clave in ya or hechos >= maximo: continue
            pal = [e["palabra"] if isinstance(e["palabra"], str) else e["palabra"][0] for e in C.get("escenas", [])]
            try:
                _extra = ("En árabe escribe TODOS los nombres propios (juegos, personajes, lugares, contenidos descargables, marcas) con letras "
                          "árabes según cómo suenan, por ejemplo رزيدنت إيفل; la única palabra en letras latinas permitida es GTA. "
                          "Pon puntos y comas árabes (، .) cada pocas palabras para que la voz haga pausas.") if lg == "ar" else ""
                T = gemini(TRADUCIR.replace("EXTRA_IDIOMA", _extra).replace("IDIOMA", nombre).replace("PALABRAS", json.dumps(pal, ensure_ascii=False))
                           .replace("ETIQUETAS", json.dumps([e["etiqueta"] for e in C.get("escenas", [])], ensure_ascii=False)).replace("TEXTO", C["texto"]))
            except Exception as e:  # noqa: BLE001
                print("No pude traducir", clave, str(e)[:100]); return hechos
            try:
                texto = T["texto"].replace("CIERRE", cierre).strip()
                if cierre not in texto: texto += " " + cierre
                N = json.loads(json.dumps(C)); N.update(idioma=lg, pagina=pag, clave=clave, titulo=T["titulo"], serie=serie, texto=texto,
                                                         voz=voces[hash(clave) % len(voces)], palabra_guarda=T.get("guarda", ""), palabra_revelacion=T.get("mira", ""),
                                                         palabra_cierre=cierre.split()[0], publicacion=T["publicacion"])
                N.pop("cierre", None); N.pop("voz_elegida", None); N["origen"] = C["clave"]; N["mezcla"] = "28-dic"; N["ia_traduccion"] = _IA_ULTIMA[0]
                lim = lambda w: w.strip("¿?¡!.,:;…\"«»؟،؛")
                toks = [lim(w) for w in texto.split()]
                N.setdefault("escenas", [])  # 21-dic: las historias no traen escenas
                arreglar_palabras_traduccion(N, toks, lim)  # 22-dic: tarjetas y marcas en el idioma nuevo
                for e, p, t in zip(N["escenas"], T.get("palabras", []), T.get("etiquetas", [])):
                    n = e["palabra"][1] if isinstance(e["palabra"], list) else 1
                    if toks.count(lim(p)) < n: n = toks.count(lim(p))
                    e["palabra"] = [lim(p), n] if n > 1 else lim(p); e["etiqueta"] = str(t).upper()[:40]
                faltan = [w for w in ([N["palabra_guarda"], N["palabra_revelacion"]] if C.get("tipo") != "historia" else []) + [N["palabra_cierre"]] + [lim(p) for p in T.get("palabras", [])[:len(N["escenas"])]] if lim(w) not in toks]
                if faltan or len(T.get("palabras", [])) < len(N["escenas"]): print("Traducción descartada", clave, "- no encuentro:", faltan); continue
                try:  # 23-dic: la prueba árabe tradujo bien pero el armado la rechazó 3 veces (nombres en letras latinas):
                    # se revisa aquí con la misma regla del armado, y lo que no pasa no entra a la cola
                    import voz_limpia
                    pv = voz_limpia.problemas(N["texto"], lg)
                    if pv: print("Traducción descartada", clave, "-", "; ".join(pv)); continue
                except ImportError: pass
                json.dump(N, open(os.path.join(COLA, clave + ".json"), "w"), ensure_ascii=False, indent=1)
                hechos += 1; print("GUION traducido:", clave)
            except Exception as e:  # noqa: BLE001
                print("Traducción con formato raro", clave, str(e)[:100])
    return hechos

META_LIKES = int(os.environ.get("META_LIKES", "100"))
def poner_meta(f):
    """19-dic (idea del dueño): 1 de cada 3 trucos en español promete "si llega a N me gusta, subo un truco de dinero mejor".
    La meta es pequeña a propósito (las páginas son nuevas) para que se cumpla y la gente vea que sí cumplimos."""
    import zlib
    C = json.load(open(f))
    if C.get("tipo") != "truco" or C.get("idioma") or C.get("meta_likes") or zlib.crc32(C["clave"].encode()) % 3: return
    if C.get("pagina") in ("secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es") or C.get("rehecho_de"): return  # 22-dic: en YouTube sin meta de me gusta
    pc = C.get("palabra_cierre", "Juega")
    if pc not in C.get("texto", ""): return
    i = C["texto"].rfind(pc)
    C["texto"] = C["texto"][:i] + "Si este video llega a cien me gusta, subo un truco de dinero todavía mejor. " + C["texto"][i:]
    C["meta_likes"] = META_LIKES
    pub = (C.get("publicacion") or C["titulo"]).split("\n")
    C["publicacion"] = "\n".join(pub[:1] + [f"🎯 Meta: {META_LIKES} me gusta y subo un truco de dinero todavía mejor."] + pub[1:])
    json.dump(C, open(f, "w"), ensure_ascii=False, indent=1)

def serie_y_comentario(f):
    """19-dic (ideas para ganar suscriptores): los trucos de GTA 6 van numerados ("Truco #12"), para que la gente quiera
    ver la serie completa, y toda publicación termina pidiendo un comentario (YouTube y Facebook muestran más lo comentado)."""
    C = json.load(open(f)); cambio = False
    pide = {"en": "Comment which trick you want next.", "de": "Schreib in die Kommentare, welchen Trick du als Nächstes willst.",
            "ar": "اكتب في التعليقات أي خدعة تريد المرة القادمة."}.get(C.get("idioma"), "Comenta qué truco quieres ver en el próximo video.")
    pub = C.get("publicacion") or C.get("titulo", "")
    if pide not in pub:
        partes = pub.rsplit("\n#", 1) if "\n#" in pub else [pub]
        C["publicacion"] = partes[0].rstrip() + " " + pide + (("\n#" + partes[1]) if len(partes) > 1 else ""); cambio = True
    if C.get("tipo") == "truco" and "vi" in str(C.get("juego", "")).lower().split()[-1:] and "#" not in C.get("titulo", "")[-5:] and not C.get("numero"):
        hechos = [x for x in glob.glob(os.path.join(HECHOS, "*.json")) if not x.endswith(".fallo.json")]
        n = 1
        for x in hechos:
            try:
                H = json.load(open(x))
                if H.get("tipo") == "truco" and "vi" in str(H.get("juego", "")).lower().split()[-1:] and H.get("idioma") == C.get("idioma"): n += 1
            except Exception: pass  # noqa: BLE001
        C["numero"] = n; cambio = True  # 22-dic: el número ya no va en el título (el coordinador: "#8" sin sentido)
    if cambio: json.dump(C, open(f, "w"), ensure_ascii=False, indent=1)

def meta_cumplida():
    """Si el medidor anotó una meta cumplida que aún no se pagó, la siguiente tanda hace un truco de dinero grande de GTA 6."""
    hechas_f = os.path.join(RAIZ, "temas", "metas_hechas.json")
    hechas = json.load(open(hechas_f)) if os.path.exists(hechas_f) else []
    try:
        subprocess.run(["git", "-C", RAIZ, "fetch", "-q", "--depth", "1", "origin", "datos-medidor"], check=True, capture_output=True, timeout=60)
        M = json.loads(subprocess.run(["git", "-C", RAIZ, "show", "FETCH_HEAD:medidor/metas.json"], capture_output=True, text=True, check=True).stdout)
    except Exception: return  # noqa: BLE001  (todavía no hay metas o no se pudo leer: sigue normal)
    falta = [k for k in M if k not in hechas]
    if not falta: return
    os.environ.setdefault("FORZAR_JUEGO", "Grand Theft Auto VI")
    os.environ.setdefault("FORZAR_TRUCO", "la forma de ganar MÁS dinero que exista en el juego (el truco de dinero más grande), prometido a la gente al cumplir la meta de me gusta")
    json.dump(hechas + falta, open(hechas_f, "w"), indent=1); print("Meta cumplida: esta tanda hace el truco de dinero prometido")

def main():
    try:  # 28-dic: plan A, B o C que dejó el vigilante para este grupo (temas/plan_actual.json)
        sys.path.insert(0, os.path.join(RAIZ, "motor")); import respaldos; respaldos.aplicar(RAIZ); CONTEO["inspector"] = respaldos.inspector()
    except Exception as e: print("Plan no leído:", str(e)[:80])  # noqa: BLE001
    if os.environ.get("PLAN_SIN_IA") == "si": _SIN_CUPO[0] = True; os.environ["TRADUCIR_POR_CORRIDA"] = "0"; print("Plan C: esta tanda usa guiones ya escritos.")
    poner_whatsapp()
    try: meta_cumplida()
    except Exception as e: print("Metas saltadas:", str(e)[:100])  # noqa: BLE001
    # 19-dic (pedido del dueño): noticias del día de videojuegos, GTA 6, consolas, PC y compañías. 1 por tanda de las
    # 7 am y 5:37 pm (hora Colombia) = 2 al día; solo noticias confirmadas en dos medios.
    quiere_noticias = os.environ.get("NOTICIAS") == "si" or os.environ.get("FORZAR_EXPERIMENTO") == "noticias" or \
        (os.environ.get("NOTICIAS") != "no" and time.gmtime().tm_hour in [int(x) for x in os.environ.get("NOTICIAS_HORAS", "12,22").split(",")])
    if quiere_noticias and not (len(sys.argv) > 1 and sys.argv[1] == "despensa"):
        try:
            sys.path.insert(0, os.path.join(RAIZ, "motor")); import noticias, temas_auto
            noticias.escribir(gemini, PAGINAS, temas_auto.video_de, int(os.environ.get("NOTICIAS_POR_CORRIDA", "1")))
        except Exception as e: print("Noticias saltadas:", str(e)[:120])  # noqa: BLE001
    try: traducir_hechos(int(os.environ.get("TRADUCIR_POR_CORRIDA", "6")))
    except Exception as e: print("Traducción saltada:", str(e)[:120])  # noqa: BLE001
    if len(sys.argv) > 1 and sys.argv[1] == "despensa":
        return despensa(int(sys.argv[2]) if len(sys.argv) > 2 else 8)
    n = int(os.environ.get("REELS_POR_DIA", "5"))
    hechos, errores, inicio = [], 0, time.time()
    for i in range(n + 3 + len(IDIOMAS)):  # unos intentos de más por si alguno falla
        if len(hechos) >= n: break
        if time.time() - inicio > 40 * 60:  # el trabajo tiene 60 min: no empezar otro reel y guardar los hechos
            print("Se acabó el tiempo: guardo los", len(hechos), "reels hechos."); break
        try:
            pag = ROTACION[(i + _ROT0) % len(ROTACION)]
            k = uno(pag)
        except Exception as e:  # noqa: BLE001  un reel que falla no tumba los demás
            errores += 1; print("ERROR en un reel:", type(e).__name__, str(e)[:200])
            anotar_causa("codigo_roto" if isinstance(e, (NameError, TypeError, AttributeError, ImportError, SyntaxError)) else "servicio_caido")
            if errores >= 2: print("Dos errores seguidos: paro y guardo lo hecho."); break
            continue
        errores = 0
        if k is None:
            anotar_causa("sin_guion")
            if pag in IDIOMAS or pag in VENDEN: continue  # 28-dic: sin guion para esa página: sigue con las demás
            break
        if k: hechos.append(k)
    CONTEO["hechos"] = len(hechos)
    try:  # 23-dic: un archivo por corrida (las tandas en paralelo no chocan); el vigilante los suma por día
        d = os.path.join(RAIZ, "temas", "conteo_armado"); os.makedirs(d, exist_ok=True)
        json.dump(dict(CONTEO, paginas=os.environ.get("PAGINAS_ROTACION", ""), ts=int(time.time()), sha=os.environ.get("SHA_CODIGO", ""), distintas=os.environ.get("COPIAS_DISTINTAS", ""), plan=os.environ.get("PLAN_SIN_IA", "")),
                  open(os.path.join(d, time.strftime("%Y-%m-%d", time.gmtime(time.time() - 5 * 3600)) + "_" + os.environ.get("GITHUB_RUN_ID", str(int(time.time()))) + ".json"), "w"))
        print("CONTEO", CONTEO)
    except Exception: pass  # noqa: BLE001
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as o:
        o.write("claves=" + " ".join(hechos) + "\n")
    if not hechos:  # que llegue el aviso de falla en vez de un "éxito" vacío
        sys.exit("NO SALIÓ NINGÚN REEL en esta corrida.")

if __name__ == "__main__":
    main()
