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
