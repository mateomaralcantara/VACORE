# Matriz de capacidades — especificación IDE-TUTOR-AGENT 2.0 frente a VACORE 0.1.0

Estados permitidos:
- **Implementado**: existe y tiene prueba o verificación reproducible.
- **Parcial**: existe una parte; el resto de la especificación no está.
- **No implementado**: no existe en el código.

Ninguna fila está marcada como implementada sin evidencia. La columna "Evidencia" indica dónde se comprueba.

## 1. Criterios de aceptación de la sección 27

| # | Criterio | Estado | Evidencia |
|---|---|---|---|
| 1 | Abrir un proyecto existente | Implementado | `POST /api/projects`; `test_read_tree_and_secrets` |
| 2 | Navegar y editar archivos | Parcial | Explorador y editor de texto; edición solo como cambio preparado; no hay guardado directo |
| 3 | Ejecutar comandos autorizados | No implementado | No hay terminal ni ejecución de procesos |
| 4 | Modelo local y proveedor remoto autorizado | Parcial | Ollama implementado y verificado en Windows; OpenAI implementado pero no probado con clave real |
| 5 | Solicitar una modificación de código | Parcial | Modo `coder` con modelo simulado en pruebas; no probado con modelo real |
| 6 | Revisar y aprobar diferencias | Implementado | `test_stage_apply_rollback`; aprobación por archivo |
| 7 | Ejecutar pruebas del proyecto | No implementado | El evento lo declara explícitamente |
| 8 | Revertir modificaciones | Implementado | `test_stage_apply_rollback`, `test_rollback_conflict` |
| 9 | Seleccionar código y recibir explicación | No implementado | Solo se incluyen archivos completos, no selecciones |
| 10 | Convertir código en lección | No implementado | — |
| 11 | Realizar un ejercicio relacionado | No implementado | — |
| 12 | Evaluación basada en pruebas | No implementado | — |
| 13 | Consultar progreso educativo | No implementado | — |
| 14 | Establecer límites de consumo | Parcial | Se muestran tokens cuando el proveedor los informa; no hay presupuestos ni límites |
| 15 | Recuperar una tarea interrumpida | Parcial | Estado `interrupted` y reintento manual en la API; la reconciliación de cambios tiene prueba (`test_reconcile`), el reintento de ejecuciones no |

## 2. Modos de operación (sección 3)

| Modo | Estado | Nota |
|---|---|---|
| 1. Autopilot | No implementado | Sin ciclo de verificación |
| 2. Copilot | Parcial | Propuesta y aprobación manual; sin sugerencias en línea |
| 3. Tutor | Parcial | Modo `tutor` sin modificar archivos; sin diagnóstico ni niveles |
| 4. Learn by building | No implementado | — |
| 5. Architect | Parcial | Modo `architect`, solo texto |
| 6. Debugger | Parcial | Modo `debug` con propuesta de cambios; sin reproducción de fallos |
| 7. Research | No implementado | — |
| 8. Examination | No implementado | — |

## 3. Interfaz (sección 4)

| Área | Requisito | Estado |
|---|---|---|
| Izquierda | Explorador de archivos | Implementado |
| Izquierda | Proyectos | Implementado (selector) |
| Izquierda | Repositorios, Git, dependencias, recursos, MCP, academia | No implementado |
| Izquierda | Agentes | Parcial (catálogo estático en "Harness y agentes") |
| Izquierda | Historial | Implementado |
| Izquierda | Configuración | Implementado (vista de proveedor) |
| Centro | Editor con pestañas, Monaco, resaltado, autocompletado | No implementado (`textarea`) |
| Centro | Diagnósticos, LSP | No implementado |
| Centro | Diferencias | Implementado |
| Centro | Edición de varios archivos | Parcial (un archivo a la vez) |
| Centro | Vista previa, diagramas, notebooks, editor visual | No implementado |
| Derecha | Agente programador | Parcial |
| Derecha | Tutor, planificador, revisor | Parcial (modos, no paneles separados) |
| Derecha | Consumo de recursos | Parcial (solo tokens) |
| Derecha | Ejercicios, progreso educativo | No implementado |
| Inferior | Terminal, PowerShell, Bash, procesos, pruebas, problemas | No implementado |
| Inferior | Logs | Parcial (eventos por ejecución en Historial) |
| General | Paneles reorganizables, temas | No implementado |

