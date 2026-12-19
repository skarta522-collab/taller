"""19-dic: versión distinta de un mismo reel para otra página, cuenta o canal (Facebook, TikTok y YouTube frenan el
mismo archivo repetido). Cambia encuadre, color y ritmo según el destino. Si ffmpeg falla, devuelve el original."""
import hashlib, os, subprocess

def variante(video, destino):
    n = int(hashlib.md5(destino.encode()).hexdigest(), 16) % 5
    zoom, vel, sat = 0.90 + 0.02 * n, 1.02 + 0.01 * n, 1.04 + 0.03 * n
    salida = video[:-4] + "_" + "".join(c for c in destino if c.isalnum()) + ".mp4"
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", video, "-vf",
                        f"crop=iw*{zoom:.2f}:ih*{zoom:.2f},scale=720:1280,eq=saturation={sat:.2f}:brightness=0.02,setpts=PTS/{vel:.2f}",
                        "-af", f"atempo={vel:.2f}", "-c:v", "libx264", "-crf", "21", "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k", salida],
                       check=True, timeout=600)
        print("Versión distinta para", destino); return salida
    except Exception as e:  # noqa: BLE001
        print("No pude hacer la versión distinta:", str(e)[:100]); return video

TEXTOS = {"kratox": "🎮 Kratox Games", "nexseller": "🕹️ Nexseller", "mitienda": "🛒 Mi Tiendita Digital", "gamepassbogota": "🎮 Game pass bogota",
          "game.pass.ultimat7": "🎮", "yt_gamer": "🎮 Secretos Gamer"}
def texto_distinto(texto, destino):
    """Mismo mensaje con otro orden de hashtags y otra primera línea por destino, para que no sea un texto idéntico."""
    import re
    tags = re.findall(r"#\w+", texto); cuerpo = re.sub(r"\s*#\w+", "", texto).strip()
    n = int(hashlib.md5(destino.encode()).hexdigest(), 16)
    if tags: k = n % len(tags); tags = tags[k:] + tags[:k]
    return (cuerpo + ("\n" + TEXTOS[destino] if destino in TEXTOS else "") + ("\n" + " ".join(tags) if tags else "")).strip()
