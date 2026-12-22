# Proceso completo: agentes, prompts y habilidades (0.4.0)

El modo **Proceso completo (calidad)** lleva un proyecto por nueve etapas. El flujo es código determinista (`vacore/pipeline.py`);
los modelos deciden solo dentro de cada etapa y siempre contestan en un formato JSON fijo. Cada etapa tiene una **puerta que comprueba el código**, no el modelo.

## Etapas y puertas

| Etapa | Agente | Qué produce | Puerta (la comprueba VACORE) |
|---|---|---|---|
| 1. Especificación | Producto | Resumen, funciones, supuestos, preguntas y 2 a 12 criterios de aceptación (`C1…`) | Al menos 2 criterios. Los ids los renumera VACORE. Tú apruebas (autonomía «puntos» y «paso a paso») |
| 2. Arquitectura | Arquitecto | Archivos, hasta 6 pasos con sus archivos y los criterios que cubre cada uno | Rutas permitidas, `index.html` presente y **todos los criterios cubiertos por algún paso**. Si no, se le devuelve el motivo exacto |
| 3. Construcción | Constructor | Un paso por llamada, archivos completos | Solo puede reemplazar archivos que recibió; máximo 6 por respuesta; el cambio pasa por el mismo diff, validación y registro que siempre |
| 4. Verificación | Probador + navegador | Pruebas declarativas por criterio, ejecutadas en la vista previa real, más errores de consola y comprobación estática | Cada criterio queda **pasa / falla / revisar tú**, con evidencia. Un criterio sin prueba nunca se marca como pasado |
| 5. Revisión | Revisor | Hallazgos con severidad (alta, media, baja) | Sin hallazgos altos ni medios. Prefiere **otro proveedor** que el Constructor |
| 6. Corrección | **Corrector** | Arreglos mínimos de lo medido (pruebas fallidas, consola, estático, revisión) | Vuelve a verificar. Hasta 3 rondas; en la 2.ª sube de nivel y de prioridad a Calidad |
| 7. Pulido | Pulido | Móvil, estados vacíos, accesibilidad, ortografía y redacción en español | Se verifica de nuevo; **si rompe algo se revierte solo** |
| 8. Documentación | Docs y Tutor | `README.md` y la lección del panel Tutor | Solo puede tocar `README.md` |
| 9. Aceptación | — | Informe: criterios con evidencia, hallazgos abiertos, llamadas, modelos, verificación usada | Siempre te lo pregunta a ti |

El **Corrector** es el agente que cierra el ciclo: recibe fallos medidos con un id (`F1…`), corrige la causa y no el síntoma, ve el historial de sus intentos para no repetirse,
y si no cambia nada porque cree que la prueba estaba mal, VACORE regenera las pruebas una vez. Si agota las rondas se detiene y te deja elegir: 2 rondas más, o seguir con los fallos anotados.

## Pruebas en el navegador

El Probador no escribe código: escribe **pasos de una lista cerrada** (`click`, `type`, `expect_text`, `expect_value`, `expect_exists`, `expect_count`, `wait`).
VACORE descarta una prueba entera si algún paso no es válido, para que no pase por una razón equivocada. El estudio carga cada prueba en una copia limpia de la vista previa,
la ejecuta con un ejecutor fijo dentro del iframe aislado y devuelve el resultado. Si cierras la pestaña, el proceso espera y retoma al volver.
Con `verify: static` (o «Verificar sin navegador») solo hay comprobación estática y los criterios quedan como «revisar tú».

## Autonomía y control

| Nivel | Se detiene a preguntarte en |
|---|---|
| Paso a paso | especificación, plan, cada paso de construcción, cada corrección, revisión, pulido y aceptación |
| Con puntos de control (por defecto) | especificación, plan y aceptación |
| Autónomo | solo aceptación |

Aplicar cambios: en «paso a paso» los cambios esperan a que los apruebes; en los otros niveles el proceso los aplica en la carpeta del proyecto. En todos los casos quedan con su registro antes/después y se revierten desde el panel Cambios.
**Presupuesto:** 40 llamadas a modelos por proceso (ajustable, máximo 150); al llegar se pausa y te deja darle 10 más. Un proyecto solo puede tener un proceso activo.
**Reinicio:** el estado se guarda tras cada paso; tras reiniciar VACORE el proceso queda en pausa y se retoma con «Continuar».

## Enrutamiento por rol

Cada rol pide un nivel mínimo al enrutador (`ROLE_TIER`): Arquitecto y Revisor 3; Producto, Constructor, Probador, Corrector y Pulido 2; Docs 1. El Corrector sube a 3 desde la 2.ª ronda.
Con un proveedor fijo se usa ese. Con Automático se aplican la lista permitida, la autorización, la prioridad y el respaldo de siempre; si ningún modelo alcanza el nivel, se usa el mejor y el registro lo avisa.

## Prompts y habilidades

