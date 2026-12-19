"""Molde: historias narradas para dormir en mundos de juego (19-dic-2026, pedido de Jhossep para Secretos Gamer).
Para público gamer general (NO dirigido a niños): personajes propios, imágenes propias con IA (Cloudflare FLUX, gratis),
voz Dalia lenta, fondo suave de chimenea o lluvia de dominio público, y subtítulos en archivo aparte (.srt) para YouTube.
Personajes de juegos reales NO se dibujan con IA ni se les inventan historias: esos van con el molde de historia real.
Uso: GUION=dormir/cuentos/<archivo>.json python3 dormir/cuento_gamer.py   (sin GUION, Gemini escribe uno; revisarlo antes).
No publica nada: todo queda en SALIDA como artefacto."""
import asyncio, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lluvia_prueba as base   # reusa imagen (Cloudflare), sonidos libres (Commons/Openverse) y miniatura

OUT = base.OUT; W, H, FPS = 1920, 1080, 30
VOZ = ("es-MX-DaliaNeural", "-12%", "-3Hz")   # Dalia más lenta para dormir
PAUSA = 2.5   # segundos de silencio entre escenas

def run(c): subprocess.run(c, check=True)

def guion():
    ruta = os.environ.get("GUION", "")
    if ruta: return json.load(open(ruta))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fabrica", "motor"))
    import piloto
    p = ("Escribe en español latino una historia tranquila para dormir, para público gamer general (adultos y jóvenes, NO para niños pequeños), "
         "en un mundo de videojuego inventado (sin personajes ni lugares con dueño). Sin peligros ni sorpresas. 6 escenas de 90 a 130 palabras, "
         "frases cortas, pausas con '...'. Devuelve SOLO JSON: {\"titulo\": \"Historia para Dormir 🌙 ... | Cuento Gamer Relajante\", "
         "\"miniatura\": [\"HISTORIA PARA DORMIR\", \"<3 o 4 palabras>\"], \"estilo\": \"<estilo de imagen en inglés>\", "
         "\"escenas\": [{\"imagen\": \"<escena en inglés, sin texto>\", \"texto\": \"<narración>\"}]}")
    g = piloto.gemini(p); g = g if isinstance(g, dict) else json.loads(re.search(r"\{.*\}", str(g), re.S).group(0))
    json.dump(g, open(os.path.join(OUT, "guion_gemini_REVISAR.json"), "w"), ensure_ascii=False, indent=1)
    return g

async def voz(texto, mp3):
    import edge_tts
    c = edge_tts.Communicate(texto, VOZ[0], rate=VOZ[1], pitch=VOZ[2], boundary="WordBoundary"); out = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary": out.append((ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7))
    return out

def dur(r): return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", r], capture_output=True, text=True).stdout)

def srt_t(s): h, s = divmod(s, 3600); m, s = divmod(s, 60); return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"

