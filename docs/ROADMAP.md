# Estado de implementación y ruta de evolución

## Operativo en 0.1.0

- Servidor HTTP local, interfaz web estática y persistencia SQLite.
- Registro de múltiples carpetas, exploración filtrada, editor UTF-8 y preparación de archivos nuevos.
- Perfiles de Harness y agente: Coder, Tutor, Arquitecto, Revisor y Depurador; cinco Skills declarativas incluidas.
- Selección explícita del contexto, memoria con notas de proyecto, un agente activo a la vez.
- Adaptador Ollama y adaptador OpenAI opcional, bloqueo financiero de API remota por defecto.
- Contrato JSON de respuesta, propuestas sin ejecución automática, diff, validación sintáctica Python/JSON, aprobación, respaldo y rollback por archivo.
- Historial, eventos, conteo de tokens cuando disponible, reintento de ejecuciones interrumpidas, reconciliación de escrituras.
- Pruebas unitarias e integración HTTP y proveedor simulado (solo test).

## Añadido en 0.4.0

- Proceso completo con nueve etapas, agente Corrector, pruebas en el navegador, prompts y habilidades como archivos, presupuesto y estado reanudable. Ver `docs/AGENT_HARNESS.md`.
- Banco de proyectos de referencia (`scripts/bench.py`). **Pendiente:** ejecutarlo con modelos reales y ajustar prompts, niveles por rol y límites con esos datos.
- **Pendiente (fase E):** ejecutar apps de Python y backends en un sandbox, y conectar Claude Code y Codex sobre una copia aislada del proyecto con los cambios entregados como pendientes.

## Añadido en 0.3.0

- Groq, Gemini, OpenRouter, Mistral, DeepSeek y Cerebras con un adaptador común, bloqueados por defecto.
- Archivo `.env` opcional con lista de nombres permitidos.
- Modo Automático: clasificación de la tarea, enrutador con prioridad Ahorro o Calidad y respaldo entre los proveedores permitidos. Detalle en `docs/MODEL_ROUTING.md`.

## Añadido en 0.2.0 (VACORE Studio)

- Crear proyecto desde cero con el modo `builder` (archivos como cambios pendientes).
- Tres paneles: Código, Resultado (vista previa aislada con consola) y Tutor (lección estructurada).
- Reparar con los errores reales de la vista previa; explicar una selección; tres niveles de tutor.
- Adaptador de Claude con SDK oficial, bloqueado por defecto.
- Detalle en `docs/CURRENT_STATE.md`.

## Pendiente / no implementado

1. **Auditoría real de los repositorios originales**. Inventario de funciones, pruebas, dependencias, licencias y migración. Integrar los módulos originales para preservar su identidad y funcionalidad.
2. IDE avanzado: editor con resaltado, LSP/AST, terminal aislada, preview segura, Git Worktrees y ejecución de pruebas en sandbox. Conectar editor existente si conviene.
3. Orquestación durable y paralela: planes con DAG, dependencias, colas, leases, reintentos acotados, checkpoints transaccionales y eventos. Meta-Harness adaptativo de múltiples implementaciones. En 0.1.0 solo hay selección por perfil y ejecución acotada de una llamada.
4. Más adaptadores: Claude, Gemini, DeepSeek, Codex, MCP, A2A, ACP mediante interfaces autorizadas; control de costos con reservas atómicas y límites de proveedor. No existe router automático todavía.
5. Memoria avanzada: búsqueda semántica, RAG, procedencia, borrado y exportación. Actualmente notas manuales con recuperación opcional de cinco notas recientes.
6. Agent/Skill/Tool/Harness/Workflow Factory con candidatos aislados, validación independiente, versionado y aprobación. Actualmente catálogo estático.
7. Evaluación independiente, Arena, benchmarks reproducibles y evolución controlada. Las pruebas de sintaxis actuales no certifican seguridad ni calidad funcional.
8. Autenticación multiusuario, aislamiento por organización, permisos granulares, auditoría y despliegue empresarial. No publicar el servidor local en Internet.

## Registro de cambios

- **2026-12-08 · Fase 0 (auditoría).** Se añadieron los documentos de diagnóstico en `docs/`: estado actual, matriz de capacidades, informe de verificación, arquitectura, plan de implementación, seguridad, enrutamiento de modelos, control de costos y motor de aprendizaje. Sin cambios de código.
  - Pruebas: 15 de 15 OK (Python 3.13, Linux). `node --check web/app.js` sin errores.
  - Verificación en Windows: la interfaz arranca y detecta Ollama (reportado por el usuario).
  - Bloqueos: decisión sobre la base del proyecto (VACORE o VACoder); licencia de VACoder sin archivo `LICENSE`; presupuesto y proveedores autorizados.
  - Puntuación de la especificación 2.0: 16 de 100 (ver `docs/FEATURE_MATRIX.md`, sección 9).
  - Siguiente fase propuesta: Fase 1, verificación funcional (ejecutar pruebas del proyecto con lista blanca y sin `shell=True`).

- **2026-12-08 · VACORE Studio 0.2.0.** Crear proyectos desde una descripción, vista previa aislada, reparación con errores reales, tutor con lecciones y niveles, adaptador de Claude.
  - Pruebas: 22 de 22 OK (Python 3.13, Linux). `node --check web/app.js` sin errores. Recorrido en navegador (`scripts/e2e/`, modelo simulado) OK.
  - Seguridad: vista previa en iframe `sandbox` y directiva CSP `sandbox` (origen opaco también en ventana nueva), sin red, con clave propia distinta del token.
  - No verificado: Windows real, modelos reales (Ollama o Claude), Python 3.11 y 3.12.
  - Puntuación de la especificación 2.0: 23 de 100 (antes 16).
  - Siguiente paso propuesto: probar en Windows con `qwen2.5-coder:3b` y, si se autoriza, con Claude; después, verificación automática tras reparar (volver a cargar la vista previa y comprobar que no hay errores).

- **2026-12-08 · VACORE Studio 0.3.0.** Más proveedores y modo Automático con respaldo.
  - Pruebas: 61 de 61 OK (Python 3.13, Linux). `node --check web/app.js` sin errores. Recorrido en navegador OK, incluido el modo Automático con un proveedor simulado.
  - Seguridad: en modo Automático solo se usan Ollama y los proveedores marcados con autorización; direcciones de proveedores fijas; las claves no aparecen en la API ni en los errores.
  - No verificado: Windows real, claves reales de cualquier proveedor, calidad de las decisiones del enrutador.
  - Puntuación de la especificación 2.0: 26 de 100 (antes 23).
  - Siguiente paso propuesto: probar en Windows el modo Automático con Ollama y Groq, y medir calidad por tipo de tarea con un conjunto fijo de encargos antes de cambiar las reglas.

## Criterio de migración

Cada componente migrado debe tener pruebas antes y después, inventario de funcionalidad, evidencia y rollback. No marcar completado por la existencia de carpetas o botones. Primero lograr paridad de programación/Tutor y luego ampliar la plataforma.
