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
## Registro de cambios 17-dic-2026 (tarde), para medir con el medidor
- Mezcla: voz más fuerte, música agachada bajo la voz, todo a -14 LUFS. Subtítulos más grandes y más arriba.
- Voz Dalia: tono -3Hz y velocidad -6% (antes -10Hz y -10%: "a veces suena robótica").
- Encuadre "mixto": alterna video completo y acercado cada ~3 s; los últimos cortes completos (no cortar títulos: "ER-MAN 2").
- 1 de cada 3 reels con el sonido del tráiler de fondo en vez de música ("sonido" en el guion) para comparar.
- Ganchos: experimento 1 de cada 2 (pregunta_respuesta_final, sabias_este_truco, donde_esta_al_final, lista_al_final, corto_15s…).
- Duración libre por truco: 20-60 s, nunca menos de 10 s (Facebook no paga menos de 10 s ni cuenta vistas de menos de 5 s).
- Llamado: pregunta para comentar + "Síguenos" en el texto y en el cierre; Kratox con WhatsApp 320.
- Publicación: revisión automática (revisar_reel.py: volumen, subtítulos, >10 s, sin "Game Pass"). Si pasa, aviso con Rechazar
  y se publica sola si nadie lo rechaza en 2 h (publicar.py recoger_auto). Si no pasa, no se publica y llega aviso con el motivo.
  Probado con reels "prueba_…" (uno rechazado, otro habría pasado, uno con mezcla vieja no pasó).
- Taller: horario de respaldo (3:57 am y 2:44 pm) que solo arma si la tanda principal no arrancó; aviso a las 8 am si ninguna arrancó.
- Gemini: si la llave 1 falla, se usa GEMINI_API_KEY_2 (cuando exista ese secreto).
- Qué medir: segundos promedio vistos (meta 17 s), vistas, seguidores; comparar por experimento, encuadre, fondo y duración.
