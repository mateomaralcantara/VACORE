# Estado actual verificado — VACORE Studio 0.2.0

Fecha: 2026-12-08. Base anterior: `fb67c82` (0.1.0 más documentos de la Fase 0).
Método: lectura del código, pruebas unitarias y un recorrido completo en navegador (Chromium con Playwright) con un modelo simulado, todo en Linux.

## Inventario

| Elemento | Valor |
|---|---|
| Backend | `vacore/core.py` (250 líneas), `vacore/engine.py` (226), `vacore/server.py` (136) |
| Frontend | `web/index.html` (145), `web/app.js` (448), `web/style.css` (161) |
| Pruebas | `tests/test_core.py`: 22 pruebas. `scripts/e2e/`: recorrido en navegador (opcional, requiere Node y Playwright) |
| Dependencias de ejecución | Solo biblioteca estándar de Python. Opcional: SDK `anthropic` para usar Claude |
| Almacenamiento | SQLite en `.vacore/state.sqlite3` (ignorado por Git). Proyectos nuevos en `~/VACORE-Proyectos` o `VACORE_PROJECTS_DIR` |

## Novedades de 0.2.0

- **Crear proyecto desde cero**: `POST /api/projects/new` crea una carpeta vacía con nombre seguro y la registra. El modo `builder` genera `index.html`, `style.css` y `app.js` siempre como cambios pendientes.
- **Vista previa aislada**: `GET /preview/{clave}/{proyecto}/{ruta}` sirve los archivos del proyecto a un iframe `sandbox="allow-scripts allow-modals"`.
  - Inyecta un script que envía al estudio errores, avisos de consola y recursos bloqueados.
  - Los scripts del proyecto se cargan en modo CORS para que los errores muestren su mensaje real.
- **Reparar con errores reales**: el modo `debug` recibe los errores de la consola de la vista previa (`runtime_errors`, máximo 20).
- **Tutor con lección estructurada**: cada respuesta puede incluir `lesson` con resumen, pasos por archivo (qué y por qué), conceptos y una pregunta de comprobación.
  - Niveles: observación, explicación y guiado (sin solución completa).
  - **Explicar selección** envía el fragmento seleccionado (máximo 8000 caracteres) de un archivo guardado.
- **Claude (Anthropic)**: adaptador con el SDK oficial, modelo `claude-opus-5-5`, esfuerzo alto, streaming y respaldo automático en el servidor ante rechazos.
  - Bloqueado por defecto con las mismas dos variables que OpenAI, más consentimiento y confirmación por ejecución.
  - El panel Tutor muestra qué modelo respondió.
- **Interfaz nueva de tres paneles**: Código, Resultado y Tutor, con barra de proyecto y barra de instrucción.

## API HTTP local

Todas las rutas `/api/*` exigen `X-Vacore-Token`. Los POST exigen `Origin` local. Las rutas `/preview/*` no aceptan el token y exigen la clave de vista previa en la URL.

| Método | Ruta | Función |
|---|---|---|
| GET | `/api/health` | Estado, versión y carpeta de proyectos nuevos |
| GET | `/api/catalog` | Modos, skills y herramientas |
| GET | `/api/models` | Modelos Ollama, estado de OpenAI y Claude, bloqueo de pago |
| GET/POST | `/api/projects` | Listar y registrar carpetas existentes |
| POST | `/api/projects/new` | Crear proyecto vacío |
| GET | `/api/projects/{id}/tree`, `/file?path=` | Árbol y lectura de archivos |
| GET/POST | `/api/projects/{id}/runs` | Listar y lanzar ejecuciones (`errors`, `selection`, `tutor_level` opcionales) |
| POST | `/api/projects/{id}/manual`, `/check` | Edición manual preparada y validación sintáctica |
| GET/POST | `/api/projects/{id}/memory` | Notas de proyecto |
| GET/POST | `/api/runs/{id}`, `/cancel`, `/retry` | Estado, cancelar, reintentar |
| GET/POST | `/api/changes/{id}`, `/apply`, `/rollback`, `/reconcile` | Diff y operaciones (requieren `confirm: true`) |
| GET | `/preview/{clave}/{proyecto}/{ruta}` | Vista previa con CSP sin red |

## Comportamiento real del agente

- Un agente activo a la vez. Contexto de hasta 8 archivos y 48 KB; en `builder` siempre se envía el índice de archivos.
- Modos que proponen cambios: `builder`, `coder` y `debug` (máximo 6 archivos por ejecución). `tutor`, `architect` y `review` solo responden.
- Nada se escribe sin aprobación. El modelo no ejecuta comandos.
- La vista previa ejecuta HTML, CSS y JavaScript en el navegador. No ejecuta Python, Node ni servidores, y no tiene red.

## Verificaciones realizadas

| Comprobación | Resultado | Entorno |
|---|---|---|
| `python -m unittest discover -s tests -v` | 22 pruebas, OK | Python 3.13, Linux |
| `node --check web/app.js` | Sin errores | Node 22, Linux |
| Recorrido en navegador (`scripts/e2e/`) | OK (ver detalle abajo) | Chromium, Linux, modelo simulado |
| 0.1.0 en Windows con Ollama | La interfaz arrancó y detectó `qwen3:1.7b` (captura del usuario) | Windows; 0.2.0 no probada ahí |

El recorrido en navegador hace y comprueba estos pasos:

1. Crea un proyecto.
2. Construye una calculadora de propinas con un error a propósito y aplica los tres archivos.
3. Comprueba que la consola muestra `ReferenceError: actualizr is not defined (app.js:12)` y el `fetch` externo bloqueado.
4. Repara con esos errores.
5. Comprueba el cálculo: 80 con un 15 % da 12.00 y 92.00.
6. Comprueba que el iframe no puede leer el estudio.
7. Explica una selección.
8. Confirma que la página del estudio no tiene errores propios.

## Lo que no está verificado

- 0.2.0 en Windows real.
- Cualquier modelo real: la calidad de las apps y de las lecciones con Ollama (modelos de 1B a 3B) o con Claude no se ha medido.
- Llamadas reales a Claude u OpenAI (solo SDK y respuestas simuladas).
- Python 3.11 y 3.12 (solo se probó 3.13). Navegadores distintos de Chromium.
- Cancelación con inferencia en curso (solo descarta el resultado).
