---
nombre: python-programa
siempre: sí
roles: arquitecto, constructor, corrector, pulido, probadorpy
---
- Estructura mínima: `main.py` (arranque y entrada/salida), uno o más módulos con la lógica (`juego.py`, `reglas.py`…) y nada de código a nivel de módulo que pida datos o imprima al importar.
- Separa la lógica de la interfaz: funciones puras que reciben datos y devuelven resultados; la parte de `input()`/`print()` vive solo en `main.py` dentro de `if __name__ == "__main__":`.
- Usa solo la biblioteca estándar. Nada de `requests`, `numpy`, `pygame` ni `pip`.
- Sin aleatoriedad que impida probar: si usas `random`, acepta una semilla o un generador como parámetro con valor por defecto.
- Datos del usuario siempre validados: entradas vacías, números negativos o fuera de rango no deben romper el programa; devuelve un error claro.
- Nada de red, procesos externos, `eval`/`exec` ni borrar archivos.
- Si guarda datos, escribe solo en una carpeta propia del programa y nunca fuera de ella.
