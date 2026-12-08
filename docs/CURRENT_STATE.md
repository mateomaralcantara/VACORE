# Estado actual verificado — VACORE OS 0.1.0

Fecha de auditoría: 2026-12-08. Commit auditado: `c1c5f04` (rama `main`).
Método: lectura del código fuente, ejecución de pruebas y smoke test HTTP en Linux, y verificación visual reportada por el usuario en Windows.

## Inventario

| Elemento | Valor verificado |
|---|---|
| Archivos versionados | 17 |
| Líneas totales | 739 |
| Backend | `vacore/server.py` (96), `vacore/core.py` (230), `vacore/engine.py` (107) |
| Frontend | `web/index.html` (17), `web/app.js` (42), `web/style.css` (1, minificado) |
| Pruebas | `tests/test_core.py` — 15 pruebas |
| Dependencias de ejecución | Solo biblioteca estándar de Python. Sin Node, npm ni base externa |
| Dependencias de desarrollo | Node solo para `node --check web/app.js` |
| Almacenamiento | SQLite en `.vacore/state.sqlite3` (ignorado por Git) |

## Base de datos (SQLite)

| Tabla | Propósito |
|---|---|
| `projects` | Carpetas registradas (nombre, ruta raíz única) |
| `runs` | Ejecuciones de agente y ediciones manuales: estado, petición, resultado, cancelación |
| `events` | Registro de eventos por ejecución |
| `changes` | Cambios preparados: ruta, contenido previo y nuevo, hashes, estado de aplicación |
| `memory` | Notas de proyecto con origen y fecha |

## API HTTP local (`/api/*`)

Todas exigen cabecera `X-Vacore-Token` salvo `/`, `/app.js` y `/style.css`. Las peticiones POST exigen `Origin` igual al host local.

| Método | Ruta | Función |
|---|---|---|
| GET | `/api/health` | Estado y versión |
| GET | `/api/catalog` | Modos, skills y herramientas |
| GET | `/api/models` | Modelos Ollama detectados y estado del bloqueo de pago |
| GET/POST | `/api/projects` | Listar y registrar carpetas |
| GET | `/api/projects/{id}/tree` | Árbol de archivos filtrado |
| GET | `/api/projects/{id}/file?path=` | Leer archivo |
| GET/POST | `/api/projects/{id}/runs` | Listar y lanzar ejecución de agente |
| POST | `/api/projects/{id}/manual` | Preparar edición manual (requiere hash base) |
| GET/POST | `/api/projects/{id}/memory` | Notas de proyecto |
| POST | `/api/projects/{id}/check` | Validación sintáctica Python/JSON |
| GET | `/api/runs/{id}` | Estado y eventos |
| POST | `/api/runs/{id}/cancel`, `/retry` | Cancelar o reintentar |
| GET | `/api/changes/{id}` | Ver diff |
| POST | `/api/changes/{id}/apply`, `/rollback`, `/reconcile` | Aplicar, revertir o reconciliar (requiere `confirm: true`) |
| POST | `/api/memory/{id}` | Borrar nota (requiere `confirm: true`) |

## Comportamiento real del agente

- Un solo agente activo a la vez (`threading.Lock`).
- Contexto: hasta 8 archivos y 48 KB, leídos solo si están dentro de la raíz del proyecto.
- Modos que pueden proponer cambios: `coder` y `debug`. Los modos `tutor`, `architect` y `review` no modifican archivos.
- Las propuestas se guardan como cambios pendientes. Nada se escribe en disco sin aprobación.
- El evento final dice literalmente: "No se ejecutaron pruebas del proyecto". No hay verificación funcional.
- Proveedores: Ollama (local) y OpenAI (opcional, bloqueado por defecto con dos variables de entorno, clave y consentimiento por ejecución).

## Interfaz

- Paneles: explorador (izquierda), editor (centro) y asistente con revisión de cambios (derecha). Pestañas: Estudio, Harness y agentes, Memoria, Historial, Configuración.
- Editor: `<textarea>` de texto plano. **No hay Monaco, resaltado de sintaxis ni autocompletado.**
- No hay panel de terminal, vista previa de aplicaciones ni resultados de pruebas.

## Verificaciones realizadas

| Comprobación | Resultado | Entorno |
|---|---|---|
| `python -m unittest discover -s tests -v` | 15 pruebas, OK | Python 3.13, Linux |
| `node --check web/app.js` | Sin errores de sintaxis | Node 22.23, Linux |
| Smoke test HTTP: `GET /` | 200 y token presente | Linux, puerto 3015 |
| Smoke test HTTP: petición de API sin token | Rechazada por falta de sesión (`test_http` comprueba el código 403) | Linux |
| Arranque en Windows, interfaz y detección de Ollama | Visible en captura: proveedor Ollama con `qwen3:1.7b` | Windows, reportado por el usuario |

## Lo que no está verificado

- Una ejecución completa del agente con un modelo real en Windows (solo se probó con un modelo simulado en pruebas).
- Comportamiento con modelos grandes o con varias carpetas registradas a la vez.
- Cancelación real de la inferencia: la app documenta que solo descarta el resultado.
- Pruebas en Windows del script `scripts/test.ps1`.

## Recursos del entorno de auditoría

Este contenedor de Linux tiene 4 núcleos, 16 GB de RAM y 60 GB libres. **Estos datos corresponden a la máquina donde se auditó, no a tu PC con Windows.** Tu máquina se describió antes como de 24 GB de RAM; eso no se ha comprobado desde aquí.
