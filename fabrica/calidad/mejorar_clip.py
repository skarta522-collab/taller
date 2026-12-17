# Mejorador de imagen para clips de jugadores que llegan borrosos o pequeños (gratis, con ffmpeg).
# Uso: python3 calidad/mejorar_clip.py entrada.mp4 salida.mp4 [--forzar]
# Si el clip ya se ve bien (720p o más y buena calidad), solo lo copia sin tocarlo.
# Si es pequeño o muy comprimido: quita bloques y ruido, lo agranda con un buen método (lanczos) y le da nitidez.
import argparse, json, shutil, subprocess, sys

def probe(f):
    j = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,bit_rate,avg_frame_rate:format=bit_rate,duration", "-of", "json", f]))
    s = j["streams"][0]; fmt = j.get("format", {})
    n, d = (s.get("avg_frame_rate", "30/1") + "/1").split("/")[:2]
    br = int(s.get("bit_rate") or fmt.get("bit_rate") or 0)
    return int(s["width"]), int(s["height"]), br, (float(n) / float(d or 1)) or 30

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada"); ap.add_argument("salida"); ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args()
    w, h, br, fps = probe(a.entrada)
    lado_corto = min(w, h)
    bpp = br / max(1, w * h * fps)  # bits por pixel: menos de ~0.04 = muy comprimido
    pequeño, comprimido = lado_corto < 720, (br > 0 and bpp < 0.04)
    if not (pequeño or comprimido or a.forzar):
        shutil.copy(a.entrada, a.salida)
        print(f"Clip bien ({w}x{h}, {bpp:.3f} bits/pixel): se usa tal cual."); return
    # tamaño destino: lado corto 1080 si viene de 540 o más, si no 720 (agrandar más de 2x inventa demasiado)
    meta = 1080 if lado_corto >= 540 else 720
    if w >= h: nw, nh = round(w * meta / h / 2) * 2, meta
    else: nw, nh = meta, round(h * meta / w / 2) * 2
    filtros = []
    if comprimido: filtros.append("deblock=filter=strong:block=8")
    filtros += ["hqdn3d=1.5:1.5:4:4",
                f"scale={nw}:{nh}:flags=lanczos+accurate_rnd",
                "unsharp=5:5:0.9:5:5:0.0",
                "eq=contrast=1.04:saturation=1.08"]
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", a.entrada, "-vf", ",".join(filtros),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy", a.salida]
    r = subprocess.run(cmd)
    if r.returncode != 0:  # si algo falla, nunca dejar el reel sin clip
        shutil.copy(a.entrada, a.salida); print("No se pudo mejorar; se usa el original."); return
    print(f"Mejorado: {w}x{h} -> {nw}x{nh}" + (" (quité bloques de compresión)" if comprimido else ""))

if __name__ == "__main__":
    main()
