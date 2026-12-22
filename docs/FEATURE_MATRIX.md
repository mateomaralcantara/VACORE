# Matriz de capacidades — especificación IDE-TUTOR-AGENT 2.0 frente a VACORE Studio 0.2.0

Estados permitidos:
- **Implementado**: existe y tiene prueba o verificación reproducible.
- **Parcial**: existe una parte; el resto de la especificación no está.
- **No implementado**: no existe en el código.

Ninguna fila está marcada como implementada sin evidencia. La columna "Evidencia" indica dónde se comprueba. «Recorrido e2e» es `scripts/e2e/` (navegador real, modelo simulado).

## 1. Criterios de aceptación de la sección 27

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | Abrir un proyecto existente o crear uno nuevo | Implementado | `POST /api/projects`, `POST /api/projects/new`; `test_read_tree_and_secrets`, `test_create_project`, recorrido e2e |
| 2 | Navegar y editar archivos | Parcial | Explorador y editor de texto; edición solo como cambio preparado; no hay guardado directo |
| 3 | Ejecutar comandos autorizados | No implementado | No hay terminal ni procesos. La vista previa ejecuta apps web estáticas en el navegador, no comandos |
| 4 | Modelo local y proveedor remoto autorizado | Parcial | Ollama verificado en Windows (0.1.0). OpenAI y Claude implementados y bloqueados; Claude probado solo con SDK simulado (`test_claude_adapter_with_fake_sdk`) |
| 5 | Solicitar una modificación de código | Parcial | Modos `builder`, `coder` y `debug` con modelo simulado en pruebas y recorrido e2e; no probado con modelo real |
| 6 | Revisar y aprobar diferencias | Implementado | `test_stage_apply_rollback`; aprobación por archivo |
| 7 | Ejecutar pruebas del proyecto | No implementado | El evento lo declara explícitamente |
| 8 | Revertir modificaciones | Implementado | `test_stage_apply_rollback`, `test_rollback_conflict` |
| 9 | Seleccionar código y recibir explicación | Parcial | «Explicar selección»; `test_repair_errors_selection_and_levels`, recorrido e2e. Calidad con modelo real no medida |
| 10 | Convertir código en lección | Parcial | Lección estructurada en cada ejecución (resumen, pasos, conceptos, pregunta); `test_builder_creates_files_with_lesson`. Sin lecciones guardadas ni secuencia |
| 11 | Realizar un ejercicio relacionado | No implementado | Solo una pregunta de comprobación, sin ejercicio evaluado |
| 12 | Evaluación basada en pruebas | No implementado | — |
| 13 | Consultar progreso educativo | No implementado | — |
| 14 | Establecer límites de consumo | Parcial | Se muestran tokens cuando el proveedor los informa; no hay presupuestos ni límites |
| 15 | Recuperar una tarea interrumpida | Parcial | Estado `interrupted` y reintento manual en la API; la reconciliación de cambios tiene prueba (`test_reconcile`), el reintento de ejecuciones no |

## 2. Modos de operación (sección 3)

| Modo | Estado | Nota |
|---|---|---|
| 1. Autopilot | No implementado | Sin ciclo de verificación |
| 2. Copilot | Parcial | Propuesta y aprobación manual; sin sugerencias en línea |
| 3. Tutor | Parcial | Modo `tutor` con tres niveles y explicación de selección; sin diagnóstico del alumno |
| 4. Learn by building | Parcial | Crear proyecto + lección paso a paso + vista previa; sin progresión ni ejercicios |
| 5. Architect | Parcial | Modo `architect`, solo texto |
| 6. Debugger | Parcial | Modo `debug` con los errores reales de la vista previa; sin reproducción automática ni verificación tras reparar |
| 7. Research | No implementado | — |
| 8. Examination | No implementado | — |

## 3. Interfaz (sección 4)

