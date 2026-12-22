# VACORE para VS Code

Lleva VACORE Studio (proceso completo con pruebas en el navegador, Corrector, Tutor, Práctica y Academia) dentro del editor, sobre la carpeta que tengas abierta.

## Instalar (una vez)

1. En una terminal, dentro de la carpeta `vscode-extension` de VACORE:
   ```
   npx @vscode/vsce package --allow-missing-repository --skip-license
   ```
   Genera `vacore-vscode-0.2.0.vsix`.
2. En VS Code: **Extensiones** → menú `…` → **Instalar desde VSIX…** y eliges ese archivo.
3. Abre la carpeta de tu proyecto en VS Code y ejecuta **VACORE: Abrir Studio** (`Ctrl+Shift+P`) o pulsa **VACORE** en la barra de estado.

La primera vez te pide la carpeta donde está `start.py`. También puedes fijarla en Ajustes → VACORE → *Repo Path*.

Para probar sin instalar: abre la carpeta `vscode-extension` en VS Code y pulsa `F5`.

## Qué hace

- Arranca el servidor de VACORE (`start.py --embed --no-browser`) si no está ya corriendo y lo muestra en un panel del editor.
- Añade como proyecto la carpeta que tienes abierta.
- **Explicar con el Tutor** (clic derecho en el editor, o `Ctrl+Shift+P` → «VACORE: Explicar con el Tutor»): manda al Tutor del Studio el código seleccionado, o el archivo entero si no hay selección. Máximo 8000 caracteres y el archivo debe estar guardado. El Studio solo acepta ese mensaje cuando viene del panel de VS Code.
- **VACORE: Abrir en el navegador** y **VACORE: Detener el servidor**.
- Si ya tienes un servidor VACORE en el mismo puerto (por ejemplo el que arrancaste a mano con `--data`), lo reutiliza.

Para conservar tus proyectos antiguos, pon en Ajustes → VACORE → *Data Path* la ruta de tu `state.sqlite3` anterior.

## Seguridad

`--embed` solo permite que el panel de VS Code (`vscode-webview:`) muestre el Studio; cualquier otra página sigue sin poder incrustarlo. El resto de protecciones (token de sesión, comprobación de origen y de host, vista previa aislada) no cambian. El servidor sigue escuchando solo en `127.0.0.1`.

## Estado

La lógica de la extensión (token, Python, argumentos, página del panel) y las cabeceras del servidor están probadas con pruebas automáticas. Que el panel se vea dentro de un VS Code real no se ha podido comprobar desde el entorno donde se desarrolló: si algo no carga, abre el panel **Salida → VACORE** y cuéntalo.
