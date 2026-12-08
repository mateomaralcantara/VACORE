# VACORE Studio 0.2.0

Estudio **local-first** para crear aplicaciones web pequeñas a partir de una descripción, verlas funcionar y entender su código. Tiene tres paneles siempre visibles:

1. **Código**: archivos del proyecto, editor y cambios propuestos con su diff.
2. **Resultado**: la app ejecutándose en una vista previa aislada, con su consola de errores.
3. **Tutor**: explica qué se hizo, paso a paso, con conceptos y una pregunta para comprobar lo aprendido.

Funciona en Windows, Linux y macOS con Python 3.11 o posterior. No necesita Node, npm, Docker ni paquetes adicionales, salvo el SDK de Claude si decides usarlo. No contiene código de VACoder ni de IDE-Tutor-Agent.

## Arranque en Windows

```powershell
cd "$env:USERPROFILE\Desktop\VSC\VACORE-MASTER\VACORE-OS"
git pull
python start.py
```

También puedes hacer doble clic en `INICIAR-VACORE.bat`. Si el navegador no se abre solo, abre http://127.0.0.1:3015. Para cambiar el puerto, usa `python start.py --port 3016`. Si `python` no funciona en tu equipo, prueba `py -3 start.py`. Para detenerlo, pulsa Ctrl+C. No ejecutes dos instancias con la misma base de datos.

## Crear tu primera app

1. Pulsa **＋ Nuevo proyecto** y ponle un nombre, por ejemplo «Calculadora de propinas». Se crea una carpeta vacía en `%USERPROFILE%\VACORE-Proyectos`. Puedes cambiar esa ubicación con `$env:VACORE_PROJECTS_DIR`.
2. Escribe qué quieres construir, deja la acción en **Crear proyecto**, elige el modelo y pulsa **Construir**.
3. El modelo propone archivos (`index.html`, `style.css`, `app.js`). No se escribe nada hasta que pulses **Aplicar todos** o apliques cada cambio después de ver su diff.
4. El panel **Resultado** muestra la app. Si la consola marca errores, pulsa **Reparar errores**: VACORE envía los errores reales al modelo y este propone una corrección.
5. El **Tutor** explica cada archivo. Selecciona código en el editor y pulsa **Explicar selección**, o escribe una pregunta. Elige el nivel:
   - **Observación**
   - **Explicación**
   - **Guiado**: te da pistas sin darte la solución completa.
6. Puedes revertir cualquier cambio aplicado con **Revertir**, siempre que no hayas editado el archivo después.

Las acciones disponibles son Crear proyecto, Modificar, Reparar, Explicar, Arquitecto y Revisar. Las tres últimas no escriben archivos. Para trabajar sobre un proyecto que ya tienes, usa **Abrir carpeta existente**, mejor sobre una copia.

### Límites de la vista previa

- Solo apps web estáticas: HTML, CSS y JavaScript sin módulos. No ejecuta Python, Node, bases de datos ni servidores.
- Sin red: la app no puede llamar a APIs externas ni a CDNs, ni enviar formularios. Esos intentos aparecen en la consola como bloqueados.
- Máximo 6 archivos por ejecución, 96 KB por archivo y 48 KB de contexto enviado al modelo.

## Modelo local gratis (Ollama)

Instala Ollama desde https://ollama.com/download/windows y descarga un modelo de código:

```powershell
ollama pull qwen2.5-coder:3b
```

Mantén Ollama abierto y pulsa el botón ↻ junto a Modelo. Los modelos pequeños (de 1B a 3B) pueden producir apps incompletas o un JSON inválido. Si ocurre, reintenta o usa un modelo mayor, por ejemplo `qwen2.5-coder:7b` si tu equipo lo soporta. Si quieres que todo se quede en tu equipo, desactiva las funciones cloud de Ollama.

## Claude (de pago, bloqueado por defecto)

VACORE usa Claude Opus 5.5 (`claude-opus-5-5`) con esfuerzo alto. Cada ejecución envía tu objetivo y los archivos de contexto a Anthropic. Los cargos van a tu cuenta de la Claude Console, no a tu suscripción de claude.ai.

El precio de referencia es de 4 USD por millón de tokens de entrada y 20 USD por millón de tokens de salida. VACORE no calcula el importe ni pone un tope de gasto.

```powershell
python -m pip install anthropic
ant auth login                      # o define $env:ANTHROPIC_API_KEY en esta sesión
$env:VACORE_ALLOW_REMOTE = '1'
$env:VACORE_ALLOW_PAID = '1'
python start.py
```

Después elige el proveedor Claude, marca el consentimiento y confirma cada ejecución. Para usar otro modelo, define `$env:VACORE_ANTHROPIC_MODEL`.

Los modelos de respaldo (*fallbacks*) están activados. Si Claude rechaza una petición por seguridad, la API puede repetirla con un modelo alternativo dentro de la misma llamada. El panel Tutor indica qué modelo respondió. VACORE nunca guarda tu clave.

Si Claude Code te avisa de que tu sesión de `/login` está caducando, renuévala antes de seguir. Si no, Claude Code podría pasar a usar este inicio de sesión de la Console y facturar ahí.

### OpenAI (opcional, también bloqueado)

```powershell
$env:VACORE_ALLOW_REMOTE = '1'
$env:VACORE_ALLOW_PAID = '1'
$env:OPENAI_API_KEY = 'TU_CLAVE_API'
$env:VACORE_OPENAI_MODEL = 'ID_DE_MODELO_COMPATIBLE'
python start.py
```

No usa la cuota de ChatGPT Plus. Las variables desaparecen al cerrar la terminal.

## Pruebas

```powershell
python -m unittest discover -s tests -v
```

Las pruebas usan modelos simulados y no consumen APIs. Se probó en Linux: pruebas unitarias y un recorrido completo en navegador con un modelo simulado. **No se ha probado en Windows real ni con un modelo real.**

## Seguridad

- El servidor solo escucha en `127.0.0.1` y usa un token de sesión y comprobación de origen y host.
- La vista previa corre en un iframe `sandbox` con origen opaco: no puede leer el estudio, su token ni la API.
  - Usa una clave de vista previa distinta del token.
  - Usa una CSP sin red (`connect-src 'none'`, `form-action 'none'`).
- VACORE valida las rutas y bloquea enlaces, archivos ocultos (como `.env`), binarios y nombres sensibles.
- El modelo nunca ejecuta comandos ni escribe archivos por su cuenta. Cada cambio pasa por un diff y tu aprobación, y se puede revertir.
- No es un sandbox de procesos ni una solución multiusuario. No expongas el puerto a la red. Usa Git o copias de seguridad.

Detalles en `docs/SECURITY.md`. El estado real está en `docs/CURRENT_STATE.md` y `docs/FEATURE_MATRIX.md`.
