# Prueba de extremo a extremo (opcional)

Recorre el estudio en un navegador real como lo haría una persona: crear proyecto, construir, aplicar, ver un error en la vista previa, reparar y explicar una selección. Usa un **modelo simulado** (no consume APIs ni necesita Ollama) y una carpeta temporal de proyectos.

Requiere Node y Playwright con Chromium (`npm i playwright` y `npx playwright install chromium` en una carpeta aparte). Desde la raíz del repositorio:

```bash
python3 scripts/e2e/server.py . 3017 &
node scripts/e2e/run.js e2e-shots 3017
```

Termina con `E2E OK` y deja capturas en `e2e-shots/`. Después, detén el servidor. No prueba la calidad de un modelo real.
