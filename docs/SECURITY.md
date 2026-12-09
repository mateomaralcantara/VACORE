# Seguridad

Este documento describe lo que la aplicación hace hoy. Cada control indica si está comprobado por una prueba.

## Controles vigentes

| Control | Implementación | Prueba |
|---|---|---|
| Solo acceso local | Servidor enlazado a `127.0.0.1` | `test_http` |
| Token de sesión | Token aleatorio de 32 bytes por arranque, enviado en `X-Vacore-Token` | `test_http` |
| Comprobación de origen y host | `Host` debe ser `127.0.0.1:{puerto}`; POST exige `Origin` local | Origen y token: `test_http`. Host: revisado en código, no probado directamente |
| Rutas dentro del proyecto | `Workspace.path` valida la ruta resuelta contra la raíz | `test_read_tree_and_secrets` |
| Enlaces simbólicos bloqueados | `is_link` | `test_symlink` |
| Directorios sensibles bloqueados | `BLOCK_DIRS` incluye `.git`, `.ssh`, `.aws`, `.config`, `node_modules` y otros | `test_read_tree_and_secrets` |
| Archivos sensibles bloqueados | `BLOCK_EXT` (claves, bases, binarios) y archivos ocultos | `test_read_tree_and_secrets` |
| Archivos no leídos no se modifican | Propuesta solo sobre archivos incluidos en el contexto con su hash | `test_unseen_existing_file_rejected` |
| Conflicto de versión | Si el archivo cambió desde la lectura, se rechaza | `test_conflict` |
| Validación sintáctica antes de aplicar | Python y JSON | `test_syntax_gate` |
| Reversión por archivo | Guarda contenido previo y comprueba el estado antes de revertir | `test_stage_apply_rollback`, `test_rollback_conflict` |
| Confirmación explícita | Aplicar, revertir y borrar exigen `confirm: true` | Revisado en código, no probado directamente |
| Pago bloqueado por defecto | Requiere `VACORE_ALLOW_REMOTE=1`, `VACORE_ALLOW_PAID=1`, clave y consentimiento | `test_remote_lock` |
| Un agente a la vez | Lock no bloqueante | Revisado en código, no probado directamente |
| Límite de tamaño de solicitud | 500 KB máximo por POST | No probado directamente |
| Cabeceras de seguridad | CSP estricta, `X-Frame-Options: DENY`, `nosniff`, `no-referrer` | Revisado en código; no probado |
| Vista previa aislada | iframe `sandbox="allow-scripts allow-modals"` sin `allow-same-origin`, y la misma directiva `sandbox` en la CSP para cuando se abre en ventana nueva: origen opaco, no puede leer el estudio, su token ni la API | Recorrido `scripts/e2e/` (el iframe no accede a `parent.document`) |
| Clave de vista previa separada | `/preview/{clave}/…` usa una clave aleatoria distinta del token; comparación en tiempo constante; la clave no sirve como token de API | `test_preview_http` |
| Vista previa sin red | CSP `connect-src 'none'`, `form-action 'none'`, recursos solo del propio servidor, `frame-ancestors` limitado al estudio | `test_preview_http` (cabeceras); recorrido e2e (`fetch` externo bloqueado) |
| Rutas de la vista previa | Lee con `Workspace.read`: bloquea `..`, archivos ocultos como `.env`, enlaces y binarios; cualquier fallo devuelve 404 | `test_preview_http` |
| Mensajes del iframe filtrados | El estudio solo acepta mensajes cuyo `source` es el iframe de vista previa y con la marca `vacorePreview` | Revisado en código; recorrido e2e |
| CORS en la vista previa | `Access-Control-Allow-Origin: *` solo en respuestas de `/preview/`, para leer mensajes de error reales. Esas respuestas ya son públicas para quien tenga la clave y no usan credenciales | `test_preview_http` |
| Claude bloqueado por defecto | Mismas dos variables que OpenAI, SDK instalado, modelo autorizado, consentimiento y confirmación por ejecución. VACORE no lee ni guarda la clave: la toma el SDK de `ANTHROPIC_API_KEY` o del perfil de `ant auth login` | `test_claude_locked_by_default`, `test_claude_adapter_with_fake_sdk` |
| Direcciones de proveedores fijas | Cada URL está en el código (`COMPAT`), sin variable que la cambie: una clave solo viaja a su proveedor | Revisado en código; `test_adapter_request_shape_and_result` comprueba la URL de Groq |
| `.env` acotado | Solo `<carpeta de VACORE>/.env` (sin variable que apunte a otro sitio), nombres permitidos (`VACORE_*` y claves de proveedores), archivo normal sin enlace y de hasta 64 KB; lo ya definido en el entorno gana; nunca se escribe | `tests/test_envfile.py` |
| Valores del `.env` nunca visibles | Solo se imprimen nombres: ni la consola, ni la API, ni los errores incluyen valores | `test_values_never_appear_in_output`; humo manual del arranque real |
| Claves nunca visibles | `/api/models` y la interfaz solo indican qué falta configurar, nunca un valor | `test_models_never_expose_keys`, `test_models_endpoint_lists_all_providers_without_keys` |
| Errores del proveedor sin cuerpo | El mensaje usa el código HTTP; el cuerpo no se muestra, porque algunos proveedores repiten parte de la clave | `test_http_error_text_never_includes_response_body` |
| Proveedores de nube con permisos completos | Autorización en esa ejecución, modelo listado en `VACORE_<ID>_MODELS`, variables y clave presentes; los de pago o modelos de pago exigen `VACORE_ALLOW_PAID` | `test_adapter_refuses_without_every_permission`, `test_free_vs_paid_classes` |
| Modo Automático acotado | Solo usa Ollama y los proveedores que el usuario marcó para esa ejecución, y marcar uno exige autorización. El respaldo nunca salta a uno no marcado | `AutoEngineTests`, `RouterTests`, recorrido e2e |
| Errores y selección acotados | Máximo 20 errores de 600 caracteres y una selección de 8000 caracteres de un archivo legible del proyecto | `test_repair_errors_selection_and_levels` |
| Proyectos nuevos | Nombre convertido a un identificador seguro; se rechazan enlaces y carpetas existentes no vacías | `test_create_project` |
| Registro sin datos sensibles | `log_message` no escribe nada | Revisado en código |

