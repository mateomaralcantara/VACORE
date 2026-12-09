---
nombre: responsive
siempre: sí
roles: constructor, revisor, pulido
---
- Incluye `<meta name="viewport" content="width=device-width,initial-scale=1">`.
- Diseño de móvil primero: una columna por defecto y `@media (min-width: 640px)` para ampliar. Anchos con `max-width` y `%`, no píxeles fijos grandes.
- Botones y campos táctiles de al menos 44 px de alto. Nada debe desbordar horizontalmente en 360 px de ancho.
- Usa `rem` o `em` para tamaños de texto y `gap` con flex/grid para separar elementos.
