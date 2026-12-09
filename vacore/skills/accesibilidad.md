---
nombre: accesibilidad
siempre: sí
roles: constructor, revisor, pulido
---
- Cada campo de formulario tiene un `<label for="id">` visible. Los botones son `<button>` con texto claro.
- Estructura con landmarks (`main`, `header`, `nav`) y un solo `h1`. Idioma declarado: `<html lang="es">`.
- El foco de teclado debe verse (no quites outline sin reemplazarlo). Todo lo que se hace con el ratón debe poder hacerse con teclado (Enter/Espacio).
- Los resultados que cambian solos se anuncian con `aria-live="polite"`.
- Contraste de texto suficiente (oscuro sobre claro, o al revés) y tamaño base de al menos 16 px.