- Los prompts son archivos: `vacore/prompts/<rol>.md`, con una etiqueta `[ROL:nombre]`. El prompt final es: reglas base, rol, habilidades que aplican, y el material (siempre marcado como no confiable).
- Las habilidades son `vacore/skills/*.md` con cabecera (`nombre`, `cuando`, `roles`, `siempre`). **Solo son texto**: nunca ejecutan nada. Las elige el orquestador por rol y palabras del proyecto, no el modelo. Máximo 9 KB por prompt.
- Incluidas: `web-vanilla`, `accesibilidad`, `responsive`, `seguridad-basica`, `formularios-y-validacion`, `juego-canvas`, `visualizacion-de-datos`, `pruebas-de-humo`, `leccion-tutor`.
- Propias: pon archivos `.md` con el mismo formato en la carpeta que indiques con `VACORE_SKILLS_DIR` (hasta 20, 40 KB cada uno, sin enlaces simbólicos). Se ven en Configuración → Agentes y habilidades.

## Medir en vez de suponer

`python scripts/bench.py --provider ollama --model qwen2.5-coder:3b` pasa cinco proyectos de referencia por el proceso (verificación estática, aprobación automática) y muestra etapas alcanzadas, llamadas, rondas del Corrector, tokens, tiempo y fallos estáticos finales.
Sirve para comparar modelos y cambios de prompts con datos. No prueba que las apps funcionen: eso lo hace la verificación en el navegador.

## Qué está verificado y qué no

- Verificado: 21 pruebas del orquestador con un modelo simulado (flujo completo, puertas, Corrector, presupuesto, pulido revertido, reinicio, API) y un recorrido en Chromium real donde las pruebas fallan por un error de lógica verdadero, el Corrector lo arregla, vuelven a pasar y se emite el informe.
- **No verificado:** ningún modelo real ha ejecutado el proceso. La calidad de los prompts, los niveles por rol y los límites son suposiciones iniciales; el banco existe para ajustarlos.
- **Fuera de alcance por ahora:** solo apps web de HTML, CSS y JavaScript (lo único que puede probarse en la vista previa). Backends y Python necesitan un sandbox de ejecución, y Claude Code y Codex necesitarían una copia aislada del proyecto: no están implementados.


## Presupuesto de lectura de archivos (corregido tras la primera prueba con un modelo real)

Primera ejecución con un modelo real: un `app.js` de más de 40 KB quedaba fuera de lo que leían el Probador, el Revisor y el Corrector, y la comprobación estática afirmaba que «app.js no existe». El Corrector gastó sus tres rondas sin poder ver ni reemplazar el archivo.

Ahora:
- Las comprobaciones locales (estáticas) leen **todos** los archivos (hasta 600 KB): no cuestan llamadas.
- Los agentes leen hasta 110 KB y, si algún archivo no cabe, reciben `archivos_no_incluidos_por_tamaño` en lugar de que se descarte en silencio.
- Los prompts de construcción piden archivos de menos de 50 KB (divide el JavaScript en varios).

## Protección contra regresiones del Corrector (segunda prueba con un modelo real)

Con el código ya visible, una ronda del Corrector reescribió `app.js` y cambió textos y datos de ejemplo. Las pruebas del Probador comparaban palabras exactas que el criterio no fijaba («entre -90 dBm y -30 dBm», «Sala Principal»), así que criterios que antes pasaban (C5, C6) empezaron a fallar: se «dañaron» por una corrección.

Ahora:
- **Reversión automática.** Si una ronda deja fallar un criterio que antes pasaba y el total de criterios fallidos no mejora, se revierten sus cambios, se conservan las mediciones anteriores y la siguiente ronda recibe «[REVERTIDA: … No repitas este enfoque]». Si mejora en neto pero rompe algo, se conserva y ese fallo llega marcado como `regresion`.
- **Pruebas menos frágiles.** El Probador tiene un paso nuevo, `expect_nonempty` (el elemento muestra algo), y reglas explícitas: no fijar textos que el criterio no fija, no depender de datos de ejemplo precargados y crear sus propios datos por la interfaz.
- **Botón «Regenerar las pruebas»** cuando el Corrector queda atascado: crea pruebas nuevas desde el código actual y da dos rondas más.
- **El Corrector** tiene la instrucción de no cambiar textos, datos ni ids que funcionan solo porque una prueba espera otras palabras: eso es un error de la prueba.

## Calidad de las pruebas (tercera ronda de mejoras)

La mayoría de los fallos vistos con un modelo real eran de las **pruebas**, no de la app. Dos defensas deterministas:
- **Selectores inexistentes.** Una prueba que usa un `#id` o `.clase` que no aparece en ningún archivo del proyecto se descarta antes de ejecutarla (el registro lo anota). Solo puede fallar por una razón equivocada.
- **Mismas pruebas, mismo fallo.** Si tras una ronda del Corrector que sí cambió código vuelven exactamente los mismos fallos, VACORE sospecha de las pruebas: las regenera (máximo 2 veces) pasando al Probador `pruebas_sospechosas`, sin gastar otra llamada del Corrector.


## Práctica del tutor (rol «ejercicios»)

