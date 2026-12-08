# Motor de aprendizaje

**Estado: no implementado.** Solo existe el modo `tutor`, que explica sin modificar archivos.

## Qué sí existe hoy

- Modo `tutor` con una skill (`pedagogy`) que pide explicación progresiva, ejemplos y preguntas de comprobación.
- El modo `tutor` no puede modificar archivos (verificado en `test_tutor_no_mutations`).
- Las explicaciones se reciben como texto en el panel de resultados.

## Diseño previsto por fases

### Fase 4a — Explicar código seleccionado

- Selección de un archivo, función o rango de líneas.
- Explicación con el modelo elegido, limitada al fragmento y a su contexto inmediato.
- No se modifica el código.

**Criterio de aceptación:** la explicación cita líneas reales del fragmento; una prueba comprueba que el fragmento enviado coincide con la selección.

### Fase 4b — Niveles de intervención

Los cinco niveles de la sección 10 se implementan como una configuración del agente programador:

| Nivel | Comportamiento |
|---|---|
| 1 Observación | El agente cambia el código y el tutor explica después |
| 2 Explicación | El agente cambia el código y explica cada cambio |
| 3 Colaboración | El usuario escribe parte del código y el agente completa |
| 4 Aprendizaje guiado | El agente da pistas, no soluciones |
| 5 Independencia | El agente no escribe código; solo evalúa |

En los niveles 4 y 5, el sistema no debe devolver la solución completa. Esto se prueba con una respuesta simulada que la contiene y debe ser bloqueada o recortada.

### Fase 5 — Lecciones y ejercicios

- Un ejercicio se genera a partir de un fragmento real, en una copia aislada del proyecto.
- La evaluación usa pruebas automatizadas, no solo la opinión del modelo.

### Dominio por concepto

Se registra por concepto: intentos, aciertos, ayudas usadas y fecha de última práctica. El índice de dominio de 0 a 100 se calcula con criterios explícitos que se documentarán antes de implementarse. Hasta entonces no se muestra ningún índice.

## Diferenciación requerida por la especificación

El sistema debe distinguir:
- Código generado por la IA.
- Código escrito por el estudiante.
- Código construido en colaboración.
- Código comprendido y explicado.
- Código implementado de forma independiente.

Esta distinción requiere registrar el origen de cada cambio. Hoy los cambios guardan contenido y hash, pero no autoría.
