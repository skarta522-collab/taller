"""20-dic (el dueño: "pásale a la fábrica la lista de todas las fuentes ... para que todos los trabajadores lo usen"):
LECTOR COMÚN de temas/fuentes.json. Lo usan el que escribe guiones, el que baja material (fondos.py), el de escenas,
el de largos, el de dormir y el que arma los textos (créditos y avisos)."""
import json, os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVO = os.path.join(RAIZ, "temas", "fuentes.json")
_F = None


def datos():
    global _F
    if _F is None:
        try: _F = json.load(open(ARCHIVO, encoding="utf-8"))
        except Exception: _F = {"editoras": [], "bancos": [], "creadores": [], "paginas_que_venden": []}  # noqa: BLE001
    return _F


def editora_de(juego):
    j = (juego or "").lower()
    return next((e for e in datos().get("editoras", []) if any(x in j for x in e.get("juegos", []))), None)


def aviso(juego):
    """El aviso que pide la editora del juego para la descripción ("" si no pide)."""
    e = editora_de(juego); return (e or {}).get("aviso", "")


def puede_en_pagina(juego, pagina):
    """¿Se puede usar material propio o de creadores de este juego en esta página? (las que venden tienen límites)."""
    if pagina not in datos().get("paginas_que_venden", []): return True
    e = editora_de(juego); return True if e is None else bool(e.get("en_paginas_que_venden", False))


def trailers_ok(juego):
    e = editora_de(juego); return True if e is None else e.get("trailers", True)


def creadores_de(juego):
    """Creadores verificados que dejan usar gameplay de ese juego."""
    j = (juego or "").lower(); e = editora_de(juego)
    if e and e.get("creadores") is False: return []
    return [c for c in datos().get("creadores", []) if not c.get("no_usar") and c.get("canal") and c.get("verificado")
            and any(x in j or j in x for x in c.get("juegos", []))]


def credito_creador(url):
    for c in datos().get("creadores", []):
        if c.get("canal") and c["canal"].split("/videos")[0].lower() in (url or "").lower(): return c.get("credito", "")
    return ""


def bancos(para):
    return [b for b in datos().get("bancos", []) if not b.get("no_usar") and para in b.get("para", [])]
