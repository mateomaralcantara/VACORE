# Informe de verificación — Fase 0

Fecha: 2026-12-08. Commit verificado: `c1c5f04`.

## Comprobaciones ejecutadas

| # | Comando o acción | Resultado |
|---|---|---|
| 1 | `python3 -m unittest discover -s tests -v` (Python 3.13.18) | **15 pruebas, OK**, 0.8 s |
| 2 | `node --check web/app.js` (Node 22.23.5) | Sin errores |
| 3 | Arranque: `python3 start.py --port 3015 --no-browser` | Arranca; imprime versión, URL y aviso de acceso local |
| 4 | `curl http://127.0.0.1:3015/` | HTTP 200; el token se inyecta en la página |
| 5 | `curl http://127.0.0.1:3015/api/...` sin token | Rechazado con error de sesión (esperado; el código HTTP no se registró en esta prueba) |
| 6 | Arranque en Windows, con el usuario | Interfaz cargada; Ollama detectado con `qwen3:1.7b` (captura del usuario) |

Las pruebas 3 a 5 se ejecutaron en un contenedor Linux. La prueba 6 la realizó el usuario en su PC con Windows.

## Qué no se ha verificado

- Ejecución completa del agente con modelo real en Windows. No se ha pedido todavía ni se ha documentado la salida.
- Scripts PowerShell (`scripts/start.ps1`, `scripts/test.ps1`). No se han ejecutado en Windows.
- Carga de varias carpetas y de archivos grandes cercanos a 48 KB.
- Comportamiento de cancelación con inferencia en curso.
- Compatibilidad con Python 3.11 y 3.12. Solo se probó 3.13.

## Hallazgos de la auditoría

Ninguno de los siguientes problemas bloquea el uso actual, pero deben resolverse antes de añadir funciones:

1. **Sin verificación funcional.** El agente propone cambios sin ejecutar pruebas. Es un límite conocido y está documentado.
2. **El editor no guarda directamente.** Todo pasa por el flujo de cambios preparados. Es coherente con la seguridad, pero puede resultar confuso.
3. **Registros de servidor silenciados.** `log_message` se anula a propósito para no registrar rutas ni código. Tampoco hay un registro seguro alternativo, lo que dificulta diagnosticar errores.
4. **La base de datos vive dentro de la carpeta del repositorio.** `.vacore/state.sqlite3` guarda historial, notas y cambios. Está en `.gitignore`, pero borrar la carpeta borra también ese historial. Conviene documentar cómo hacer copias de seguridad.
5. **Sin límite de intentos por ejecución.** Un agente solo produce una respuesta, así que no hay bucles. Esto cambiará cuando se añada un ciclo de verificación.

## Veredicto

La versión 0.1.0 cumple lo que documenta: editor, propuesta revisable, aprobación, revertir y memoria local, con pruebas para la seguridad de rutas, la aprobación y el bloqueo de pago. No cumple la mayor parte de la especificación 2.0. El estado detallado está en `docs/FEATURE_MATRIX.md`.

---

# Verificación de VACORE Studio 0.2.0 y 0.3.0

Fecha: 2026-12-08. Entorno: contenedor Linux, Python 3.13, Node 22, Chromium con Playwright.

| # | Comprobación | Resultado |
|---|---|---|
| 1 | `python3 -m unittest discover -s tests -v` | **61 pruebas, OK** (23 de 0.2.0; en 0.3.0, 24 de proveedores, enrutador y respaldo, 8 del `.env` y 6 del diagnóstico) |
| 2 | `node --check web/app.js` | Sin errores |
| 3 | Recorrido en navegador `scripts/e2e/` con modelo simulado | **OK**: crear, construir, aplicar, error visible con mensaje real, `fetch` externo bloqueado, reparar, resultado correcto (12.00 y 92.00), iframe aislado, explicar selección, sin errores en el estudio |
| 4 | Vista previa abierta como página principal | Origen `null`; `fetch('/api/projects')` bloqueado |

## Fallos encontrados y corregidos durante la verificación

1. **Errores sin mensaje.** La consola mostraba solo «Script error.» porque los scripts del proyecto se cargaban entre orígenes distintos dentro del iframe aislado. Ahora se cargan en modo CORS y se ve, por ejemplo, `ReferenceError: actualizr is not defined (app.js:12)`.
2. **Petición con `path=undefined`.** «Aplicar todos» sin archivo abierto intentaba recargar un archivo inexistente (HTTP 400). Corregido en `afterWrite`.

## Qué no se ha verificado

- 0.3.0 en Windows. (0.2.0 sí funcionó en Windows con Ollama, según capturas del usuario.)
- Los seis proveedores nuevos con claves reales: la ruta de Gemini y los ids de modelos no se han comprobado contra los servicios. Las pruebas usan respuestas simuladas.
- La calidad de las decisiones del enrutador: no hay banco de pruebas.
- Ejecuciones con modelos reales (Ollama, Claude, OpenAI) y la calidad de las apps y lecciones que producen.
- Navegadores distintos de Chromium.


# Verificación de VACORE Studio 0.4.0

- 81 pruebas unitarias y de integración pasan (`python3 -m unittest discover -s tests`).
- Recorrido completo en Chromium real con un modelo simulado: las pruebas de navegador detectaron un fallo lógico real, el Corrector lo arregló y volvieron a pasar. Ese recorrido también reveló un error del propio estudio (el aviso de carga de la vista previa), ya corregido.
- No verificado: ninguna ejecución con un modelo real; prompts, niveles por rol y límites son suposiciones sin ajustar. Solo apps web; fase E (backend/Python, adaptadores Claude Code/Codex) no implementada.
