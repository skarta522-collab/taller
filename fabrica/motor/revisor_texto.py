"""Revisor de textos de la fábrica (22-dic-2026).

Mira el guion que dice el narrador y el texto de la publicación antes de que
salgan. Rechaza lo que no se puede arreglar solo y limpia lo que sí.

Rechaza (problemas):
  - palabras de instrucción que se colaron (CIERRE, GANCHO, CTA, TARJETA...)
  - letras raras pegadas (marcas combinadas como "O̥")
  - mezcla de idiomas (frases en español dentro de un guion alemán, inglés o árabe)
  - frases cortadas (termina sin punto o con "para que no pierdas El ...")
  - venta en canales de YouTube (WhatsApp, Nivel Pro, Kratox, consola o PC)

Limpia (limpiar_publicacion):
  - "Fuentes:" repetido
  - hashtags de páginas de venta en YouTube (#Kratox, #NivelPro, #GamingColombia)
  - frases sueltas de relleno ("¿Quién se atreve al mar?", "100 me gusta...")
  - espacios dobles y letras combinadas

Uso: python3 motor/revisor_texto.py <guion.json> [ruta_youtube]
"""
import json, re, sys, unicodedata

INSTRUCCION = re.compile(r"\b(CIERRE|GANCHO|CTA|TARJETA|REVELACI[ÓO]N|PALABRA_\w+|INSTRUCCI[ÓO]N|NARRADOR)\b")
VENTA = re.compile(r"whats ?app|nivel ?pro|kratox|\b3[12]\d[ ]?\d{3}[ ]?\d{4}\b|en tu consola o pc|"
                   r"deiner konsole|on your console or pc|activado en minutos|"
                   r"juega los mejores juegos|spiel\w* die besten|play the best games", re.I)
HASH_VENTA = re.compile(r"\s*#(Kratox\w*|NivelPro|GamingColombia|GamePass\w*|KratoxGames)\b", re.I)
RELLENO = [r"¿Quién se atreve al mar\?", r"🎯?\s*Meta:[^\n]*", r"[^.!?\n]*\b(\d+|cien|hundert|hundred)\s*(me gusta|likes)[^.!?\n]*[.!?]?"]
# palabras muy españolas que no deberían salir en otros idiomas
ES = re.compile(r"\b(Cierrenos|escríbenos|síguenos|guarda este video|para que no pierdas|"
                r"juega|mira|truco|también|porque|cuando|donde)\b", re.I)
CORTADO = re.compile(r"para que no pierdas\s+[A-ZÁÉÍÓÚ]")
ARABE = re.compile(r"[\u0600-\u06FF]")


def _combinadas(t):
    return any(unicodedata.combining(c) and unicodedata.category(c) == "Mn"
               and not ("\u0610" <= c <= "\u06ff") for c in t)


def sin_combinadas(t):
    n = unicodedata.normalize("NFD", t)
    out, prev = [], ""
    for c in n:
        if unicodedata.combining(c):
            # deja tildes y eñes del español y marcas del árabe; quita las demás
            if c in "\u0301\u0303\u0308" or "\u0610" <= c <= "\u06ff":
                out.append(c)
            continue
        out.append(c)
    return unicodedata.normalize("NFC", "".join(out))


def problemas(texto, idioma="es", youtube=False, guion=True):
    p = []
    t = texto or ""
    if INSTRUCCION.search(t):
        p.append("instrucción colada: " + INSTRUCCION.search(t).group(0))
    if _combinadas(t):
        p.append("letras raras pegadas")
    if CORTADO.search(t):
        p.append("frase cortada: " + CORTADO.search(t).group(0))
    if idioma and idioma != "es" and ES.search(t):
        p.append("español mezclado en " + idioma + ": " + ES.search(t).group(0))
    if idioma == "ar" and t and len(ARABE.findall(t)) < len(t) * 0.3:
        p.append("guion árabe casi sin árabe")
    if guion and t.strip() and t.strip()[-1] not in ".!?…؟»\"')" and not t.strip().endswith(".."):
        p.append("termina sin cerrar la frase")
    if youtube and VENTA.search(t):
        p.append("venta en YouTube: " + VENTA.search(t).group(0))
    return p


def limpiar_publicacion(pub, youtube=True):
    t = sin_combinadas(pub or "")
    for r in RELLENO:
        t = re.sub(r, "", t)
    # Fuentes: repetido -> deja el primero
    vistos = False
    def _f(m):
        nonlocal vistos
        if vistos:
            return ""
        vistos = True
        return m.group(0)
    t = re.sub(r"Fuentes:[^\n#]*?(?=(Fuentes:|#|Comenta|\n|$))", _f, t)
    if youtube:
        t = HASH_VENTA.sub("", t)
        t = re.sub(r"[^.!?\n]*(" + VENTA.pattern + r")[^.!?\n]*[.!?]?", "", t, flags=re.I)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +\n", "\n", t).strip()
    return t


if __name__ == "__main__":
    C = json.load(open(sys.argv[1]))
    yt = len(sys.argv) > 2
    print("guion:", problemas(C.get("texto", ""), C.get("idioma", "es"), yt) or "bien")
    print("publicación limpia:", limpiar_publicacion(C.get("publicacion", ""), yt))
    print("publicación:", problemas(limpiar_publicacion(C.get("publicacion", ""), yt), C.get("idioma", "es"), yt, guion=False) or "bien")
