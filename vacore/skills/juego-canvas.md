---
nombre: juego-canvas
cuando: juego, canvas, arcade, snake, serpiente, tetris, pong, puntuación, nivel, vidas, plataformas
roles: arquitecto, constructor, probador, revisor, corrector
---
- Usa `<canvas id="juego">` y un bucle con requestAnimationFrame; separa actualizar(dt) de dibujar(). Usa el tiempo transcurrido, no la velocidad del equipo.
- Controles con teclado (flechas/WASD) y, si es móvil, botones táctiles visibles. Evita que las flechas desplacen la página (preventDefault).
- Estados claros: inicio, jugando, pausa, fin. Muestra puntuación y un botón para reiniciar con id estable (id="reiniciar").
- El estado del juego (puntos, vidas) debe verse también en texto del DOM (por ejemplo id="puntos") para que se pueda probar sin leer el canvas.
