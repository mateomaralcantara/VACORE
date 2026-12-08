# Enrutamiento de modelos

**Estado: parcial (0.3.0).** Existe un enrutador determinista con respaldo entre proveedores. No usa un modelo para decidir, no mide la calidad real y no controla presupuestos.

## Cómo decide (`vacore/router.py`)

1. **Clasifica la tarea** en nivel 1, 2 o 3, y guarda los motivos para mostrarlos al usuario.
   - Explicar o explicar una selección: nivel 1.
   - Arquitecto y Revisar: nivel 2.
   - Crear, Modificar y Reparar: nivel 1, y sube un nivel por cada uno de estos:
     - objetivo de más de 400 caracteres;
     - una palabra de tema avanzado (arquitectura, seguridad, base de datos, API, backend, etc.);
     - más de 16 KB de contexto.
   - Cinco o más errores a la vez suben un nivel. El máximo es 3.
2. **Filtra por permisos** (reglas duras, no puntuables):
   - Ollama siempre es candidato.
   - Un proveedor de nube solo es candidato si el usuario lo marcó para esta ejecución **y** dio su autorización, y si está configurado y desbloqueado.
   - Un proveedor sin marcar ni se menciona.
   - Un proveedor que falló hace poco queda en pausa: 60 s tras un 429, 30 s tras un error 5xx o de red, y 300 s o 600 s si falla por modelo o credenciales (400, 404, 401 y 403).
3. **Ordena** a los que alcanzan el nivel de la tarea:
   - Prioridad **Ahorro** (por defecto): local, luego gratis con límites, luego de pago barato, luego de pago.
   - Prioridad **Calidad**: el más fuerte primero.
   - Si nadie alcanza el nivel, usa el mejor disponible y lo avisa («se usó el mejor disponible»).
4. **Ejecuta con respaldo**: prueba hasta 4 proveedores, uno por uno. Si uno falla (límite, red, credenciales o JSON inválido), registra el motivo y pasa al siguiente. Si todos fallan, la ejecución falla sin aplicar nada. Los cambios propuestos siguen pasando por diff y aprobación.

La interfaz muestra el nivel, los motivos y la cadena de intentos (`✗ groq → ✓ ollama`).

## Fuerza de los modelos: son suposiciones

| Origen | Fuerza (1 a 3) |
|---|---|
| Ollama | Por el tamaño en la etiqueta del modelo: hasta 4B es 1, hasta 14B es 2 y más es 3. Sin tamaño, 1 |
| Groq, Gemini, OpenRouter, Mistral, Cerebras | 2 |
| DeepSeek, OpenAI, Claude | 3 |

Ninguna de estas cifras se ha medido con un banco de pruebas. Cada modelo puede cambiarse con `id@N` en `VACORE_<PROVEEDOR>_MODELS`, por ejemplo `VACORE_GROQ_MODELS='modelo-grande@3,modelo-pequeno@1'`. Las reglas y los umbrales son un primer ajuste, no están calibrados.

## Proveedores

| Proveedor | Clase | Qué exige |
|---|---|---|
| Ollama | Local | Ollama abierto |
| Groq, Gemini, Mistral | Gratis con límites | `VACORE_ALLOW_REMOTE=1`, clave y `VACORE_<ID>_MODELS` |
| OpenRouter | Gratis solo para ids `:free`; de pago para el resto | Lo mismo, y `VACORE_ALLOW_PAID=1` para los de pago |
| DeepSeek, Cerebras | De pago | Lo mismo y `VACORE_ALLOW_PAID=1` |
| OpenAI, Claude | De pago | Como antes (ver README) |

La dirección de cada proveedor está fija en el código para que una configuración no pueda enviar una clave a otro servidor. Que el plan sea gratis no impide que el proveedor use los datos para entrenar ni que cobre si la cuenta tiene facturación: lo dice la nota de cada proveedor en la interfaz.

## Reglas de honestidad

- Un modelo sin cifras de cuota publicadas se marca como **desconocido**, no como ilimitado.
- Una cifra de consumo solo se muestra como **medida** si el proveedor la devuelve. No se calculan importes: `cost_usd` es `null`.
- No se inventan cuotas restantes. Las pausas por 429 son un respiro local, no un conteo de cuota.

## Lo que falta

- Calidad medida por tipo de tarea y reglas ajustadas con esos resultados.
- Dividir una tarea grande en pasos con modelos distintos (planificar, construir, revisar).
- Verificación automática del resultado antes de pasar al siguiente modelo. Hoy el cambio de proveedor ocurre por fallos de la llamada o del formato.
- Presupuestos, estimación previa de costos y nivel 0 con herramientas deterministas.
- Claude Code y Codex como agentes: necesitan una copia aislada del proyecto y entrega de sus cambios como cambios pendientes.