## 4. Agentes (sección 5)

| Requisito | Estado |
|---|---|
| 30 agentes especializados | No implementado: hay 5 perfiles (`coder`, `tutor`, `architect`, `review`, `debug`) |
| Identidad, permisos, presupuesto y memoria por agente | No implementado |
| Contratos estructurados entre agentes | No implementado |
| Control de concurrencia entre agentes | No aplica: un solo agente a la vez |

## 5. Motor multimodelo y router (secciones 6 y 7)

| Requisito | Estado |
|---|---|
| Adaptador Ollama | Implementado |
| Adaptador OpenAI | Implementado (bloqueado por defecto) |
| Anthropic, Gemini, DeepSeek, OpenRouter, Groq y otros | No implementado |
| Registro de capacidades por modelo | No implementado |
| Router automático entre niveles | No implementado |
| Caché, compresión, índices, resúmenes incrementales | No implementado |
| Límites diarios, semanales o mensuales | No implementado |
| `LOCK_PAID_APIS=true` | Parcial: el bloqueo existe con otro nombre (`VACORE_ALLOW_REMOTE` y `VACORE_ALLOW_PAID`) |
| Fallback entre proveedores, circuit breakers | No implementado |
| Distinción entre consumo medido y estimado | Parcial (solo medido, cuando el proveedor lo informa) |

## 6. Tutor, aprendizaje y academia (secciones 8 a 13)

| Requisito | Estado |
|---|---|
| Tutor independiente del programador | Parcial (modo, no motor separado) |
| Niveles de intervención 1 a 5 | No implementado |
| Explicar código seleccionado | No implementado |
| Lecciones y ejercicios desde código real | No implementado |
| Academia, cursos, certificados internos | No implementado |
| Grafo de conocimiento y evaluación | No implementado |
| Laboratorios aislados | No implementado |

## 7. Ingeniería autónoma y operación (secciones 14, 18 y 21)

| Requisito | Estado |
|---|---|
| Ciclo de desarrollo completo (requisitos a observabilidad) | No implementado |
| Checkpoints persistentes | Parcial (versiones previas y posteriores de cada cambio) |
| Pausar, reanudar y cancelar tareas | Parcial (cancelar y reintentar; sin pausa) |
| Límites de intentos, duración y presupuesto | Parcial (una ejecución a la vez; sin límites de intentos) |
| Sandboxes, procesos supervisados, worktrees | No implementado |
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
| Constructor visual, vibe coding, inspector visual | No implementado |
| Voz, capturas, diagramas | No implementado |

## 9. Puntuación según la sección 26

Puntuación de **0 a 100**, asignada solo a lo verificado.

| Área | Máximo | Asignado | Motivo |
|---|---|---|---|
| IDE y experiencia de desarrollo | 10 | 2 | Editor de texto, explorador y revisión de diferencias |
| Inteligencia artificial multimodelo | 10 | 2 | Ollama y OpenAI opcional |
| Ingeniería autónoma | 15 | 1 | Solo propuesta y aprobación; sin verificación |
| Arquitectura multiagente | 10 | 0 | Un agente a la vez |
| Tutor inteligente | 15 | 1 | Modo tutor sin funciones pedagógicas |
| Academia y evaluación | 10 | 0 | No existe |
| Seguridad | 10 | 5 | Loopback, token, validación de rutas, aprobación y rollback, con pruebas |
| Control de costos | 5 | 1 | Bloqueo de pago y conteo de tokens |
| Integraciones | 5 | 0 | No existen |
| Operación local y cloud | 5 | 1 | Solo local; sin detección de recursos |
| Rendimiento y estabilidad | 5 | 1 | Pruebas de integración y reconciliación; sin medición de rendimiento |
| **Total** | **100** | **16** | |

La puntuación es subjetiva en parte, pero cada cifra tiene su motivo en la tabla anterior.
