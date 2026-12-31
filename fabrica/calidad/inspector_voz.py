"""inspector_voz.py — INSPECTOR DE VOZ gratis (propuesta 21-dic-2026).
Después de generar la narración y ANTES de armar el video: transcribe la voz con Whisper (faster-whisper, gratis, corre en
GitHub Actions sin llave) y la compara palabra por palabra con lo que la voz debía decir.
  - REPETIDA: la voz dijo una palabra dos veces y el guion no la tiene doble  -> se rehace.
  - comida:   faltan 2+ palabras seguidas                                       -> se rehace.
  - cambiada: palabra distinta (se perdonan nombres propios y números, Whisper también los escribe mal).
Si el % de error pasa el tope, se rehace con la misma voz; si vuelve a fallar, con otra voz nativa del mismo idioma; si
todas fallan, el reel no se publica y queda en el registro con la razón.
Uso en hacer_reel.py (después de vo_raw.mp3):
    from calidad.inspector_voz import revisar
    ok, informe = revisar("vo_raw.mp3", texto_dicho, idioma)
Instalar en el flujo:  pip install -q faster-whisper   (modelo "base" ~150 MB, ~10-20 s por reel en CPU de Actions;
"small" es más preciso, ~40 s por reel). Guardar el modelo en caché de Actions (actions/cache, ruta ~/.cache/huggingface).
"""
import difflib, re, unicodedata

_MODELO = None
TOPE_ERROR = {"es": 0.12, "pt": 0.12, "en": 0.10, "de": 0.12, "ar": 0.25}  # árabe: Whisper es menos exacto

def _norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+|[\u0621-\u064A\u0660-\u0669]+", s)

def _perdonables(texto):
    """Nombres propios (con mayúscula y no al inicio de frase) y números: Whisper los escribe a su modo."""
    p = set()
    for m in re.finditer(r"(?<![.!?¿¡]\s)(?<!^)\b([A-ZÁÉÍÓÚÑ][\w'’]+)", texto): p.update(_norm(m.group(1)))
    p.update(re.findall(r"\d+", texto))
    return p

_AR = str.maketrans({"ة": "ه", "ى": "ي", "ئ": "ي", "ؤ": "و", "ء": ""})
def comparar_arabe(dicho, oido):
    """30-dic: en árabe Whisper parte las palabras de otra forma y contar palabras rechazaba voces buenas (8 de 9 reels). Se
    comparan las letras seguidas. Medido con 6 voces buenas (hasta 13,4 % y 4 letras seguidas distintas) y 6 dañadas a propósito,
    con 3 s cortados o repetidos (desde 14,7 % y 13 letras seguidas)."""
    a, b = "".join(_norm(dicho)).translate(_AR), "".join(_norm(oido)).translate(_AR); malas, P = 0, []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal": continue
        malas += max(i2 - i1, j2 - j1); dif = (i2 - i1) - (j2 - j1)
        if abs(dif) >= 7: P.append(("COMIDA", a[i1:i2]) if dif > 0 else ("REPETIDA", b[j1:j2]))
    pct = malas / max(len(a), 1)
    return pct <= 0.14 and not P, {"error_pct": round(pct * 100, 1), "problemas": P[:15], "oido": oido}

def revisar(audio, texto_dicho, idioma="es", modelo="base"):
    global _MODELO
    from faster_whisper import WhisperModel
    if _MODELO is None: _MODELO = WhisperModel(modelo, device="cpu", compute_type="int8")
    segs, _ = _MODELO.transcribe(audio, language=idioma, beam_size=5, condition_on_previous_text=False)
    oido = " ".join(s.text for s in segs)
    if idioma == "ar": return comparar_arabe(texto_dicho, oido)
    a, b = _norm(texto_dicho), _norm(oido)
    perd = _perdonables(texto_dicho)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    malas, problemas = 0, []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal": continue
        ga, gb = a[i1:i2], b[j1:j2]
        if op == "insert" and j1 >= len(gb) and b[j1 - len(gb):j1] == gb:
            problemas.append(("REPETIDA", " ".join(gb))); malas += len(gb) * 3; continue
        if op == "delete" and len(ga) >= 2 and not set(ga) <= perd:
            problemas.append(("COMIDA", " ".join(ga))); malas += len(ga) * 2; continue
        if op == "replace" and (set(ga) <= perd or all(x.isdigit() for x in gb)): continue  # nombre propio o número: no cuenta
        malas += max(len(ga), len(gb)); problemas.append((op, " ".join(ga) + " -> " + " ".join(gb)))
    pct = malas / max(len(a), 1)
    ok = pct <= TOPE_ERROR.get(idioma, 0.12) and not any(p[0] in ("REPETIDA", "COMIDA") for p in problemas)
    return ok, {"error_pct": round(pct * 100, 1), "problemas": problemas[:15], "oido": oido}

if __name__ == "__main__":
    import sys, json
    ok, inf = revisar(sys.argv[1], open(sys.argv[2], encoding="utf-8").read(), sys.argv[3] if len(sys.argv) > 3 else "es")
    print("OK" if ok else "REHACER", json.dumps(inf, ensure_ascii=False, indent=1))
