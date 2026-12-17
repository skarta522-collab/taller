"""17-dic: que los reels traigan seguidores y conversaciones. Agrega al texto de la publicación una pregunta
(para que comenten) y un llamado a seguir la página. No repite si ya lo tiene."""

def pregunta(k):
    if k.startswith("truco"): return "¿Ya conocías este truco? Cuéntanos en los comentarios 👇"
    if k.startswith("hist"): return "¿Ya lo jugaste o lo tienes pendiente? Cuéntanos en los comentarios 👇"
    return "¿Lo vas a jugar? Cuéntanos en los comentarios 👇"

def con_llamado(texto, k, pagina):
    if pagina == "errocode" or "comentarios" in texto.lower(): return texto
    sigue = "🔔 Síguenos para más trucos, secretos e historias de juegos." if pagina != "kratox" else "🔔 Sigue a Kratox Games para más juegos y novedades."
    linea1 = texto.split("\n")[0]
    return linea1 + "\n\n" + pregunta(k) + "\n" + sigue + ("\n" + "\n".join(texto.split("\n")[1:]) if "\n" in texto else "")