| Área | Requisito | Estado |
|---|---|---|
| Izquierda | Explorador de archivos | Implementado |
| Izquierda | Proyectos | Implementado (selector, crear nuevo, abrir existente) |
| Izquierda | Repositorios, Git, dependencias, recursos, MCP, academia | No implementado |
| Izquierda | Agentes | No implementado (la pestaña de catálogo se retiró en 0.2.0; el catálogo sigue en `/api/catalog`) |
| Izquierda | Historial | Implementado |
| Izquierda | Configuración | Implementado (vista de proveedor) |
| Centro | Editor con pestañas, Monaco, resaltado, autocompletado | No implementado (`textarea`) |
| Centro | Diagnósticos, LSP | No implementado |
| Centro | Diferencias | Implementado |
| Centro | Edición de varios archivos | Parcial (un archivo a la vez) |
| Centro | Vista previa | Parcial (panel Resultado: apps web estáticas, aislada y sin red) |
| Centro | Diagramas, notebooks, editor visual | No implementado |
| Derecha | Agente programador | Parcial |
| Derecha | Tutor | Parcial (panel propio con lección, conceptos, pregunta y preguntas libres) |
| Derecha | Planificador, revisor | Parcial (modos, no paneles separados) |
| Derecha | Consumo de recursos | Parcial (solo tokens) |
| Derecha | Ejercicios, progreso educativo | No implementado |
| Inferior | Terminal, PowerShell, Bash, procesos, pruebas, problemas | No implementado |
| Inferior | Logs y problemas | Parcial (eventos en Historial; consola de la vista previa con errores) |
| General | Paneles reorganizables, temas | No implementado |

## 4. Agentes (sección 5)

| Requisito | Estado |
|---|---|
| 30 agentes especializados | No implementado: hay 6 perfiles (`builder`, `coder`, `tutor`, `architect`, `review`, `debug`) |
| Identidad, permisos, presupuesto y memoria por agente | No implementado |
| Contratos estructurados entre agentes | Parcial: el proceso completo usa 8 roles (Producto, Arquitecto, Constructor, Probador, Revisor, Corrector, Pulido, Docs) con JSON validado por código y puertas por etapa (`docs/AGENT_HARNESS.md`). Secuencial, sin paralelismo; probado con modelo simulado |
| Control de concurrencia entre agentes | No aplica: un solo agente a la vez |

## 5. Motor multimodelo y router (secciones 6 y 7)

| Requisito | Estado |
|---|---|
| Adaptador Ollama | Implementado |
| Adaptador OpenAI | Implementado (bloqueado por defecto) |
| Adaptador Anthropic (Claude) | Implementado con SDK simulado (bloqueado por defecto; no probado con clave real) |
| Groq, Gemini, OpenRouter, Mistral, DeepSeek, Cerebras (interfaz compatible con OpenAI) | Implementado con respuestas simuladas; sin probar con claves reales. La ruta de Gemini y los ids de modelos no se han comprobado contra los servicios reales |
| Otros proveedores | No implementado |
| Registro de capacidades por modelo | No implementado |
| Router automático entre niveles | Parcial: modo Automático con clasificación de tarea en 3 niveles, filtro por permisos y prioridad Ahorro o Calidad (`RouterTests`). Sin niveles 0 y 4, ni calidad medida |
| Caché, compresión, índices, resúmenes incrementales | No implementado |
| Límites diarios, semanales o mensuales | No implementado (solo pausa breve tras un 429) |
| `LOCK_PAID_APIS=true` | Parcial: el bloqueo existe con otro nombre (`VACORE_ALLOW_REMOTE` y `VACORE_ALLOW_PAID`) |
| Fallback entre proveedores, circuit breakers | Parcial: hasta 4 intentos dentro de la lista permitida y pausa por proveedor tras un fallo (`AutoEngineTests`); más el respaldo de Anthropic en el servidor |
| Distinción entre consumo medido y estimado | Parcial (solo medido, cuando el proveedor lo informa) |

## 6. Tutor, aprendizaje y academia (secciones 8 a 13)

| Requisito | Estado |
|---|---|
| Tutor independiente del programador | Parcial (modo, no motor separado) |
| Niveles de intervención 1 a 5 | Parcial (3 niveles: observación, explicación, guiado) |
| Explicar código seleccionado | Parcial (con modelo simulado) |
| Lecciones y ejercicios desde código real | Parcial (lecciones por ejecución; sin ejercicios) |
| Academia, cursos, certificados internos | Parcial (ruta de aprendizaje por proyecto, examen corregido por código, constancia interna sin validez oficial; no hay cursos escritos ni verificación de identidad) |
| Grafo de conocimiento y evaluación | No implementado |
| Laboratorios aislados | No implementado |

## 7. Ingeniería autónoma y operación (secciones 14, 18 y 21)

