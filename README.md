# VACORE OS · Engineering Studio 0.1.0

Primera versión funcional **local-first** para Windows (también ejecutable con Python en Linux/macOS). No contiene el código de los repositorios VACoder e IDE-Tutor-Agent originales, que no se han proporcionado. Implementa sus funciones esenciales de forma nueva: programación asistida y Tutor en un estudio común. No es todavía la plataforma completa de 60 motores.

## Arranque en Windows

1. Extrae el ZIP en `C:\Users\martin\Desktop\VSC\VACORE-MASTER` (o cualquier carpeta de tu elección). Debe quedar una subcarpeta `VACORE-OS`.
2. Requiere Python 3.11 o posterior. Verifica con `py -3 --version` o `python --version`. Si falta: https://www.python.org/downloads/windows/ .
3. En la carpeta extraída, haz doble clic en `INICIAR-VACORE.bat`, o abre PowerShell y ejecuta:

```powershell
cd "$env:USERPROFILE\Desktop\VSC\VACORE-MASTER\VACORE-OS"
py -3 start.py
```

Abre http://127.0.0.1:3015 si el navegador no abre automáticamente. No requiere Node, npm, Docker, base de datos externa ni paquetes Python adicionales. El puerto puede cambiarse con `py -3 start.py --port 3016`. Detén el servidor con Ctrl+C. No ejecutes dos instancias con la misma base de datos.

## IA local

El editor, historial, memoria y cambios manuales funcionan sin un modelo. Para usar el agente, instala Ollama desde https://ollama.com/download/windows y descarga un modelo adecuado:

```powershell
ollama pull qwen2.5-coder:3b
ollama list
```

Mantén Ollama abierto. VACORE busca modelos en 127.0.0.1:11434; pulsa Detectar modelos. El modelo sugerido puede requerir varios GB y su calidad/velocidad depende del equipo. Para mantener el entorno realmente local, desactiva las funciones cloud en Ollama y usa únicamente modelos descargados. VACORE filtra identificadores cloud conocidos, pero no controla la configuración interna de Ollama.

## Primer flujo

- Registra una carpeta de proyecto existente (usa una copia de prueba primero).
- Abre un archivo; marca sus casillas para incluirlo en contexto (máximo 8 archivos/48 KB). El índice de nombres y las notas son opcionales. No se incluyen cambios del editor sin guardar.
- Elige VACoder, Tutor, Arquitecto, Revisión o Depurador y un modelo local. Describe el objetivo y ejecuta.
- VACoder y Depurador pueden proponer hasta seis archivos nuevos o reemplazar archivos seleccionados. El modelo devuelve texto y un contrato JSON; no ejecuta comandos. Tutor, Arquitecto y Revisión son de solo lectura.
- Revisa cada diff y pulsa Aplicar cambio si es adecuado. Cada archivo se aplica por separado. Revertir restaura su versión anterior si no ha sido editado posteriormente. La comprobación sintáctica de Python y JSON no equivale a pruebas funcionales. Las demás extensiones requieren verificación manual.
- Las ejecuciones, los eventos y notas se guardan en `.vacore/state.sqlite3`. Se conservan versiones previas/posteriores de archivos propuestos. Copia esa carpeta (con la aplicación detenida) si necesitas respaldo. No publiques esa base en Git: puede contener código privado. No contiene claves API por diseño, aunque los archivos seleccionados podrían contenerlas.
- Una ejecución interrumpida se identifica al reiniciar; puedes reintentar como nueva ejecución con el contexto actual. Cancelar descarta el resultado de la llamada al modelo cuando regrese; no garantiza detener la inferencia ni evitar consumo ya generado.

## Proveedor remoto opcional (bloqueado por defecto)

OpenAI Chat Completions con JSON mode es un adaptador opcional; no usa la cuota de ChatGPT Plus. Solo habilítalo si quieres enviar contexto y asumir cargos; no hay límite monetario garantizado. El modelo debe admitir esa interfaz y JSON mode. Configura en una sesión de PowerShell (no guardes claves en el repo):

```powershell
$env:VACORE_ALLOW_REMOTE = '1'
$env:VACORE_ALLOW_PAID = '1'
$env:OPENAI_API_KEY = 'TU_CLAVE_API'
$env:VACORE_OPENAI_MODEL = 'ID_DE_MODELO_COMPATIBLE'
py -3 start.py
```

Se requiere también marcar consentimiento y confirmar por ejecución. Solo una ejecución de IA a la vez, 4096 tokens máximos de salida por llamada. El importe monetario no se calcula. Al cerrar la terminal, las variables de esa sesión dejan de existir.

Documentación de interfaces: https://docs.ollama.com/api/chat y https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create .

## Pruebas

Desde la carpeta del proyecto:

```powershell
py -3 -m unittest discover -s tests -v
```

Los modelos simulados se usan exclusivamente en pruebas de integración, no en la interfaz operativa. Las pruebas no consumen APIs. El acceso a modelos reales requiere que el usuario configure Ollama o autorice la API. No se ha probado en Windows real; el entorno de construcción es Linux.

## Seguridad y limitaciones

Aplicación monousuario, enlazada a loopback, con token de sesión y comprobación de origen/host. Las rutas se validan y se bloquean enlaces, archivos ocultos, tipos binarios y varios nombres sensibles. No garantiza detección de secretos dentro de código normal, ni aislamiento contra otros procesos locales hostiles. No es un sandbox de procesos o una solución multiusuario. No tiene terminal autónoma, ejecución de proyectos, despliegue ni autoaprobación de cambios. Las escrituras son atómicas por archivo, no por todo el conjunto; existe un mecanismo de reconciliación después de interrupciones. No expongas el puerto por proxy o red pública. Usa copias/Git antes de trabajar sobre archivos importantes.

## Continuar con Codex

Abre VACORE-MASTER en VS Code. Coloca copias separadas de VACoder e IDE-Tutor-Agent junto a esta carpeta. Lee `AGENTS.md` y `docs/ROADMAP.md`; comienza por auditoría de solo lectura. No elimines ni muevas repositorios originales. Mantén el núcleo de revisión y aprobación durante la integración.