def main():
    g = guion(); esc = g["escenas"]; tramos, subs, t0 = [], [], 0.0
    for i, e in enumerate(esc):
        img = os.path.join(OUT, f"escena_{i + 1}.png"); base.PROMPT = e["imagen"] + ", " + g.get("estilo", ""); base.imagen(img)
        mp3 = os.path.join(OUT, f"_voz_{i + 1}.mp3"); pal = asyncio.run(voz(e["texto"], mp3))
        d = dur(mp3) + PAUSA
        # subtítulos por frase (para YouTube, se activan si la persona quiere; no van quemados en la imagen)
        frase, ini = [], None
        for (w, a, b) in pal:
            if ini is None: ini = a
            frase.append(w)
            if re.search(r"[.!?…]$", w) or len(frase) >= 12:
                subs.append((t0 + ini, t0 + b, " ".join(frase))); frase, ini = [], None
        if frase: subs.append((t0 + ini, t0 + pal[-1][2], " ".join(frase)))
        # imagen con acercamiento muy lento, sin cortes bruscos
        clip = os.path.join(OUT, f"_clip_{i + 1}.mp4"); n = int(d * FPS)
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-loop", "1", "-i", img, "-vf",
             f"scale=3840:-2,zoompan=z='1+0.06*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS},format=yuv420p",
             "-t", f"{d:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "22", clip])
        tramos.append((clip, mp3, d)); t0 += d
    # unir escenas con fundidos suaves de 2 s
    ent = sum((["-i", c] for c, _, _ in tramos), []); f, prev, off = [], "[0:v]", 0.0
    for i in range(1, len(tramos)):
        off += tramos[i - 1][2] - 2.0; f.append(f"{prev}[{i}:v]xfade=transition=fade:duration=2:offset={off:.2f}[v{i}]"); prev = f"[v{i}]"
    video = os.path.join(OUT, "_video.mp4")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *ent, "-filter_complex", ";".join(f) if f else "[0:v]null[v0]", "-map", prev if f else "[v0]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p", video])
    # voz: cada escena empieza donde empieza su imagen (los fundidos acortan 2 s por escena)
    vin, filt, mix, at = [], [], [], 0.0
    for i, (_, mp3, d) in enumerate(tramos):
        vin += ["-i", mp3]; filt.append(f"[{i}:a]adelay={int(at * 1000)}|{int(at * 1000)}[a{i}]"); mix.append(f"[a{i}]"); at += d - 2.0
    voz_wav = os.path.join(OUT, "_voz.wav")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", *vin, "-filter_complex", ";".join(filt) + ";" + "".join(mix) +
         f"amix=inputs={len(mix)}:normalize=0,loudnorm=I=-20:TP=-3[v]", "-map", "[v]", voz_wav])
    total = dur(video)
    # fondo suave: chimenea o lluvia libre (CC0/dominio público), muy bajo bajo la voz
    creditos = []
    for q in ["fireplace", "crackling fire", "rain"]:
        try:
            for x in base.commons(q)[:6]:
                try: a = base.sin_saltos(base.bajar_pista(x, "fondo"))
                except Exception: continue  # noqa: BLE001
                base.guardar(a, os.path.join(OUT, "_fondo.m4a")); creditos.append(x); break
        except Exception as e: print("Commons falló:", str(e)[:80])  # noqa: BLE001
        if creditos: break
    final = os.path.join(OUT, "cuento.mp4")
    if creditos:
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", video, "-i", voz_wav, "-stream_loop", "-1", "-i", os.path.join(OUT, "_fondo.m4a"),
             "-filter_complex", "[2:a]volume=0.18,afade=t=in:d=4[f];[1:a][f]amix=inputs=2:normalize=0:duration=first,"
             f"afade=t=out:st={max(total - 6, 0):.1f}:d=6[a]", "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", final])
    else:
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", video, "-i", voz_wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final])
    # subtítulos con los tiempos corregidos por los fundidos (cada escena se adelanta 2 s por cada fundido previo)
    acum, lim = 0.0, []
    for i, (_, _, d) in enumerate(tramos): lim.append(acum); acum += d
    with open(os.path.join(OUT, "subtitulos.srt"), "w") as fs:
        for n, (a, b, t) in enumerate(subs, 1):
            idx = max(i for i, l in enumerate(lim) if l <= a); a2, b2 = a - 2.0 * idx, b - 2.0 * idx
            fs.write(f"{n}\n{srt_t(a2)} --> {srt_t(b2)}\n{t}\n\n")
    t1, t2 = ((g.get("miniatura") or ["HISTORIA PARA DORMIR", ""]) + ["", ""])[:2]
    miniatura(os.path.join(OUT, "escena_1.png"), os.path.join(OUT, "miniatura.jpg"), t1, t2)
    cred = "\n".join(f"- \"{c['title']}\" de {c.get('creator') or 'autor anónimo'} ({c['license'].upper()}), {c['foreign_landing_url']}" for c in creditos)
    open(os.path.join(OUT, "titulo_y_descripcion.txt"), "w").write(
        f"TÍTULO:\n{g['titulo']}\n\nDESCRIPCIÓN:\nUna historia tranquila para dormir, narrada con calma, en un mundo de videojuego inventado. "
        "Para gamers que quieren desconectarse y descansar. Sin anuncios durante el video.\n\nHistoria y personajes originales. "
        "Imágenes creadas con IA.\n" + (f"\nSonido de fondo libre (dominio público):\n{cred}\n" if cred else "") +
        "\n#HistoriaParaDormir #CuentosParaDormir #Gamer #SecretosGamer\n\nMARCA AL SUBIR: \"No, no es contenido creado para niños\" "
        "(está hecho para público gamer general).\n")
    for p in os.listdir(OUT):
        if p.startswith("_"): os.remove(os.path.join(OUT, p))
    print("Listo:", sorted(os.listdir(OUT)), "duración", round(total), "s")

def miniatura(img, destino, t1, t2):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(img).convert("RGB"); esc = max(1280 / im.width, 720 / im.height)
    im = im.resize((round(im.width * esc), round(im.height * esc)), Image.LANCZOS); x0, y0 = (im.width - 1280) // 2, (im.height - 720) // 2
    im = im.crop((x0, y0, x0 + 1280, y0 + 720)).convert("RGBA"); som = Image.new("RGBA", im.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(som)
    for i in range(260): ds.line([(0, 720 - i), (1280, 720 - i)], fill=(0, 0, 0, int(190 * (1 - i / 260))))
    im = Image.alpha_composite(im, som); d = ImageDraw.Draw(im); fp = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    for txt, tam, y, col in [(t1, 72, 520, (255, 255, 255)), (t2, 56, 615, (255, 214, 130))]:
        if not txt: continue
        fnt = ImageFont.truetype(fp, tam); w = d.textlength(txt, font=fnt)
        while w > 1200: tam -= 4; fnt = ImageFont.truetype(fp, tam); w = d.textlength(txt, font=fnt)
        d.text(((1280 - w) / 2 + 4, y + 4), txt, font=fnt, fill=(0, 0, 0, 220)); d.text(((1280 - w) / 2, y), txt, font=fnt, fill=col)
    im.convert("RGB").save(destino, quality=92)

if __name__ == "__main__": main()
