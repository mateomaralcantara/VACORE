---
nombre: formularios-y-validacion
cuando: formulario, campo, entrada, validar, calculadora, calcular, convertidor, conversor, tarea, tareas, lista, registro, contador
roles: constructor, revisor, corrector, probador
---
- Convierte entradas con Number() y comprueba `Number.isFinite`; trata vacío, negativo y texto como casos distintos con mensajes claros (nunca "NaN" en pantalla).
- Redondea para mostrar con toFixed(2) o Intl.NumberFormat, pero calcula con el número completo.
- Reacciona a los eventos `input` y `change`, y también a "submit" si hay formulario (con preventDefault).
- Tras una acción correcta, limpia o conserva el campo de forma coherente y devuelve el foco al primer campo.
- Para las pruebas: da id estable a cada campo, botón y resultado.
