---
nombre: pruebas-de-humo
siempre: sí
roles: probador
---
- Una prueba de humo comprueba que lo principal funciona: la página carga, se puede escribir, se puede pulsar el botón principal y el resultado cambia.
- Añade un caso borde por criterio importante (vacío, cero, negativo) solo si el código lo trata; si dudas del mensaje exacto, comprueba solo que cambió el contenido.
- Si un resultado tiene formato (decimales, moneda), comprueba el número sin símbolos: por ejemplo "55" dentro de "55.00".
