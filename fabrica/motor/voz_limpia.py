"""voz_limpia.py — prepara el guion ANTES de mandarlo a la voz (propuesta 21-dic-2026, hilo "Buscar voces más naturales").
Causas encontradas en los guiones de la fábrica (reels/hechos y reels/cola, 21-dic):
  1. Nombres en inglés dentro del español (Wyman, Sunset Drive, Gellhorn, Ultimate...): la voz latina los lee letra por letra o los
     traba -> se oye "robótico". Se cambian por como suenan ("Uáiman") SOLO en lo que oye la voz; los subtítulos siguen con el original.
  2. Árabe sin puntos ni comas (107 palabras con 2 puntos en ar_gta6_gta6_riata_1970) y con letras rusas metidas ("ريата"):
     la voz no respira y se tropieza. Se rechaza el guion y se pide de nuevo.
  3. Puntuación doble ("..", "?.") en inglés y alemán: pausas raras.
  4. Palabras de España en guiones latinos (desguace) y horas "23:00".
  5. Velocidad/tono movidos (+6%, -2Hz): suena más artificial. Se deja en +0% / +0Hz (o máx. +3%).
Uso en hacer_reel.py:  dice, mapa = voz_limpia.preparar(C["texto"], idioma)  ->  mandar `dice` a la voz y luego
                       W = voz_limpia.devolver(W, mapa) para que los subtítulos muestren las palabras originales.
"""
import json, os, re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DICC = os.path.join(RAIZ, "temas", "pronunciacion.json")  # {"es": {"Wyman": "Uáiman", ...}, "pt": {...}, "ar": {...}}

BASE = {
  "es": {"Wyman": "Uáiman", "Wyman's": "Uáiman", "Sunset": "Sánset", "Drive": "Dráiv", "Ultimate": "Áltimet",
         "Gellhorn": "Guélhorn", "Avenue": "Ávenu", "Lane": "Léin", "Street": "Strit", "Southwind": "Sáutuind",
         "Tanglewood": "Tánguel-wud", "Merchants": "Mérchants", "Dirt": "Dert", "Transgressor": "Transgresor",
         "Port": "Port", "Kelly": "Keli", "Jason": "Yéison", "Lucia": "Lucía", "Leonida": "Leónida", "Rockstar": "Rocstar",
         "Liberty": "Líberti", "Vice": "Váis", "Santos": "Santos", "Jolene": "Yolín", "Jock": "Yok", "Game": "Guéim",
         "Pass": "Pas", "Xbox": "Equisbox", "Halo": "Jálo", "Forza": "Forza", "Horizon": "Jorái-son"},
  "pt": {"Wyman": "Uáiman", "Ultimate": "Áltimeit", "Drive": "Dráiv"},
  "ar": {"GTA": "جي تي إيه", "Ultimate": "ألتيميت"},
}
LATINO = {"el desguace": "la chatarrería", "un desguace": "una chatarrería", "desguace": "chatarrería", "coche": "carro", "móvil": "celular", "ordenador": "computador",
          "conducir": "manejar", "aparcar": "parquear", "vosotros": "ustedes"}

def _dicc(idioma):
    d = dict(BASE.get(idioma, {}))
    try: d.update(json.load(open(DICC, encoding="utf-8")).get(idioma, {}))
    except Exception: pass
    return d

def problemas(texto, idioma):
    """Lista de razones para RECHAZAR el guion y pedirlo de nuevo a Gemini (no se arregla solo)."""
    p = []
    palabras = len(texto.split()); pausas = len(re.findall(r"[.!?؟,،;:]", texto))
    if palabras / max(pausas, 1) > 18: p.append(f"pocas pausas: {palabras} palabras y {pausas} signos")
    if re.search(r"[\u0400-\u04FF]", texto): p.append("letras rusas (cirílicas) dentro del texto")
    if idioma != "ar" and re.search(r"[\u0600-\u06FF]", texto): p.append("letras árabes en texto no árabe")
    if idioma == "ar" and len(re.findall(r"[A-Za-z]{2,}", texto)) > 2: p.append("demasiadas palabras en letras latinas")
    m = re.findall(r"\b(\w{3,})\s+\1\b", texto, re.I)
    if m: p.append("palabra escrita dos veces seguidas: " + ", ".join(m))
    return p

def preparar(texto, idioma="es"):
    """Devuelve (texto_para_la_voz, mapa_palabra_dicha->palabra_original)."""
    t = re.sub(r"\.{2}(?!\.)", ".", texto)              # ".." -> "."
    t = re.sub(r"([?!؟])\s*\.", r"\1", t)                # "?." -> "?"
    t = re.sub(r"\s+", " ", t).strip()
    if idioma == "es":
        for k, v in LATINO.items(): t = re.sub(rf"\b{k}\b", v, t, flags=re.I)
        t = re.sub(r"\b(?:(las?)\s+)?(\d{1,2}):00\b", lambda m: _hora(int(m.group(2))), t)
    mapa = {}
    for orig, dicho in sorted(_dicc(idioma).items(), key=lambda x: -len(x[0])):
        if orig == dicho: continue
        if re.search(rf"(?<![\w\u0600-\u06FF]){re.escape(orig)}(?![\w\u0600-\u06FF])", t):
            t = re.sub(rf"(?<![\w\u0600-\u06FF]){re.escape(orig)}(?![\w\u0600-\u06FF])", dicho, t)
            for a, b in zip(dicho.split(), orig.split()): mapa[a] = b
    return t, mapa

def devolver(W, mapa):
    """W = [[palabra, inicio, fin], ...] de la voz. Cambia las palabras dichas por las originales para los subtítulos."""
    for w in W:
        limpio = w[0].strip("¿?¡!.,:;…\"«»")
        if limpio in mapa: w[0] = w[0].replace(limpio, mapa[limpio])
    return W

def _hora(h):
    nombres = ["doce", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once"]
    parte = "de la mañana" if h < 12 else ("de la tarde" if h < 19 else "de la noche")
    return ("la " if h % 12 == 1 else "las ") + nombres[h % 12] + " " + parte

# Regla para el prompt de Gemini (piloto.py), agregar al pedir guiones:
REGLA_PROMPT = ("Escribe en español latino neutro (carro, celular, chatarrería; nunca desguace, coche, móvil). "
                "Frases cortas de máximo 15 palabras, cada una con su punto. No repitas en el cierre la misma lista de lugares: "
                "en 'Mira el mapa' di solo 'aquí la primera, aquí la segunda y aquí la última'. "
                "En árabe: usa puntos y comas normales del árabe y escribe los nombres en letras árabes.")
