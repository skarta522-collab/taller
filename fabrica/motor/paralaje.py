"""20-dic: movimiento de cámara 3D (paralaje) para una imagen fija con su mapa de profundidad (blanco = cerca).
Lo cercano se mueve más que el fondo, como si la cámara se desplazara: parece video. Solo numpy + ffmpeg (gratis).
Uso: python3 paralaje.py imagen.jpg profundidad.png segundos salida.mp4 [tipo 0-3]"""
import subprocess, sys
import numpy as np
from PIL import Image

W, H, FPS = 1280, 720, 30


def clip(img, prof, seg, salida, tipo=0):
    im = np.asarray(Image.open(img).convert("RGB").resize((int(W * 1.18), int(H * 1.18))), dtype=np.uint8)
    d = np.asarray(Image.open(prof).convert("L").resize((im.shape[1], im.shape[0])), dtype=np.float32) / 255.0
    d = np.clip((d - d.mean()) / (d.std() + 1e-6) * 0.35 + 0.5, 0, 1)  # profundidad pareja
    hh, ww = im.shape[:2]; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n = max(2, int(seg * FPS))
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{seg:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", salida], stdin=subprocess.PIPE)
    for i in range(n):
        t = i / (n - 1)
        e = t * t * (3 - 2 * t)  # suave al empezar y al terminar
        dx, dy, zoom = [(60 * (e - 0.5), 10 * (e - 0.5), 1.0 + 0.06 * e), (-60 * (e - 0.5), 0, 1.06 - 0.06 * e),
                        (0, -30 * (e - 0.5), 1.0 + 0.10 * e), (40 * (e - 0.5), 20 * (e - 0.5), 1.04)][tipo % 4]
        cx, cy = ww / 2, hh / 2
        sx = cx + (xx - W / 2) / zoom - dx * (0.25 + 0.75 * 0)  # base
        sy = cy + (yy - H / 2) / zoom
        dd = d[np.clip(sy, 0, hh - 1).astype(np.int32), np.clip(sx, 0, ww - 1).astype(np.int32)]
        sx = sx - dx * dd * 1.6 + dx * 0.4; sy = sy - dy * dd * 1.6 + dy * 0.4  # lo cerca se mueve más
        fr = im[np.clip(sy, 0, hh - 1).astype(np.int32), np.clip(sx, 0, ww - 1).astype(np.int32)]
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()
    if p.returncode: raise RuntimeError("ffmpeg falló en el paralaje")


if __name__ == "__main__":
    clip(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 0)