Pestaña **Práctica**: el modelo redacta preguntas de opción múltiple sobre el código real del proyecto; el código decide lo demás.
- Validación: 3-4 opciones distintas, una correcta, y el fragmento de código citado debe existir en los archivos del proyecto (comparado sin espacios). Una pregunta sobre código inventado se descarta; con menos de 3 válidas la generación falla y no se guarda nada.
- El orden de las opciones lo baraja el código, así que un modelo que siempre pone la correcta primero no se explota.
- La respuesta correcta y la explicación no salen del servidor hasta que el alumno contesta, y cada pregunta se responde una vez.
- Progreso por concepto (intentos, aciertos, racha). Repaso espaciado: tras 0, 1, 2, 3 y 4+ aciertos seguidos el concepto vuelve a tocar en 0, 1, 3, 7 y 14 días; un fallo lo deja para ya. Los conceptos pendientes se piden primero y los dominados no se repiten.
- API: `GET/POST /api/projects/<id>/practice`, `GET /api/practice/<id>`, `POST /api/practice/<id>/answer`.

## Academia: ruta, examen y constancia

- **Ruta de aprendizaje** (`GET /api/projects/<id>/course`): los conceptos de las lecciones del Tutor más los practicados, cada uno «sin empezar», «en progreso» o «dominado» (3 intentos o más y 80 % de dominio).
- **Examen** (`kind: "exam"`, 10 preguntas del mismo rol «ejercicios»): hasta terminar no sale ni la respuesta ni la explicación; se pueden cambiar respuestas; `POST /api/practice/<id>/finish` exige todas contestadas, suma al progreso una sola vez y aprueba con 70 % o más.
- **Constancia interna** (`GET /api/practice/<id>/certificate?name=`): solo para un examen aprobado; lleva nombre, proyecto, nota, fecha y un código `VACORE-<12 hex>`. Dice expresamente que no es un título ni tiene validez oficial. Se muestra en la propia página y se imprime o guarda como PDF desde el navegador.

## Tipos de proyecto: web, Python y Node.js (`vacore/kinds.py`)

El campo «Tipo de proyecto» elige la pila. Cada tipo ejecutable (`RUNTIMES`) aporta: reglas de prompt, una habilidad, un Probador propio, análisis estático, validación de pruebas y un ejecutor. Un tipo nuevo es una entrada en `kinds.py` más sus reglas, habilidad y probador.

- **«Que VACORE lo decida»** llama primero al **Arquitecto de solución** (rol `solucion`): elige web, Python o Node.js con razones, alternativas descartadas, estructura prevista y límites. Esa decisión se muestra en el punto de control de la especificación y viaja en `spec.decision`. Si lo pedido no se puede verificar (móvil nativo, base de datos, servidor, paquetes externos), elige lo más cercano y lo dice en «Límites».
- **Node.js** (`vacore/noderun.py`, `noderunner.js`): `main.js` + módulos CommonJS, solo módulos integrados, pruebas con `node:test` en `tests/<nombre>.test.js` cuyo nombre empieza por el id del criterio (`test('C1 …')`). Mismas puertas, copia temporal, tiempo máximo y autorización que Python.
- La autorización de ejecutar código es obligatoria para todo lo que no sea web, también con «Que VACORE lo decida».

### Programas de Python

En el proceso completo, «Tipo de proyecto → Programa de Python» cambia la pila y la verificación:
- **Roles y habilidades:** las mismas etapas, con reglas de Python (`main.py` en la raíz, solo biblioteca estándar, lógica en módulos importables) y la habilidad `python-programa` en lugar de las web. El plan debe incluir `main.py`.
- **Probador de Python** (`probadorpy`): escribe archivos `tests/test_<nombre>.py` con `unittest`; cada método se llama `test_C<n>_<descripción>` para atar la prueba a su criterio. Las pruebas no se guardan en tu proyecto.
- **Puertas de código:** una prueba solo puede importar la biblioteca estándar «inofensiva» y módulos del proyecto (nada de `os`, `open()`, `subprocess`, red); si importa un módulo o un nombre que no existe en el código, se descarta antes de ejecutarla.
- **Análisis estático:** sintaxis, módulos peligrosos (`subprocess`, `socket`, `shutil`, `urllib`…), `eval`/`exec`, borrado de archivos y paquetes que no sean de la biblioteca estándar. Si hay hallazgos graves **no se ejecuta nada**: primero los corrige el Corrector.
- **Ejecución real** (`vacore/pyrun.py`, `pyrunner.py`): en una copia temporal, con el entorno limpio (sin claves de VACORE), 60 s máximo y salida limitada. Cada resultado se asigna a su criterio; lo demás (errores de importación, bucles infinitos) llega al Corrector como fallo.
- **Qué NO es:** no es una caja aislada. El código se ejecuta con tus permisos y no se bloquea la red a nivel del sistema; la barrera es el análisis previo, la copia y tu autorización (casilla obligatoria). Para programas con servidores, bases de datos o paquetes externos todavía no hay soporte.
- Las regresiones, la reversión automática del Corrector, el presupuesto y el resto de las puertas funcionan igual que en el tipo web.

