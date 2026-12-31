"""23-dic: lo que corre el vigilante cada hora (taller), sin Claude.
1) Cuenta los Shorts que pasan la revisión normal para los próximos 3 días, por canal, y los rechazados por motivo
   (deja conteo.json en la rama videos; la entrega diaria de las 10:40 am arma la lista de la mañana con lo mismo).
2) Un rechazo reparable (cierre o logo de Nivel Pro, texto de venta, gancho viejo, frase cortada) vuelve solo a la cola
   ya corregido con rehacer_youtube (cierre del canal, sin venta), con tomas nuevas al armarse. Tope: 2 rehechos por video
   y 6 por vuelta. Lo parecido, las tomas repetidas y las noticias viejas NO se rescatan.
Uso: python3 motor/reparar_cola.py <lista.json de lote_noche> <rama videos> <salida conteo.json>"""
import collections, glob, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuentes, parecidos, rehacer_youtube as RY

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H, COLA = os.path.join(RAIZ, "reels", "hechos"), os.path.join(RAIZ, "reels", "cola")
REPARABLE = re.compile(r"^cierre con logo de Nivel Pro|^texto: .*(venta en YouTube|gancho viejo|frase cortada)")
TOPE_VIDEO, TOPE_VUELTA = 2, 6


def base(k): return re.sub(r"(_yt\d*)+$", "", k)


def rehechos(b):
    return {os.path.basename(f).split(".")[0] for d in (H, COLA) for f in glob.glob(os.path.join(d, b + "_yt*"))}


YT = {"secretosgamer", "gta6secrets", "gta6de", "gta6ar", "gta6es"}
def revivir(minimo=8, tope=12):
    """30-dic: más de 100 guiones buenos estaban apartados solo porque traían la frase de venta de Nivel Pro, y las tandas salían
    en cero por falta de guion. Si a un canal le quedan pocos guiones que se puedan armar hoy, vuelven limpios (sin IA)."""
    import piloto
    ret = parecidos.retenidos(); hay = collections.Counter(); nuevos = []
    en_cola = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(COLA, "*.json"))}
    for f in glob.glob(os.path.join(COLA, "*.json")):
        try: C = json.load(open(f))
        except Exception: continue  # noqa: BLE001
        if C.get("pagina") in YT and not piloto.espera_fondo(f) and not parecidos.ya_salio(C) and piloto.con_clips(f): hay[C["pagina"]] += 1
    F = sorted(glob.glob(os.path.join(H, "*.texto_malo.json")), key=lambda f: ("truco" not in f and "_r_" not in f and "_m_" not in f, f))
    for f in F:
        if len(nuevos) >= tope: break
        try: C = json.load(open(f)); N, malos = RY.rehacer(C)
        except Exception: continue  # noqa: BLE001
        k, pg = C.get("clave", ""), N.get("pagina"); b = parecidos.base_de(k)
        if pg == "secretosgamer" and (fuentes.mismo_juego(C.get("juego"), "Grand Theft Auto VI") or hay["gta6es"] < hay[pg]) and hay["gta6es"] < minimo: pg = N["pagina"] = "gta6es"
        if malos or pg not in YT or hay[pg] >= minimo or "noticia" in k or k in ret: continue
        if parecidos.ya_salio(dict(N, clave=k)) or any(parecidos.base_de(x) == b for x in en_cola): continue
        if glob.glob(os.path.join(H, N["clave"] + "*")): continue   # ya se intentó una vez: no se repite
        if fuentes.mismo_juego(C.get("juego"), "Grand Theft Auto VI") and C.get("tipo") == "truco" and fuentes._OTRO_GTA.search(C.get("texto", "")): continue
        if not piloto.con_clips(N) or parecidos.guion_parecido(N): continue
        N["motivo"] = "30-dic: solo tenía la frase de venta; vuelve limpio"
        json.dump(N, open(os.path.join(COLA, N["clave"] + ".json"), "w"), ensure_ascii=False, indent=1)
        en_cola.add(N["clave"]); hay[pg] += 1; nuevos.append(N["clave"])
    print("GUIONES listos por canal", dict(hay), "| REVIVIDOS", len(nuevos)); return nuevos


