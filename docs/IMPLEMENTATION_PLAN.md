# Plan de implementación

Basado en la sección 25 de la especificación y en el estado verificado en `CURRENT_STATE.md`. Cada fase tiene criterios de salida comprobables. No se avanza a la siguiente sin cumplir los de la anterior.

## Fase 0 — Auditoría (completada)

**Entregables:** `CURRENT_STATE.md`, `FEATURE_MATRIX.md`, `VERIFICATION_REPORT.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, `SECURITY.md`, `LEARNING_ENGINE.md`, `MODEL_ROUTING.md`, `COST_CONTROL.md`.

**Criterio de salida:** inventario verificable, pruebas reproducibles, matriz de capacidades y lista de bloqueos. Cumplido con lo descrito en `VERIFICATION_REPORT.md`.

**Bloqueos registrados:**
- Decisión sobre la base del proyecto (VACORE o VACoder). Pendiente del usuario.
- Licencia de VACoder. Pendiente del usuario.
- Presupuesto y proveedores autorizados. Pendiente del usuario.

## Fase 1 — Núcleo de verificación

Cerrar la brecha más grave: el agente propone, pero nadie comprueba que el resultado funciona.

| Tarea | Criterio de aceptación |
|---|---|
| Ejecutar pruebas del proyecto con una lista blanca de comandos | Una prueba que pasa y otra que falla quedan registradas con su salida |
| Ejecutar los procesos sin `shell=True` y con tiempo máximo | Un comando con `&` o `;` es rechazado; un proceso que excede el límite termina |
| Mostrar resultados de pruebas en el panel inferior | Se ve el resultado en la interfaz |
| Editor con pestañas | Dos archivos abiertos a la vez, sin perder cambios al cambiar de pestaña |

**Dependencia:** decisión sobre la base del proyecto, si se reutiliza `VACoder/lib/security/command-policy.ts` como referencia de diseño (no copiar código sin licencia).

## Fase 2 — Motor multimodelo y control de costos

| Tarea | Criterio de aceptación |
|---|---|
| Registro de capacidades por modelo | Cada modelo tiene contexto máximo y marca de datos medidos o estimados |
| Presupuesto por proyecto y por día | Una ejecución que supera el presupuesto se rechaza antes de llamar al proveedor |
| Estimación previa de tokens | Se muestra un rango antes de ejecutar |
| Un proveedor adicional autorizado | Pruebas con clave real solo tras autorización explícita |

## Fase 3 — Agentes con verificación

| Tarea | Criterio de aceptación |
|---|---|
| Ciclo: planificar, escribir, probar, corregir | Se detiene al cumplir 3 intentos o al superar el presupuesto |
| Agente revisor separado | Puede rechazar un cambio con razón registrada |
| Checkpoints de cada paso | Se puede volver a cualquier checkpoint |

## Fase 4 — Tutor

Ver `LEARNING_ENGINE.md`. Empieza por explicar un archivo seleccionado y una función, sin lecciones ni ejercicios.

## Fase 5 — Academia y evaluación

Pendiente. Depende de la Fase 1 para evaluar con pruebas reales.

## Fase 6 en adelante

Ingeniería autónoma completa, constructor visual, integraciones, operación híbrida, multimodalidad y optimización: según la especificación, secciones 25 y siguientes. Cada una se planifica al cerrar la anterior.

## Regla de avance

Una fase solo se marca como completada si:
1. Sus pruebas automatizadas pasan.
2. Hay una prueba manual documentada o una captura.
3. `FEATURE_MATRIX.md` refleja el nuevo estado.
4. `ROADMAP.md` registra el cambio.