| Requisito | Estado |
|---|---|
| Ciclo de desarrollo completo (requisitos a observabilidad) | No implementado |
| Checkpoints persistentes | Parcial (versiones previas y posteriores de cada cambio) |
| Pausar, reanudar y cancelar tareas | Parcial (cancelar y reintentar; sin pausa) |
| Límites de intentos, duración y presupuesto | Parcial (una ejecución a la vez; sin límites de intentos) |
| Sandboxes, procesos supervisados, worktrees | Parcial (sandbox del navegador para la vista previa; sin procesos ni worktrees) |
| Conector local con heartbeat y cola | No implementado |
| Autenticación multiusuario, roles, auditoría | No implementado (monousuario, token de sesión) |
| Protección contra prompt injection | Parcial (el contenido de archivos se trata como datos; no hay análisis específico) |
| Detección de secretos | Parcial (archivos sensibles bloqueados por nombre y extensión; no hay escaneo de contenido) |
| Solicitud de confirmación para operaciones destructivas | Implementado (`confirm: true` en aplicar, revertir y borrar) |

## 8. Integraciones, voz y constructor visual (secciones 16, 17 y 23)

| Requisito | Estado |
|---|---|
| Git, GitHub, Vercel, Supabase, Docker y otros | No implementado |
| Administrador MCP | No implementado |
| Plugins | No implementado |
| Crear apps desde una descripción | Parcial (apps web estáticas, con aprobación) |
| Constructor visual, inspector visual | No implementado |
| Voz, capturas, diagramas | No implementado |

## 9. Puntuación según la sección 26

Puntuación de **0 a 100**, asignada solo a lo verificado. En 0.1.0 era 16; en 0.2.0, 23; en 0.3.0, 26; en 0.4.0, 45.

| Área | Máximo | Asignado | Motivo |
|---|---|---|---|
| IDE y experiencia de desarrollo | 10 | 4 | Tres paneles, proyecto nuevo, vista previa con consola, diff; sigue sin Monaco ni terminal (antes 2) |
| Inteligencia artificial multimodelo | 10 | 5 | Ollama, OpenAI, Claude y seis proveedores más con router y respaldo; todos los remotos sin probar con claves reales (antes 3) |
| Ingeniería autónoma | 15 | 8 | Proceso por etapas con verificación real: en el navegador (apps web) o ejecutando el programa y sus pruebas (programas de Python y Node.js, con análisis previo y autorización), arquitecto de solución que elige el tipo y razona la decisión; Corrector y reversión; sin servidores, bases de datos ni paquetes externos, y probado con modelos reales solo en apps web (antes 2) |
| Arquitectura multiagente | 10 | 3 | Ocho roles con contratos y puertas, de uno en uno; sin paralelismo, memoria por agente ni medición de calidad (antes 0) |
| Tutor inteligente | 15 | 7 | Lección estructurada, tres niveles, explicar selección, ejercicios hechos con el código real (corrección por código, progreso por concepto y repaso espaciado); sin modelo del alumno más allá de aciertos por concepto, sin ejercicios de escribir código (antes 4) |
| Academia y evaluación | 10 | 3 | Ruta de aprendizaje con estado por concepto, examen de 10 preguntas que no revela nada hasta terminar y se aprueba con 70 %, constancia interna imprimible con código; sin cursos de autor, sin identidad verificada, sin probar con un modelo real |
| Seguridad | 10 | 6 | Lo anterior más vista previa aislada sin red y clave separada, con pruebas (antes 5) |
| Control de costos | 5 | 4 | Bloqueo de pago, lista permitida por ejecución, conteo de tokens, tope de llamadas y de tokens por proceso (antes 1) |
| Integraciones | 5 | 2 | Extensión de VS Code que muestra el Studio en el editor y agentes externos (Claude Code verificado contra su ayuda; Codex, Gemini CLI, Aider y OpenCode con parámetros por plantilla sin verificar) que trabajan en una copia y devuelven cambios para revisar; sin probar en un VS Code real ni con un agente real |
| Operación local y cloud | 5 | 1 | Solo local |
| Rendimiento y estabilidad | 5 | 2 | Pruebas unitarias y recorrido completo en navegador; sin medición de rendimiento (antes 1) |
| **Total** | **100** | **45** | |

La puntuación es subjetiva en parte, pero cada cifra tiene su motivo en la tabla anterior. Ninguna subida se basa en pruebas con un modelo real ni con claves reales.
