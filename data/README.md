# Datos del proyecto

Esta carpeta contiene exclusivamente datos sintéticos, ejemplos
versionables y definiciones para evaluar el sistema.

No deben guardarse datos pertenecientes a pacientes reales.

## Directorios

### synthetic/

Contiene sesiones completamente ficticias utilizadas durante el
desarrollo.

- `dataset.example.jsonl`: conjunto de pacientes y sesiones ficticias.

### knowledge/

Contiene el inventario de documentos que el sistema RAG podría utilizar.
La ingesta debe respetar `allowed_for_indexing`; los documentos externos
con permisos pendientes deben permanecer deshabilitados.

- `manifest.example.yaml`: descripción de las fuentes de conocimiento.
- `knowledge/synthetic_studies/`: documentos ficticios originales para
  probar búsqueda y citas; no son evidencia ni orientación clínica.

Los documentos originales pueden almacenarse fuera del repositorio
si sus licencias no permiten su distribución.

### evaluation/

Contiene casos de evaluación con resultados esperados.

- `golden_dataset.example.jsonl`: preguntas, documentos esperados
  y criterios para evaluar el sistema.

### runtime/

Contiene archivos generados al ejecutar la aplicación.

Esta carpeta está ignorada por Git.

## Reglas

1. No incluir datos clínicos reales.
2. No incluir nombres, teléfonos, correos o direcciones reales.
3. No subir bases de datos locales.
4. No subir documentos protegidos sin autorización.
5. Revisar manualmente cualquier dataset antes de hacer commit.