def main(lista, salida):
    L = json.load(open(lista))
    por_canal = collections.Counter(x["ruta"] for x in L["lista"])
    motivos = collections.Counter(re.sub(r"\s*\(.*|:.*", "", m).strip()[:50] for _, m in L["fuera"])
    ret, hechos_ahora = parecidos.retenidos(), []
    # 30-dic: si el rechazado ya tiene un rehecho que pasó (o esperando en la cola), no se hace otro: salían dos y tres copias del mismo guion
    en_lista = {x["clave"] for x in L["lista"]} | {k for k, m in L["fuera"] if m.startswith(("ya lo tomó", "sobra", "mismo guion"))}
    for k, m in L["fuera"]:
        if len(hechos_ahora) >= TOPE_VUELTA: break
        if not REPARABLE.search(m) or k in ret: continue
        b = base(k); ya = rehechos(b)
        if len(ya) >= TOPE_VIDEO or ya & en_lista or any(os.path.exists(os.path.join(COLA, x + ".json")) for x in ya): continue
        f = os.path.join(H, k + ".json")
        if not os.path.exists(f): continue
        C = json.load(open(f))
        if C.get("idioma") == "ar" and not m.startswith("cierre con logo"): continue  # en árabe solo se arregla el cierre
        try: N, malos = RY.rehacer(C)
        except Exception as e: print("No pude rehacer", k, str(e)[:80]); continue  # noqa: BLE001
        if malos: print("Sigue con problemas, no lo rehago:", k, malos); continue
        n, cl = 2, b + "_yt"
        while cl in ya or os.path.exists(os.path.join(COLA, cl + ".json")): cl = f"{b}_yt{n}"; n += 1
        N.update(clave=cl, rehecho_de=k, motivo="rehecho solo por el vigilante: " + m[:80])
        json.dump(N, open(os.path.join(COLA, cl + ".json"), "w"), ensure_ascii=False, indent=1); hechos_ahora.append(cl)
    try:  # 30-dic: lo que ya salió, tiene fecha o está listo, para que la tanda no arme otra vez el mismo guion (piloto.py lo lee)
        R = json.load(open(os.path.join(sys.argv[2], "tiktok.json")))
        Y = parecidos.salidos(R) | {(parecidos.base_de(x["clave"]), parecidos.grupo_de(x["ruta"])) for x in L["lista"]}
        json.dump(sorted(map(list, Y)), open(os.path.join(RAIZ, "temas", "ya_salieron.json"), "w"), ensure_ascii=False, indent=0)
    except Exception as e: print("Sin lista de lo que ya salió:", str(e)[:80])  # noqa: BLE001
    try: revivir()
    except Exception as e: print("No pude revivir guiones:", type(e).__name__, str(e)[:80])  # noqa: BLE001
    hoy = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 5 * 3600)); dia = collections.Counter()
    for f in glob.glob(os.path.join(RAIZ, "temas", "conteo_armado", hoy + "_*.json")):  # 23-dic: número diario
        try: dia.update({k: v for k, v in json.load(open(f)).items() if isinstance(v, int) and k != "ts"})
        except Exception: pass  # noqa: BLE001
    fb = {}  # 24-dic: reserva de Facebook por página (programados que faltan + aprobados + avisados sin publicar)
    try:
        V = sys.argv[2]; E = json.load(open(os.path.join(V, "aprobados.json")))
        pg = lambda k: (open(os.path.join(V, k + "_pagina.txt")).read().strip() if os.path.exists(os.path.join(V, k + "_pagina.txt")) else "")
        for p in ("nivelpro", "gamepassbogota", "kratox", "gpultimate", "nexseller", "mitienda"):
            fut = sum(1 for x in E.get("programados", []) if x[2] == p and x[3] > time.time())
            esp = sum(1 for k in set(E.get("aprobados", [])) | set(E.get("avisados", {})) if k not in E.get("publicados", {}) and pg(k) == p
                      and k not in ret and k not in E.get("no_pasaron", []) and k not in E.get("retirados", []) and not k.startswith("prueba") and not fuentes.no_va_en_venta(k, p))
            fb[p] = fut + esp
    except Exception as e: print("Sin reserva de Facebook:", str(e)[:80])  # noqa: BLE001
    out = {"facebook_reserva": fb, "armado_hoy": {"dia": hoy, "armados": dia["armados"], "hechos": dia["hechos"], "rechazados_antes_de_armar": dia["antes"],
                          "rechazados_ya_terminados": dia["terminados_rechazados"]},
           "cuando": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "aprobados": dict(por_canal),
           "rechazados_por_motivo": dict(motivos.most_common()), "rehechos_esta_vuelta": hechos_ahora}
    json.dump(out, open(salida, "w"), ensure_ascii=False, indent=1)
    print("APROBADOS", dict(por_canal)); print("RECHAZOS", dict(motivos.most_common(6))); print("REHECHOS", len(hechos_ahora)); print("HOY", out["armado_hoy"])
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write("".join(f"aprobados_{c}={n}\n" for c, n in por_canal.items())
                                                     + (f"fb_min={min(fb[p] for p in ('gamepassbogota', 'gpultimate', 'nexseller', 'mitienda'))}\n" if fb else ""))
    print("FACEBOOK", fb)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[3])
