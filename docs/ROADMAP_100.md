# Camino a 100 puntos

Los puntos de `FEATURE_MATRIX.md` (sección 9) se asignan solo a lo verificado. Hoy: **37 de 100**. Faltan 63; este es el orden que propongo, por puntos ganados por esfuerzo y por riesgo.

| Área | Hoy / Máx | Qué suma puntos | Prioridad |
|---|---|---|---|
| Rendimiento y estabilidad | 2 / 5 | CI en cada push (listo), medición de tiempos por etapa, banco con modelos reales | 1 |
| Control de costos | 4 / 5 | Precios por modelo configurables por el usuario y tope en dinero | 1 |
| Tutor inteligente | 7 / 15 | Hecho: ejercicios de opción múltiple con el código real, corrección por código, progreso y repaso. Falta: ejercicios de escribir/arreglar código con prueba automática, pistas, modelo del alumno | 2 |
| Academia y evaluación | 3 / 10 | Hecho: ruta de aprendizaje, examen, constancia interna. Falta: cursos de autor, preguntas de escribir código, verificación con modelos reales | 2 |
| Ingeniería autónoma | 5 / 15 | Fase E: backend y Python en sandbox, Probador de APIs, más tipos de proyecto | 3 |
| Arquitectura multiagente | 3 / 10 | Pasos en paralelo, memoria por agente, medición de calidad por rol | 3 |
| IDE y experiencia | 4 / 10 | Editor con resaltado, terminal aislada, Git por proyecto | 4 |
| Integraciones | 0 / 5 | Git y GitHub, despliegue, MCP | 4 |
| IA multimodelo | 5 / 10 | Probar cada proveedor con clave real, comparar modelos con datos | 2 |
| Seguridad | 6 / 10 | Escaneo de secretos por contenido, prompt injection, auditoría | 3 |
| Operación local y cloud | 1 / 5 | Conector local con cola; hoy es solo local y monousuario | 5 |

Reglas para no inflar la cuenta:
- Un punto solo cuenta si hay prueba automática y, para lo que toca un modelo, al menos una corrida real registrada.
- Lo que depende de modelos se valida con `scripts/bench.py` y corridas reales, no con el modelo simulado.
- No se publica el servidor en Internet: lo multiusuario no entra hasta que haya autenticación real.

## Inventario de proyectos (0.4.x)

Pestaña **Inventario**: recorre una carpeta (hasta 2 niveles), detecta proyectos por sus archivos marcadores y aconseja **Conservar / Revisar / Archivar** según fecha de la última modificación, cantidad de código, pruebas y copias (mismo nombre con sufijos como `-copy` o `-master`, o mismo repositorio remoto). No usa modelos ni gasta créditos, solo lee nombres, tamaños y fechas, y no borra ni mueve nada. Desde allí se abre cualquier proyecto en VACORE con un clic.

## VS Code y agentes externos (0.4.x)

- **Extensión de VS Code** (`vscode-extension/`): arranca el servidor con `--embed`, añade la carpeta abierta como proyecto y muestra el Studio en un panel del editor. Sin compilación; se empaqueta con `vsce`. Incluye «Explicar con el Tutor» (clic derecho en el editor). Pendiente: probarla en un VS Code real y un cliente propio en lugar del iframe.
- **Agentes externos** (pestaña Agentes, `vacore/extagents.py`): Claude Code, Codex CLI, Gemini CLI, Aider y OpenCode como motor, con la sesión del propio usuario (sin gastar las claves de VACORE). Trabajan en una copia temporal y sus cambios llegan como cambios pendientes de revisión. VACORE aporta lo que ellos no tienen: copia segura, revisión, proceso con pruebas, Corrector y Academia. Pendiente: verificar los parámetros de Codex, Gemini, Aider y OpenCode con cada programa instalado; usarlos dentro del proceso completo (como Constructor y Corrector).

## Explorador de carpetas (0.4.x)

«Abrir carpeta existente» y el Inventario tienen un botón **Examinar…**: se navega por las carpetas del equipo (solo nombres de carpetas, nunca archivos ni su contenido; las que parecen proyectos salen marcadas) y se rellena la ruta. Los navegadores no entregan rutas reales de carpetas, por eso la lista la da el servidor local; no se copia nada: el proyecto sigue donde está.

## Consultar todo el proyecto (0.4.x)

Casilla **Consultar todo el proyecto** (activa por defecto) en el Estudio. Un modelo solo ve unos 48 KB por consulta, así que VACORE lo resuelve con código (`vacore/codemap.py`, sin modelos y sin costo):
1. **Mapa** de todos los archivos: clases, funciones, importaciones, títulos, scripts. Se envía siempre (hasta 14 KB, recortando detalle si hace falta).
2. **Búsqueda** de los archivos y fragmentos más relacionados con la pregunta (por nombre, contenido y raíz de las palabras); los grandes se envían solo en la parte relevante, marcados como parciales.
3. **Claves**: un archivo que parezca contener claves o contraseñas nunca entra en el mapa ni en la búsqueda, y para modelos en la nube se rechaza aunque lo marques a mano.
4. En los modos que editan (Ingeniería, Diagnóstico) solo se envían archivos completos, para que ningún archivo recortado pueda reescribirse y perder contenido.

Límites: la búsqueda es léxica (no semántica), así que una pregunta con palabras muy distintas a las del código puede no encontrar el archivo; el mapa lo compensa porque el modelo ve todos los nombres y puede decir qué archivo falta abrir.
