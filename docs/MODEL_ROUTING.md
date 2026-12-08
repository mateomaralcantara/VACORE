# Enrutamiento de modelos

**Estado: no implementado.** Este documento describe el diseño previsto. Hoy el usuario elige proveedor y modelo manualmente en la interfaz.

## Niveles (especificación, sección 7)

| Nivel | Uso previsto | Estado |
|---|---|---|
| 0 | Herramientas deterministas: formateo, búsqueda, validación sintáctica | Parcial: `validate()` existe |
| 1 | Modelos locales pequeños (Ollama) | Implementado manualmente |
| 2 | Modelos económicos o con cuota gratuita autorizada | No implementado |
| 3 | Modelos avanzados | Parcial: OpenAI bloqueado por defecto |
| 4 | Agentes premium para tareas críticas | No implementado |

## Criterios de decisión previstos

El router evaluará, en este orden:
1. Bloqueo de pago. Si el nivel requiere un proveedor de pago sin autorización, se detiene.
2. Tamaño del contexto frente a la ventana del modelo.
3. Complejidad y riesgo declarados por la tarea.
4. Presupuesto restante del proyecto y del día.
5. Recursos locales (RAM y, si existe, GPU).
6. Historial de éxito por tipo de tarea.

## Reglas de honestidad

- Un modelo sin cifras de cuota publicadas se marca como **desconocido**, no como ilimitado.
- Una cifra de consumo solo se muestra como **medida** si el proveedor la devuelve. Si se calcula a partir de precios, se marca como **estimada**.
- No se inventan cuotas restantes.

## Modelos locales actuales

| Modelo | Tamaño aproximado | Observación |
|---|---|---|
| `qwen2.5-coder:3b` | 1.9 GB | Recomendado en la documentación; no verificado en esta auditoría |
| `qwen3:1.7b` | No medido | Usado por el usuario en su PC; sin evaluación de calidad |

Ningún modelo local se ha evaluado con un banco de pruebas. Hasta que exista `docs/` con resultados, no se afirma ninguna calidad relativa.

## Próximos pasos

1. Registro de capacidades por modelo con campos de contexto, costo y origen de los datos.
2. Primera regla de enrutamiento: si la tarea no modifica archivos, usar el modelo local.
3. Medir calidad en un conjunto fijo de tareas antes de cambiar reglas.
