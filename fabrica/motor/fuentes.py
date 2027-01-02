"""20-dic (el dueño: "pásale a la fábrica la lista de todas las fuentes ... para que todos los trabajadores lo usen"):
LECTOR COMÚN de temas/fuentes.json. Lo usan el que escribe guiones, el que baja material (fondos.py), el de escenas,
el de largos, el de dormir y el que arma los textos (créditos y avisos)."""
import json, os, re, unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVO = os.path.join(RAIZ, "temas", "fuentes.json")
_F = None


def datos():
    global _F
    if _F is None:
        try: _F = json.load(open(ARCHIVO, encoding="utf-8"))
        except Exception: _F = {"editoras": [], "bancos": [], "creadores": [], "paginas_que_venden": []}  # noqa: BLE001
    return _F


_EDICION = set("the of de la el los las del edition edicion directors director cut version remastered remaster remake enhanced "
               "definitive standard deluxe goty anniversary aniversario special complete".split())


def nombre_juego(t):
    """28-dic: nombre de un juego sin tildes, signos ni palabras de edición, para comparar juegos de verdad."""
    t = unicodedata.normalize("NFKD", str(t or "").lower().replace("'", "").replace("’", ""))
    t = re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()
    t = re.sub(r"\bgta\b", "grand theft auto", t); t = re.sub(r"^grand theft auto 6\b", "grand theft auto vi", t); t = re.sub(r"^grand theft auto 5\b", "grand theft auto v", t)
    w = t.split()
    return " ".join([x for x in w if x not in _EDICION] or w)


def mismo_juego(a, b):
    """Antes bastaba UNA palabra en común: «Call of Duty: Modern Warfare 4» salía con clips de Forza Horizon 4 y «Mortal
    Kombat 1» con Battlefield 1. Ahora el nombre completo tiene que ser el mismo (la edición no cuenta)."""
    a, b = nombre_juego(a), nombre_juego(b)
    return bool(a) and a == b


_OTRO_GTA = re.compile(r"vice city stories|vercetti|shakedown|pole position|cayo perico|san andreas|los santos|liberty city|blaine county|omega|diamond casino|"
                       r"\bgta ?(v|5|iv|4|iii|3|online|sa|vc)\b|grand theft auto (v|iv|iii|online|san andreas|vice city)\b|franklin|michael|trevor|niko bellic|carl johnson", re.I)
_ES_GTA6 = re.compile(r"\bgta ?(vi|6)\b|grand theft auto vi\b|leonida|gellhorn|duval|lucia caminos|ambrosia|kalaga|grassrivers", re.I)
_SAGA = re.compile(r"^(.*?[a-z])\s+(?:[0-9]+|[ivx]+)$")


def de_otro_juego(juego, texto):
    """30-dic: las wikis juntan toda la saga y salían trucos de Vice City (2002) y de GTA Online como si fueran de GTA 6.
    Devuelve el motivo si el texto que confirma el truco es de otro juego de la saga ("" si sirve)."""
    if mismo_juego(juego, "Grand Theft Auto VI"):
        m = _OTRO_GTA.search(texto)
        if m: return "habla de otro GTA (" + m.group(0) + ")"
        return "" if _ES_GTA6.search(texto) else "no nombra GTA 6"
    # 1-ene: un truco de «Doom (2016)» salió como si fuera de DOOM: The Dark Ages (es otra entrega con otro nivel y otros personajes)
    base = re.split(r":| [0-9ivx]+$", str(juego).strip().lower())[0].strip(); o = re.search(r"\b" + re.escape(base) + r"\s*\(((?:19|20)\d\d)\)", str(texto).lower()) if base else None
    _l = lambda x: re.sub(r"[^a-z0-9]+", " ", str(x).lower()).strip()
    if o and _l(juego) not in _l(texto): return "habla de otra entrega (" + o.group(0) + ")"
    t = " " + re.sub(r"[^a-z0-9]+", " ", str(texto).lower()) + " "; g = nombre_juego(juego); s = _SAGA.match(g)
    if not s or f" {g} " in t: return ""
    otros = set(re.findall(r" " + re.escape(s.group(1)) + r" ([0-9]+|[ivx]+) ", t))
    return "habla de " + s.group(1) + " " + sorted(otros)[0] if otros else ""


# 28-dic: las páginas que venden no llevan juegos de Microsoft ni de Rockstar (reglas de uso de esas editoras).
VENDEN = {"nivelpro", "gamepassbogota", "kratox", "gpultimate", "nexseller", "mitienda"}
NO_VENTA = re.compile(r"halo|gears|forza|fallout|starfield|minecraft|call of duty|grand theft|gta|leonida|vice city|red dead|sea of thieves|diablo|overwatch|"
                    r"doom|elder scrolls|skyrim|oblivion|wolfenstein|indiana jones|avowed|warcraft|starcraft|max payne|bully|hellblade|age of empires|"
                    r"flight simulator|state of decay|crash bandicoot|spyro|candy crush|tony hawk|rockstar|microsoft|xbox game studios|south of midnight|hi-fi rush|psychonauts|grounded|\bori\b|pentiment|outer worlds|perfect dark|\bfable\b|\bquake\b|dishonored|\bprey\b|ghostwire|evil within|bethesda|blizzard|activision", re.I)


def no_va_en_venta(k, pagina, texto=""):
    """30-dic: lo mismo al publicar: reels viejos de Halo, Forza o GTA seguían en la fila de las páginas que venden."""
    return pagina in VENDEN and bool(NO_VENTA.search((k + " " + texto).replace("_", " ")))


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
