# Fábrica de reels (código público)

Este es el código que arma los reels de la fábrica. Está aquí, en un repo público, porque GitHub da minutos
gratis sin límite a los repos públicos.

- Lo privado NO está aquí: la música, los logos, la cola de temas, los videos y las claves viven en el repo
  privado de la fábrica y en los Secrets de este repo.
- Los videos que se arman aquí se guardan directo en el repo privado. Nunca quedan como descargas en este repo.
- Los registros de aquí solo muestran un resumen. El registro completo queda en el repo privado.

Secrets que necesita este repo: `FABRICA_LLAVE` (llave que solo puede escribir en la fábrica) y `GEMINI_API_KEY`.

Flujo de prueba: Actions > "Fabrica de reels - prueba" > Run workflow. Arma 1 reel y no publica nada.

## Lección 17-dic-2026: "aceptado" no es lo mismo que "visible"
Después de cualquier cambio de app, llave o permiso de Meta (o de cualquier destino donde publiquemos), comprobar que lo publicado
se ve como público, no solo que la herramienta diga "listo". Los reels del 16 y 17-dic salían como publicados pero nadie los veía
porque la app de Meta estaba en modo Desarrollo. `publicar.py` ahora mira cada reel por el reproductor público de Facebook, sin sesión,
y avisa si no se ve. Las llaves nunca van en este repo: solo en Secrets.
