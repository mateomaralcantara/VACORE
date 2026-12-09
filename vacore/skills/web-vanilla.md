---
nombre: web-vanilla
siempre: sí
roles: arquitecto, constructor, corrector, pulido
---
- Estructura mínima: index.html (marcado), style.css (estilos), app.js (lógica). Enlaza con rutas relativas y `<script src="app.js"></script>` al final del body.
- Selecciona elementos por id con document.getElementById y conecta eventos con addEventListener. No uses atributos onclick en el HTML.
- Estado en variables de JavaScript; si hay que guardar datos entre visitas usa localStorage dentro de try/catch (puede estar bloqueado en la vista previa).
- La vista previa no tiene red: no uses fetch, CDNs, fuentes ni imágenes externas. Para iconos usa texto, emoji o SVG en línea.
- Evita variables globales sueltas innecesarias; agrupa la lógica en funciones pequeñas con nombres claros.
- Nunca insertes texto del usuario con innerHTML: usa textContent.
