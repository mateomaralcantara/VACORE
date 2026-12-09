---
nombre: seguridad-basica
siempre: sí
roles: constructor, revisor, corrector
---
- Prohibido eval, new Function, document.write y setTimeout con texto. Prohibido innerHTML con datos del usuario: usa textContent o crea nodos.
- No guardes datos sensibles en localStorage. No incluyas claves, tokens ni contraseñas en el código.
- Valida y limita la longitud de lo que escribe el usuario antes de usarlo.
- No cargues scripts, estilos ni imágenes de otros sitios.
