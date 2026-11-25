# Arquitectura del workspace

## Objetivo

El workspace organiza experimentos de AI Engineering como una aplicación Python
pequeña y reproducible. Cada componente debe separar claramente código fuente,
configuración, datos sintéticos, pruebas y documentación.

## Estado actual

```text
src/copiloto_clinico_ia/
  __init__.py  Punto de entrada del paquete
  settings.py  Configuración del proyecto

tests/         Pruebas automatizadas
docs/          Arquitectura y decisiones de arquitectura
data/          Datos sintéticos locales y artefactos didácticos
```

El entorno usa Python 3.14 y uv como gestor de Python, dependencias y entorno virtual.

## Flujo operativo

1. Preparar o generar únicamente datos sintéticos.
2. Ejecutar el código desde el entorno administrado por uv.
3. Añadir pruebas para el comportamiento nuevo o corregido.
4. Ejecutar pytest, Ruff y mypy.
5. Revisar manualmente resultados, límites y posibles datos sensibles.
6. Registrar decisiones relevantes mediante ADR.

## Límites arquitectónicos

- El código no debe asumir datos clínicos reales ni acceso a sistemas asistenciales.
- Los datos locales no deben incluir información identificable o confidencial.
- Las decisiones reversibles deben quedar documentadas si afectan al diseño.
- Ningún resultado generado por IA debe considerarse válido sin revisión humana.