## Riesgos conocidos y no cubiertos

1. **Contenido de archivos en el contexto.** Un archivo puede contener instrucciones que intenten manipular al modelo (prompt injection). Hoy el contenido se envía como datos, pero no hay defensa específica.
2. **Secretos dentro de archivos permitidos.** La detección se basa en nombres y extensiones. Un `config.py` con una clave se envía si se selecciona.
3. **Otros procesos locales.** Cualquier proceso del mismo usuario puede leer el token de la página y hacer peticiones. No hay aislamiento frente a software local hostil.
4. **Modelo remoto recibe el contexto.** Al activar un proveedor de nube (OpenAI, Claude, Groq, Gemini, OpenRouter, Mistral, DeepSeek o Cerebras), los archivos seleccionados salen del equipo. El consentimiento es por ejecución, pero el usuario debe revisar qué archivos incluye.
5. **Claves en texto plano.** Si usas `.env`, las claves quedan sin cifrar en tu disco. Está excluido de Git y VACORE no lo muestra, pero cualquier persona o programa con acceso a tu carpeta puede leerlo. No lo compartas ni lo subas a ningún sitio; si se filtra, revoca la clave en el proveedor.
6. **Planes gratis y datos.** Gemini y Mistral pueden usar lo que envías para mejorar sus productos en el plan gratis. VACORE lo avisa, pero no puede impedirlo: no uses esos proveedores con código privado.
7. **Cuenta con facturación.** Que VACORE trate a Groq, Gemini o Mistral como «gratis con límites» no impide un cobro si la cuenta o el proyecto del proveedor tiene facturación activa. VACORE no puede verlo.
8. **Base de datos sin cifrar.** `.vacore/state.sqlite3` contiene código y notas en texto plano. Está excluida de Git, pero cualquiera con acceso al disco la puede leer.
9. **Sin registro de auditoría.** No hay registro persistente de quién aprobó qué. El historial de ejecuciones sí conserva eventos.
10. **El código generado se ejecuta en tu navegador.** La vista previa aísla el iframe y le quita la red, pero el JavaScript generado consume CPU y puede abrir diálogos. Si una app se bloquea, recarga el estudio. El botón de abrir en ventana nueva muestra la app fuera del estudio con el mismo aislamiento y sin red.
11. **Respaldo de Claude.** Con los modelos de respaldo activados, una petición rechazada puede completarse con otro modelo de Anthropic y facturarse a su precio. El modelo que respondió se muestra en el panel Tutor.
12. **Sin ejecución aislada de procesos.** Cuando se añada ejecución de pruebas, debe hacerse en un sandbox (Docker o equivalente), no en el sistema anfitrión.

## Reglas para desarrollo futuro

- Ningún comando se ejecuta con `shell=True`.
- Ningún proveedor de pago se activa sin autorización explícita del usuario.
- Ninguna clave se escribe en el repositorio, en la base de datos ni en los registros.
- Todo contenido de herramientas externas, incluido el código del proyecto, se trata como dato no confiable.
- Cualquier cambio en controles de esta tabla requiere prueba nueva o actualizada.


## Proceso completo (0.4.0)

- En los niveles `puntos` y `auto` el proceso aplica cambios al proyecto sin pedir confirmación en cada paso. Siempre se guardan versiones previas y la aceptación final la da el usuario.
- La vista previa ejecuta un corredor de pruebas fijo (`postMessage`); los pasos de prueba que escribe el modelo son datos declarativos de una lista cerrada (clic, escribir, esperar texto, etc.), nunca código.
- Un tope de llamadas por proceso (`max_calls`, 40 por defecto, 150 como máximo) limita el gasto.
