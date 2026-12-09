# Estado actual verificado — VACORE Studio 0.4.0

Fecha: 2026-12-08. Base anterior: 0.2.0 (`05118ee`).
Método: lectura del código, pruebas unitarias y un recorrido completo en navegador (Chromium con Playwright) con un modelo simulado, todo en Linux.

## Inventario

| Elemento | Valor |
|---|---|
| Backend | `vacore/core.py` (250 líneas), `vacore/engine.py` (295), `vacore/server.py` (136), `vacore/providers.py` (80), `vacore/router.py` (87), `vacore/pipeline.py`, `vacore/prompts.py`, `vacore/staticcheck.py`, `vacore/doctor.py` |
| Frontend | `web/index.html` (167), `web/app.js` (525), `web/style.css` (173) |
| Pruebas | `tests/test_core.py` (23), `tests/test_routing.py` (24) y `tests/test_envfile.py` (8) y `tests/test_doctor.py` (6) y `tests/test_pipeline.py` (20): 81 en total. `scripts/e2e/`: recorrido en navegador (opcional, requiere Node y Playwright) |
| Dependencias de ejecución | Solo biblioteca estándar de Python. Opcional: SDK `anthropic` para usar Claude |
| Almacenamiento | SQLite en `.vacore/state.sqlite3` (ignorado por Git). Proyectos nuevos en `~/VACORE-Proyectos` o `VACORE_PROJECTS_DIR` |

## Novedades de 0.4.0

- **Proceso completo por etapas** (`vacore/pipeline.py`): especificación, arquitectura, construcción, verificación, revisión, corrección, pulido, documentación y aceptación, con puertas comprobadas por código. Detalle en `docs/AGENT_HARNESS.md`.
- **Agente Corrector**: corrige fallos medidos (pruebas, consola, estático, revisión), con historial, subida de nivel y límite de rondas.
- **Pruebas en el navegador**: pasos declarativos (lista cerrada) que el estudio ejecuta en la vista previa aislada.
- **Prompts y habilidades como archivos** (`vacore/prompts`, `vacore/skills`), elegidas por el orquestador; habilidades propias con `VACORE_SKILLS_DIR`.
- Revisor de otro proveedor que el Constructor (preferencia), presupuesto de llamadas, estado persistente y reanudable, pulido que se revierte si rompe algo.
- `scripts/bench.py`: cinco proyectos de referencia para comparar modelos y prompts. `vacore/staticcheck.py`: comprobación estática de HTML, JS y CSS.
- **No verificado:** ningún modelo real ha ejecutado el proceso; los prompts y niveles por rol son suposiciones iniciales.

## Novedades de 0.3.0

- **Seis proveedores más** con una sola interfaz (chat completions compatible con OpenAI): Groq, Gemini, OpenRouter, Mistral, DeepSeek y Cerebras. Direcciones fijas en el código; modelos y claves por variables de entorno; bloqueados por defecto.
- **Modo Automático** (proveedor por defecto): clasifica la tarea, elige entre Ollama y los proveedores que el usuario marcó para esa ejecución, y prueba el siguiente si uno falla. Sin proveedores marcados, solo usa Ollama. La interfaz muestra el nivel, los motivos y la cadena de intentos.
- **Archivo `.env` opcional** (`.env.example` como plantilla): VACORE lo lee al arrancar, acepta solo nombres propios, no pisa lo definido en el entorno y nunca imprime valores.
- Los errores de proveedor conservan el código HTTP (sin mostrar el cuerpo), lo que permite pausar un proveedor tras un 429.
- El recorrido en navegador cubre el modo Automático, con un Groq simulado que devuelve 429 y el respaldo en Ollama.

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
| `python -m unittest discover -s tests -v` | 81 pruebas, OK | Python 3.13, Linux |
| `node --check web/app.js` | Sin errores | Node 22, Linux |
| Recorrido en navegador (`scripts/e2e/`) | OK (ver detalle abajo) | Chromium, Linux, modelo simulado |
| 0.2.0 en Windows con Ollama | Crear una calculadora de propinas con `qwen2.5-coder:3b` funcionó (capturas del usuario) | Windows; 0.3.0 no probada ahí |

El recorrido en navegador hace y comprueba estos pasos:

1. Crea un proyecto.
2. Construye una calculadora de propinas con un error a propósito y aplica los tres archivos.
3. Comprueba que la consola muestra `ReferenceError: actualizr is not defined (app.js:12)` y el `fetch` externo bloqueado.
4. Repara con esos errores.
5. Comprueba el cálculo: 80 con un 15 % da 12.00 y 92.00.
6. Comprueba que el iframe no puede leer el estudio.
7. Explica una selección.
8. Recarga la página y comprueba que la última ejecución reaparece.
9. En modo Automático sin nube permitida, comprueba que solo se usa Ollama.
10. Permite un Groq simulado que devuelve 429 y comprueba el respaldo en Ollama.
11. Confirma que la página del estudio no tiene errores propios.

## Lo que no está verificado

- 0.3.0 en Windows real.
- Cualquier proveedor de nube con una clave real: los adaptadores y el enrutador se probaron solo con respuestas simuladas. Rutas, ids de modelos y cuotas no están comprobados.
- Que las reglas del enrutador elijan bien: los niveles y los umbrales son un primer ajuste sin medir.
- Cualquier modelo real: la calidad de las apps y de las lecciones con Ollama (modelos de 1B a 3B) o con Claude no se ha medido.
- Llamadas reales a Claude u OpenAI (solo SDK y respuestas simuladas).
- Python 3.11 y 3.12 (solo se probó 3.13). Navegadores distintos de Chromium.
- Cancelación con inferencia en curso (solo descarta el resultado).
