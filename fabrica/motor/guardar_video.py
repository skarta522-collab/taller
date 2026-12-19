# Guarda los videos en calidad completa en Releases (la sección de descargas del repo), que no cuenta en el
# espacio del repositorio. En la rama "videos" queda solo una copia chica (_vista.mp4, ~1,5 MB) que se abre
# directo en el celular, más <clave>_release.txt con dónde quedó el video completo.
# Uso:  python3 motor/guardar_video.py <carpeta> [clave1 clave2 ...]    (necesita GH_TOKEN o GITHUB_TOKEN)
# Si Releases falla, no toca nada: el video completo se guarda en la rama como antes.
import glob, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

REPO = os.environ.get("FABRICA_REPO") or os.environ.get("GITHUB_REPOSITORY") or "skarta522-collab/fabrica-reels"
API = "https://api.github.com/repos/" + REPO

def _token(): return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN", "")

def _cab(extra=None):
    return {"Authorization": "Bearer " + _token(), "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", **(extra or {})}

def api(ruta, datos=None, metodo=None):
    req = urllib.request.Request(API + ruta, json.dumps(datos).encode() if datos is not None else None,
                                 _cab({"Content-Type": "application/json"} if datos is not None else None), method=metodo)
    return json.load(urllib.request.urlopen(req, timeout=60))

def lanzamiento(tag, crear=True):
    try: return api("/releases/tags/" + tag)
    except urllib.error.HTTPError as e:
        if e.code != 404 or not crear: raise
    try:
        return api("/releases", {"tag_name": tag, "name": "Videos de reels " + tag[6:], "prerelease": True, "make_latest": "false",
                                 "body": "Videos en calidad completa que guarda la fábrica sola. No borrar: de aquí salen a Facebook y TikTok."})
    except urllib.error.HTTPError as e:
        if e.code == 422: return api("/releases/tags/" + tag)  # otra corrida lo acaba de crear
        raise

def subir(rel, ruta, nombre):
    tam = os.path.getsize(ruta)
    url = rel["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(nombre)
    with open(ruta, "rb") as f:
        req = urllib.request.Request(url, f, _cab({"Content-Type": "video/mp4", "Content-Length": str(tam)}), method="POST")
        r = json.load(urllib.request.urlopen(req, timeout=900))
    return r.get("state") == "uploaded" and r.get("size") == tam

class _SinSeguir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None  # el enlace final no debe recibir la llave

def traer(V, k):
    """Ruta del video completo de <k>. Si no está en la carpeta, lo baja de Releases (según <k>_release.txt)."""
    mp4 = os.path.join(V, k + ".mp4")
    ft = os.path.join(V, k + "_release.txt")
    if os.path.exists(mp4) or not os.path.exists(ft): return normalizar(mp4)
    tag, nombre = open(ft).read().split()[:2]
    for a in lanzamiento(tag, crear=False).get("assets", []):
        if a["name"] != nombre: continue
        req = urllib.request.Request(a["url"], headers=_cab({"Accept": "application/octet-stream"}))
        try: r = urllib.request.build_opener(_SinSeguir).open(req, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308): raise
            r = urllib.request.urlopen(e.headers["Location"], timeout=600)
        with open(mp4 + ".parte", "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b: break
                f.write(b)
        os.replace(mp4 + ".parte", mp4); print("Bajé de Releases:", nombre)
        break
    else: print("No encontré", nombre, "en Releases", tag)
    return normalizar(mp4)

def normalizar(mp4):
    """19-dic: reels viejos con la voz baja (volumen por debajo de -15,5). En vez de descartarlos, se sube el volumen
    a -14 (el de las redes) al momento de publicar. No toca el archivo guardado; devuelve una copia arreglada."""
    import json as _j, re as _r, subprocess as _s
    if not os.path.exists(mp4): return mp4
    try:
        e = _s.run(["ffmpeg", "-nostdin", "-i", mp4, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True, timeout=300).stderr
        m = _j.loads(e[e.rfind("{"):e.rfind("}") + 1]); I = float(m["input_i"])
        if I >= -15.5: return mp4
        sal = mp4[:-4] + "_vol.mp4"
        r = _s.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", mp4, "-c:v", "copy", "-af",
                    f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}",
                    "-c:a", "aac", "-b:a", "192k", sal], timeout=600)
        if r.returncode == 0: print(f"Volumen arreglado: {I} -> -14 ({os.path.basename(mp4)})"); return sal
    except Exception as x: print("No pude revisar el volumen:", str(x)[:120])
    return mp4

def existe(V, k):
    return os.path.exists(os.path.join(V, k + ".mp4")) or os.path.exists(os.path.join(V, k + "_release.txt"))

def vista(origen, destino):
    return subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", origen, "-vf", "scale=480:-2", "-c:v", "libx264", "-crf", "30",
                           "-preset", "veryfast", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "64k", destino]).returncode == 0

def guardar(C, claves=None):
    if not claves:
        claves = sorted({os.path.basename(f)[:-4] for f in glob.glob(os.path.join(C, "*.mp4"))
                         if not f.endswith(("_liviano.mp4", "_vista.mp4"))})
    if not claves: return
    if not _token(): print("Sin llave de GitHub: los videos quedan en la rama como antes."); return
    tag = "reels-" + time.strftime("%Y-%m")
    try: rel = lanzamiento(tag)
    except Exception as e: print("No pude abrir Releases (", str(e)[:150], "): los videos quedan en la rama como antes."); return
    for k in claves:
        mp4, liv, vis = (os.path.join(C, k + s) for s in (".mp4", "_liviano.mp4", "_vista.mp4"))
        if not os.path.exists(mp4): continue
        usados = {a["name"] for a in rel.get("assets", [])}
        nombre = k + ".mp4" if k + ".mp4" not in usados else f"{k}_{time.strftime('%d%H%M')}.mp4"  # reel rehecho: no pisa el anterior
        ok = False
        for intento in range(3):
            try: ok = subir(rel, mp4, nombre)
            except Exception as e: print("Releases no recibió", k, "(", str(e)[:150], ")")
            if ok: break
            time.sleep(15)
            try: rel = lanzamiento(tag)
            except Exception: pass
        if not ok: print("No pude subir", k, "a Releases: queda en la rama como antes."); continue
        open(os.path.join(C, k + "_release.txt"), "w").write(f"{tag} {nombre}\n")
        if vista(liv if os.path.exists(liv) else mp4, vis):
            if os.path.exists(liv): os.remove(liv)
        else: print("No pude hacer la copia chica de", k, "- dejo la liviana en la rama.")
        os.remove(mp4)
        print("EN RELEASES", k, f"https://github.com/{REPO}/releases/download/{tag}/{nombre}")
        try: rel = lanzamiento(tag)
        except Exception: pass

if __name__ == "__main__":
    guardar(sys.argv[1], sys.argv[2:])
