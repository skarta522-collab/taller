"""20-dic (el dueño eligió "La 1 y la 2" y "las dos líneas"): LÍNEA DE ESCENAS.
Antes de que la fábrica arme los reels, crea para los guiones de la cola escenas PROPIAS de cada reel:
1) ilustraciones nuevas con Gemini o Cloudflare FLUX (gratis) y su mapa de profundidad (Depth Anything V2 Small, libre),
   para que hacer_reel.py les dé movimiento de cámara 3D (como si fuera video);
2) si existe el secreto HF_TOKEN (solo en el repositorio privado), un clip de IA de 2 s para la escena del gancho con
   Wan 2.2 en Hugging Face (ZeroGPU gratis, ~5 min al día). Si no hay llave o se acaba el cupo, sigue con la opción 1.
Así cada reel tiene fondo propio y no repite el de otros. Uno de cada dos guiones (prueba contra los tráilers).
Uso: python3 motor/escenas.py despensa N     |   python3 motor/escenas.py wan N   (solo en la privada)"""
import glob, json, os, subprocess, sys, zlib

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLA = os.path.join(RAIZ, "reels", "cola")
ESC = os.path.join(RAIZ, "reels", "escenas")
sys.path.insert(0, os.path.join(RAIZ, "motor"))


def toca(C):
    if os.environ.get("ESCENAS_TODOS") == "si": return True
    return zlib.crc32(C["clave"].encode()) % 2 == 0  # la mitad: así el medidor compara contra los tráilers


def profundidad(imgs):
    """Mapa de profundidad (blanco = cerca) para cada imagen. Si no se puede instalar el modelo, no pasa nada."""
    try:
        from transformers import pipeline
        from PIL import Image
        p = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=-1)
    except Exception as e:  # noqa: BLE001
        print("Sin modelo de profundidad (las escenas quedan con zoom y paneo):", str(e)[:120]); return
    for f in imgs:
        try:
            d = p(Image.open(f).convert("RGB"))["depth"]
            d.convert("L").resize((640, 360)).save(f.rsplit(".", 1)[0] + "_prof.png")
        except Exception as e: print("Profundidad falló en", os.path.basename(f), str(e)[:80])  # noqa: BLE001


def a_jpg(png):
    from PIL import Image
    j = png.rsplit(".", 1)[0] + ".jpg"
    Image.open(png).convert("RGB").resize((1536, 864)).save(j, quality=86); os.remove(png); return j


def despensa(n):
    import piloto
    hechos = 0
    for f in sorted(glob.glob(os.path.join(COLA, "*.json"))):
        if hechos >= n: break
        C = json.load(open(f))
        if C.get("animado") or C.get("idioma") or C.get("tipo") not in ("truco", "historia") or not toca(C): continue
        juego = C.get("juego") or ("Grand Theft Auto VI" if "gta6" in C["clave"] else C.get("serie", "").split(" DE ", 1)[-1].title())
        print("Escenas para", C["clave"], "(", juego, ")")
        anim = piloto.imagenes_animadas(C, juego)
        if not anim: print("No salieron suficientes imágenes para", C["clave"]); continue
        destino = os.path.join(ESC, C["clave"]); os.makedirs(destino, exist_ok=True); out = []
        for i, x in enumerate(anim):
            j = a_jpg(x["img"]); nuevo = os.path.join(destino, f"a{i}.jpg"); os.replace(j, nuevo)
            out.append({"palabra": x["palabra"], "img": os.path.relpath(nuevo, RAIZ)})
        profundidad([os.path.join(RAIZ, x["img"]) for x in out])
        C["animado"] = out; C["experimento_fondo"] = "escenas_3d"
        json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); hechos += 1
        print("ESCENAS LISTAS", C["clave"], len(out))
    print("Escenas hechas:", hechos)


def wan(n):
    """Clip de 2 s del gancho con Wan 2.2 (Hugging Face, gratis). Solo con HF_TOKEN; si falla, no pasa nada."""
    tok = os.environ.get("HF_TOKEN", "").strip()
    if not tok: print("Sin HF_TOKEN: se usan las escenas con movimiento 3D."); return
    try:
        from gradio_client import Client, handle_file
        cli = Client(os.environ.get("WAN_SPACE", "Wan-AI/Wan-2.2-5B"), hf_token=tok)
        api = cli.view_api(return_format="dict", print_info=False)
    except Exception as e: print("Wan no respondió:", str(e)[:150]); return  # noqa: BLE001
    puntos = [(k, v) for k, v in (api.get("named_endpoints") or {}).items()
              if any("image" in str(p.get("python_type", {})).lower() or "image" in str(p.get("label", "")).lower() for p in v.get("parameters", []))]
    if not puntos: print("Wan: no encontré dónde mandar la imagen:", list((api.get("named_endpoints") or {}).keys())); return
    nombre, ep = puntos[0]; print("Wan usa", nombre, [p.get("parameter_name") for p in ep.get("parameters", [])])
    hechos = 0
    for f in sorted(glob.glob(os.path.join(COLA, "*.json"))):
        if hechos >= n: break
        C = json.load(open(f))
        if not C.get("animado") or C.get("wan"): continue
        img = os.path.join(RAIZ, C["animado"][0]["img"])
        args = {}
        for p in ep.get("parameters", []):
            pn = p.get("parameter_name"); tipo = str(p.get("python_type", {})).lower() + str(p.get("label", "")).lower()
            if "image" in tipo: args[pn] = handle_file(img)
            elif "prompt" in pn.lower() and "neg" not in pn.lower(): args[pn] = "cinematic camera move, " + C.get("titulo", "") + ", animated style, dynamic action"
            elif "dur" in pn.lower(): args[pn] = 2
        try:
            r = cli.predict(api_name=nombre, **args)
            vid = r[0] if isinstance(r, (list, tuple)) else r
            vid = vid.get("video") if isinstance(vid, dict) else vid
            destino = img.rsplit(".", 1)[0] + "_wan.mp4"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", vid, "-an", "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
                            "-c:v", "libx264", "-preset", "veryfast", destino], check=True)
            C["wan"] = os.path.relpath(destino, RAIZ); json.dump(C, open(f, "w"), ensure_ascii=False, indent=1); hechos += 1
            print("CLIP WAN LISTO", C["clave"])
        except Exception as e:  # noqa: BLE001  cupo de ZeroGPU acabado u otra falla: se sigue con la opción 1
            print("Wan no hizo el clip (", C["clave"], "):", str(e)[:150]); break
    print("Clips Wan hechos:", hechos)


if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    if len(sys.argv) > 1 and sys.argv[1] == "wan": wan(n)
    else: despensa(n)
