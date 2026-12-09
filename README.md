# VACORE Studio 0.3.0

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

El proveedor por defecto es Automático: sin marcar nada en la nube, equivale a usar solo Ollama. Las acciones disponibles son Crear proyecto, Modificar, Reparar, Explicar, Arquitecto y Revisar. Las tres últimas no escriben archivos. Para trabajar sobre un proyecto que ya tienes, usa **Abrir carpeta existente**, mejor sobre una copia.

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

## Configuración con `.env` (recomendado en Windows)

En vez de escribir `$env:...` en cada sesión de PowerShell, puedes guardar tus claves y permisos en un archivo `.env`.

```powershell
copy .env.example .env
notepad .env
```

Rellena solo lo que vayas a usar y guarda. Al arrancar, VACORE lo lee y escribe en la consola los **nombres** que cargó, nunca los valores.

- El archivo debe llamarse exactamente `.env` y estar en la carpeta de VACORE, junto a `start.py`. Si Notepad lo guarda como `.env.txt`, renómbralo. En PowerShell: `ren .env.txt .env`.
- Sin espacios alrededor del `=`. Un valor vacío se ignora.
- Lo que ya esté definido en PowerShell tiene prioridad sobre el archivo.
- Solo se aceptan nombres propios de VACORE: `VACORE_*` y las claves de los proveedores. Cualquier otro, como `PATH` o `PYTHONPATH`, se ignora.
- **Comprobar que todo está bien configurado:** `python start.py --check` lista qué proveedores están listos y qué falta, sin red. `python start.py --check --live` además pide a cada proveedor su lista de modelos para confirmar que la clave funciona y que los IDs de tu `.env` existen. Esa petición no consume tokens ni envía tu código, y no se imprime ninguna clave. Con el entorno virtual: `.venv\Scripts\python start.py --check --live`. Para ver los IDs de modelo que ofrece cada proveedor con tu clave y copiarlos al `.env`: `python start.py --models` o doble clic en `LISTAR-MODELOS.bat`. En Windows también puedes hacer doble clic en `REVISAR-APIS.bat`: usa `.venv` si existe, ejecuta la revisión con red y deja la ventana abierta.
- `.env` está en `.gitignore`, así que no se sube a GitHub. **Es texto plano en tu disco**: no lo compartas, no lo pegues en un chat y no lo subas a ningún sitio. Si una clave se filtra, bórrala y crea otra en el panel del proveedor.
- VACORE solo lee este archivo, nunca lo escribe. Tampoco lee los `.env` de tus proyectos: están bloqueados.
- Cambia el archivo y reinicia VACORE para que lo vuelva a leer.

## Modo Automático y más modelos en la nube

En **Proveedor → Automático**, VACORE elige el modelo para cada tarea y, si uno falla, prueba el siguiente.

- **Por defecto solo usa Ollama en tu PC.** Para permitirle escalar a la nube, marca los proveedores en «Nube permitida» y la casilla de autorización. VACORE nunca usa uno que no hayas marcado, ni siquiera como respaldo.
- Clasifica la tarea en nivel 1, 2 o 3 según el tipo de acción, la longitud del objetivo, si trata un tema avanzado y cuánto contexto lleva. Escoge el más barato que alcance ese nivel (prioridad **Ahorro**), o el más fuerte (prioridad **Calidad**).
- Muestra en el panel Tutor qué nivel decidió, por qué y la cadena de intentos, por ejemplo `✗ groq → ✓ ollama`.
- Si un proveedor devuelve un límite (429) queda en pausa unos minutos.

Proveedores disponibles, todos bloqueados hasta que los configures:

| Proveedor | Plan | Clave | Modelos |
|---|---|---|---|
| Groq | Gratis con límites | `GROQ_API_KEY` | `VACORE_GROQ_MODELS` |
| Gemini | Gratis con límites | `GEMINI_API_KEY` | `VACORE_GEMINI_MODELS` |
| OpenRouter | `:free` gratis; el resto de pago | `OPENROUTER_API_KEY` | `VACORE_OPENROUTER_MODELS` |
| Mistral | Gratis con límites | `MISTRAL_API_KEY` | `VACORE_MISTRAL_MODELS` |
| DeepSeek | De pago | `DEEPSEEK_API_KEY` | `VACORE_DEEPSEEK_MODELS` |
| Cerebras | Créditos de prueba, luego de pago | `CEREBRAS_API_KEY` | `VACORE_CEREBRAS_MODELS` |

Ejemplo con Groq. Copia el id exacto del modelo desde la consola de Groq: VACORE no lo inventa, porque los ids cambian. En `.env` son las mismas líneas sin `$env:` ni comillas; en PowerShell:

```powershell
$env:VACORE_ALLOW_REMOTE = '1'
$env:GROQ_API_KEY = 'TU_CLAVE'
$env:VACORE_GROQ_MODELS = 'ID_DEL_MODELO'
python start.py
```

- Varios modelos van separados por comas. Para indicar su fuerza de 1 a 3, añade `@N`: `VACORE_GROQ_MODELS='modelo-grande@3,modelo-chico@1'`. Sin `@N`, VACORE supone un valor por proveedor (ver `docs/MODEL_ROUTING.md`).
- Los de pago (DeepSeek, Cerebras y los modelos de OpenRouter sin `:free`) exigen además `$env:VACORE_ALLOW_PAID = '1'`.
- **Privacidad:** en los planes gratis de Gemini y Mistral el proveedor puede usar tus datos. No los marques con código privado. Un plan «gratis» puede cobrar si tu cuenta tiene facturación activa.
- Las direcciones de los proveedores están fijas en el código y las claves nunca se muestran. VACORE no las guarda en ningún sitio: las lee del entorno o de tu `.env`.
- Nada de esto se ha probado con claves reales. Se probó con respuestas simuladas. La dirección de Gemini y los ids de modelos hay que verificarlos en tu primer uso.

Claude Code y Codex todavía no están conectados: necesitan una copia aislada del proyecto (ver `docs/MODEL_ROUTING.md`).

## Proceso completo (calidad)

En **Acción** elige **Proceso completo (calidad)** y pulsa **Iniciar proceso completo**. En vez de una sola respuesta, el proyecto pasa por especificación, arquitectura, construcción, verificación en el navegador, revisión, corrección, pulido, documentación y aceptación. Verás cada etapa en el panel «Proceso completo».

- Cada etapa tiene una puerta que comprueba el código: criterios de aceptación cubiertos, pruebas ejecutadas de verdad en la vista previa y sin hallazgos graves. El **agente Corrector** arregla lo que falle, hasta 3 rondas.
- Eliges la **autonomía**: paso a paso, con puntos de control (por defecto) o autónomo. La aceptación final siempre te la pregunta.
- Es más lento y hace más llamadas que un encargo simple (unas 8 a 16, con tope de 40). Con modelos de pago, cuesta más.
- Detalle, puertas y límites: `docs/AGENT_HARNESS.md`. Mide modelos y prompts con `python scripts/bench.py`.
- Solo apps web de HTML, CSS y JavaScript: es lo único que se puede probar en la vista previa.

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

Los modelos de respaldo (*fallbacks*) están activados. Si Claude rechaza una petición por seguridad, la API puede repetirla con un modelo alternativo dentro de la misma llamada. El panel Tutor indica qué modelo respondió. VACORE no guarda tu clave: la toma del entorno, de tu `.env` o del inicio de sesión de `ant`.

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
