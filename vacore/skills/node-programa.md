---
nombre: node-programa
siempre: sí
roles: arquitecto, constructor, corrector, pulido, probadornode
---
- Estructura mínima: `main.js` (arranque y entrada/salida), uno o más módulos con la lógica (`reglas.js`, `inventario.js`…) exportados con `module.exports`, y nada de código a nivel de módulo que imprima o pida datos al cargarse.
- Separa la lógica de la interfaz: funciones puras que reciben datos y devuelven resultados; `console.log` y los argumentos de línea de comandos viven solo en `main.js`, dentro de `if (require.main === module) { … }`.
- Solo módulos integrados de Node y CommonJS (`require`). Nada de npm, `express`, `import`/`export` ni `.mjs`.
- Sin aleatoriedad ni reloj que impidan probar: recibe el generador o la fecha como parámetro con valor por defecto.
- Valida siempre lo que llega: vacío, tipos incorrectos y números fuera de rango deben lanzar un `Error` con un mensaje claro, no romper.
- Nada de red, `child_process`, `eval` ni escribir o borrar archivos.
