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
| Errores y selección acotados | Máximo 20 errores de 600 caracteres y una selección de 8000 caracteres de un archivo legible del proyecto | `test_repair_errors_selection_and_levels` |
| Proyectos nuevos | Nombre convertido a un identificador seguro; se rechazan enlaces y carpetas existentes no vacías | `test_create_project` |
| Registro sin datos sensibles | `log_message` no escribe nada | Revisado en código |

## Riesgos conocidos y no cubiertos

1. **Contenido de archivos en el contexto.** Un archivo puede contener instrucciones que intenten manipular al modelo (prompt injection). Hoy el contenido se envía como datos, pero no hay defensa específica.
2. **Secretos dentro de archivos permitidos.** La detección se basa en nombres y extensiones. Un `config.py` con una clave se envía si se selecciona.
3. **Otros procesos locales.** Cualquier proceso del mismo usuario puede leer el token de la página y hacer peticiones. No hay aislamiento frente a software local hostil.
4. **Modelo remoto recibe el contexto.** Al activar OpenAI o Claude, los archivos seleccionados salen del equipo. El consentimiento es por ejecución, pero el usuario debe revisar qué archivos incluye.
5. **Base de datos sin cifrar.** `.vacore/state.sqlite3` contiene código y notas en texto plano. Está excluida de Git, pero cualquiera con acceso al disco la puede leer.
6. **Sin registro de auditoría.** No hay registro persistente de quién aprobó qué. El historial de ejecuciones sí conserva eventos.
7. **El código generado se ejecuta en tu navegador.** La vista previa aísla el iframe y le quita la red, pero el JavaScript generado consume CPU y puede abrir diálogos. Si una app se bloquea, recarga el estudio. El botón de abrir en ventana nueva muestra la app fuera del estudio con el mismo aislamiento y sin red.
8. **Respaldo de Claude.** Con los modelos de respaldo activados, una petición rechazada puede completarse con otro modelo de Anthropic y facturarse a su precio. El modelo que respondió se muestra en el panel Tutor.
9. **Sin ejecución aislada de procesos.** Cuando se añada ejecución de pruebas, debe hacerse en un sandbox (Docker o equivalente), no en el sistema anfitrión.

## Reglas para desarrollo futuro

- Ningún comando se ejecuta con `shell=True`.
- Ningún proveedor de pago se activa sin autorización explícita del usuario.
- Ninguna clave se escribe en el repositorio, en la base de datos ni en los registros.
- Todo contenido de herramientas externas, incluido el código del proyecto, se trata como dato no confiable.
- Cualquier cambio en controles de esta tabla requiere prueba nueva o actualizada.
