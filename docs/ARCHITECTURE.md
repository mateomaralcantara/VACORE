# Arquitectura

## Arquitectura actual (0.4.0, verificada en Linux; el proceso completo se describe en AGENT_HARNESS.md)

```
Navegador (127.0.0.1:3015)
  Estudio: index.html · app.js · style.css      (sin frameworks, sin build)
  ├── Panel Código     árbol, editor, cambios y diff
  ├── Panel Resultado  iframe sandbox ──► /preview/{clave}/{proyecto}/…  (origen opaco, sin red)
  │                    └── postMessage: errores y consola ──► Estudio
  └── Panel Tutor      lección estructurada, niveles, preguntas
        │  HTTP JSON + token de sesión + comprobación de Origin/Host
        ▼
vacore/server.py   ThreadingHTTPServer, enrutamiento manual, cabeceras de seguridad,
        │          vista previa con CSP sin red y sonda de errores inyectada
        ├── vacore/engine.py   Engine: una ejecución a la vez; adaptadores Ollama/OpenAI/Claude y proveedores
        │                      compatibles; modo Automático con respaldo
        │                      Contrato JSON (answer, plan, changes, lesson); errores y selección
        ├── vacore/router.py   Clasifica la tarea (nivel 1 a 3) y ordena los candidatos permitidos (sin red)
        ├── vacore/providers.py  Registro de Groq, Gemini, OpenRouter, Mistral, DeepSeek y Cerebras:
        │                      direcciones fijas, permisos y estado sin claves
        │
        └── vacore/core.py     Workspace: rutas seguras, lectura, árbol, escritura atómica
                               Store: SQLite (projects, runs, events, changes, memory),
                               creación de proyectos nuevos
                               validate(): sintaxis Python y JSON
```

Principios que el código ya respeta:

- **Loopback únicamente.** El servidor escucha en `127.0.0.1`.
- **Sin ejecución de procesos.** No hay `subprocess` ni terminal.
- **Aprobación previa.** Todo cambio pasa por `stage` antes de tocar disco.
- **Pago bloqueado por defecto.** Los adaptadores remotos (OpenAI y Claude) exigen dos variables de entorno, credenciales y consentimiento por ejecución.
- **Código generado aislado.** La vista previa corre con origen opaco y sin red; no puede usar el token ni la API.

## Arquitectura objetivo

El objetivo de la especificación 2.0 se organiza en módulos. La columna "Estado" refleja el código actual, no la intención.

| Módulo (sección 20) | Responsabilidad | Estado | Dónde vive hoy |
|---|---|---|---|
| IDE Core | Editor, pestañas, árbol, diff | Parcial | `web/`, `Workspace` |
| Agent Runtime | Ejecución de agentes, eventos, cancelación | Parcial | `Engine` |
| Agent Registry | Catálogo de agentes con permisos y presupuesto | No implementado | Solo `MODES` y `SKILLS` |
| Model Gateway | Adaptadores de proveedores | Parcial | `generate()` en `engine.py` y `providers.py` |
| Intelligent Router | Selección automática de modelo | No implementado | — |
| Context Engine | Selección de contexto y compresión | Parcial | Límite de 8 archivos y 48 KB |
| Memory Engine | Notas por proyecto | Parcial | `memory` en SQLite |
| Repository Intelligence | Índices, símbolos, dependencias | No implementado | — |
| Tutor Engine | Explicaciones y ejercicios | No implementado | Solo modo `tutor` |
| Learning Engine | Lecciones desde código real | No implementado | Ver `LEARNING_ENGINE.md` |
| Knowledge Graph | Dominio por concepto | No implementado | — |
| Assessment Engine | Evaluación con pruebas | No implementado | — |
| Academy | Cursos y certificados internos | No implementado | — |
| Interactive Labs | Entornos aislados de práctica | No implementado | — |
| Visual Builder | Generación visual | No implementado | — |
| Terminal Manager | Terminal y procesos | No implementado | — |
| Sandbox Manager | Ejecución aislada | No implementado | — |
| Git Manager | Estado, ramas, worktrees | No implementado | — |
| MCP Manager | Servidores MCP | No implementado | — |
| Plugin Manager | Extensiones | No implementado | — |
| Testing Center | Ejecución y resultados de pruebas | No implementado | — |
| Security Center | Políticas y auditoría | Parcial | `core.py` (rutas), `SECURITY.md` |
| Deployment Center | Despliegue autorizado | No implementado | — |
| Project Manager | Proyectos | Parcial | `projects` |
| Cost Center | Presupuestos y consumo | Parcial | Tokens en `runs.request` y `runs.result` |
| Observability Center | Logs, métricas, trazas | No implementado | Registro silenciado a propósito |
| Research Center | Documentación y alternativas | No implementado | — |
| Local Connector | Conector a estaciones | No implementado | — |
| Notification Center | Alertas | No implementado | — |
| Administration Center | Usuarios, roles, configuración | No implementado | — |

## Decisión de arquitectura pendiente

El repositorio hermano **VACoder** (`mateomaralcantara/VACoder`, Next.js y TypeScript) ya tiene componentes de IDE, de reparación, de runtime en la nube y de tutor. Antes de añadir módulos a VACORE conviene decidir si:

1. VACORE se mantiene como núcleo local y se integra con VACoder para la parte de nube.
2. Se toma VACoder como base y se incorpora el modo local.
3. Se mantiene VACORE como proyecto independiente.

Esta decisión depende de la licencia de VACoder, que aún no tiene archivo `LICENSE`. Hasta resolverla no se copiará código de ese repositorio.
