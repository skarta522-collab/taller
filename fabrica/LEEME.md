# Fábrica de reels (código público)

Este es el código que arma los reels de la fábrica. Está aquí, en un repo público, porque GitHub da minutos
gratis sin límite a los repos públicos.

- Lo privado NO está aquí: la música, los logos, la cola de temas, los videos y las claves viven en el repo
  privado de la fábrica y en los Secrets de este repo.
- Los videos que se arman aquí se guardan directo en el repo privado. Nunca quedan como descargas en este repo.
- Los registros de aquí solo muestran un resumen. El registro completo queda en el repo privado.

Secrets que necesita este repo: `FABRICA_LLAVE` (llave que solo puede escribir en la fábrica) y `GEMINI_API_KEY`.

Flujo de prueba: Actions > "Fabrica de reels - prueba" > Run workflow. Arma 1 reel y no publica nada.
