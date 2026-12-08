# Control de costos

**Estado: parcial.** Solo existen el bloqueo de pago y el registro de tokens cuando el proveedor los informa.

## Lo que existe hoy

| Control | Detalle | Estado |
|---|---|---|
| Bloqueo de APIs de nube | `VACORE_ALLOW_REMOTE`, y `VACORE_ALLOW_PAID` para las de pago; clave y consentimiento por ejecución | Implementado y probado (`test_remote_lock`, `tests/test_routing.py`) |
| Lista de proveedores permitidos en modo Automático | Sin marcar ninguno, solo se usa Ollama; el respaldo nunca sale de la lista | Implementado y probado (`AutoEngineTests`) |
| Indicador en la interfaz | Muestra "APIs de pago bloqueadas" | Implementado |
| Conteo de tokens | Tokens de entrada y salida guardados en la ejecución | Implementado con todos los proveedores, cuando informan el dato |
| Límite de una ejecución a la vez | Evita gastos paralelos | Implementado |
| Límite de contexto | 8 archivos y 48 KB por ejecución | Implementado |
| Límite de salida | 8192 tokens por respuesta en Ollama, OpenAI y los proveedores compatibles; 32000 en Claude | Implementado |

## Lo que se declara explícitamente

La aplicación no calcula importes en dinero. Según el código, `cost_usd` se devuelve como `null`. Esto es correcto: no hay precios publicados verificados en el sistema.

## Lo que falta (sección 7 de la especificación)

- Presupuestos diarios, semanales y mensuales.
- Presupuesto por proyecto.
- Alertas de consumo.
- Estimación previa de costos.
- Presupuesto que corte el respaldo automático. Hoy el respaldo puede probar hasta 4 proveedores de la lista permitida y cada llamada puede costar.
- Historial agregado de consumo.
- Distinción formal entre consumo medido, estimado y desconocido en la interfaz.

## Regla de diseño

Ninguna operación que pueda generar costos externos debe ejecutarse sin autorización expresa. Cuando se añadan presupuestos, la regla se aplica antes de llamar al proveedor, no después.

## Interruptor global

La especificación pide `LOCK_PAID_APIS=true`. Hoy el equivalente es la combinación de `VACORE_ALLOW_REMOTE` y `VACORE_ALLOW_PAID`. Unificarlos en un solo interruptor es un cambio pendiente de baja complejidad.
