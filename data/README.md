# Datos del proyecto

Esta carpeta contiene exclusivamente datos sintéticos, ejemplos
versionables y definiciones para evaluar el sistema.

No deben guardarse datos pertenecientes a pacientes reales.

## Directorios

### synthetic/

Contiene sesiones completamente ficticias utilizadas durante el
desarrollo.

- `dataset.example.jsonl`: conjunto de pacientes y sesiones ficticias.
- `manifest.json`: manifiesto del dataset con `dataset_version`, `change_note`,
  `synthetic: true` y la lista de `files`. Cada cambio del dataset debe
  actualizar la versión o la nota de cambio.

Regla de identificadores: `session_id` debe usar el formato
`<tenant_id>:<identificador_opaco>`, por ejemplo
`TEN-DEMO-01:SES-PAC001-001`. El prefijo debe coincidir con `tenant_id`; el
identificador opaco no puede contener `:`.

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

## Revisión humana antes de release

Antes de publicar o etiquetar una versión, comprobar manualmente:

- [ ] Origen sintético declarado en el manifiesto y en la documentación.
- [ ] Sin PII: correos, teléfonos, DNI ni NIE en textos ni topics.
- [ ] Contrato canónico de 10 campos por sesión.
- [ ] `session_id` únicos con formato `<tenant_id>:<identificador_opaco>` y
  fechas ISO `YYYY-MM-DD`.
- [ ] Manifiesto con `dataset_version` y `change_note`.
- [ ] Revisión manual del diff del dataset y del golden antes de release.

## Reglas

1. No incluir datos clínicos reales.
2. No incluir nombres, teléfonos, correos o direcciones reales.
3. No subir bases de datos locales.
4. No subir documentos protegidos sin autorización.
5. Revisar manualmente cualquier dataset antes de hacer commit.