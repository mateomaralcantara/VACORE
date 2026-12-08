# Instrucciones para Codex y colaboradores

- Lee README y docs/ROADMAP.md. Este repositorio es una base funcional nueva, no una fusión verificada.
- Trabaja con copias de VACoder e IDE-Tutor-Agent. Audita sus contratos, licencias, pruebas y dependencias antes de migrar. No modifiques originales. Genera `docs/AUDIT.md` y una matriz de paridad con evidencia de cada función.
- Conserva las pruebas existentes y ejecuta `python -m unittest discover -s tests -v` y `node --check web/app.js` tras modificar el código pertinente.
- Nunca habilites APIs pagas ni envíes código externo sin autorización explícita. No leas secretos. No desactives controles de rutas, hashes, aprobación o reversión.
- Integra capacidades de forma incremental: editor/Tutor, motor de programación, adaptadores, verificación, orquestación durable, fábricas. No simules resultados de producción ni declares funcionalidades no probadas.
- Registra cambios, pruebas y bloqueos en docs/ROADMAP.md. Mantén instalación local reproducible y una sola aplicación. No introduzcas microservicios sin necesidad demostrada.
