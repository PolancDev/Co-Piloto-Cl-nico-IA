# ADR 0005: Escritura endurecida de `patient_memory`

- **Estado:** Implementado.
- **Alcance:** contrato de escritura de memoria vectorial y adaptador Chroma.
- **Relacionado:** ADR 0002, ADR 0003 y ADR 0004.

## Contexto

La Fase 3 ya dispone de esquema SQL longitudinal, repositorios, `UnitOfWork` y
aislamiento de lectura de `patient_memory`. Sin embargo, la escritura seguía
expuesta por el puerto genérico `VectorStoreWriter.upsert(collection, records)`,
que permitía escribir en `patient_memory` con metadatos arbitrarios y sin exigir
`tenant_id`, `patient_id` ni `session_id`.

Ese hueco impedía construir con seguridad el futuro caso de uso de persistencia
con aprobación humana. SQL es el registro oficial; ChromaDB es memoria derivada.
La escritura de memoria debe quedar reservada al flujo autorizado y no debe poder
ejecutarse desde la ingesta documental ni desde agentes.

## Decisiones

1. **Separación de puertos.** El puerto documental es
   `VectorStoreWriter.upsert(records)`: no acepta colección y escribe siempre en
   `knowledge_base`, de modo que `patient_memory` no es direccionable desde él ni
   por tipo ni en runtime. La memoria del paciente se escribe mediante
   `PatientMemoryWriter.upsert_patient_memory(*, scope, records)`. El nombre
   específico evita colisiones con el `upsert` documental y hace explícito el
   destino.
2. **Contrato tipado sin metadatos libres.** El llamador entrega un
   `PatientMemoryScope` y una secuencia de `PatientMemoryWriteRecord`. El
   adaptador construye los metadatos exclusivamente desde esos datos. No se
   acepta un `Mapping` de metadatos aportado por el llamador.
3. **Ámbito y procedencia.** `PatientMemoryScope` exige `tenant_id`,
   `patient_id`, `session_id`, `soap_report_id` y `soap_report_version >= 1`.
   El ámbito identifica el destino y la procedencia; no autentica ni autoriza por
   sí mismo.
4. **Metadatos permitidos.** Cada registro escrito contiene exactamente:
   `tenant_id`, `patient_id`, `session_id`, `soap_report_id`,
   `soap_report_version` y `chunk_index`. Se prohíben los campos de procedencia
   documental (`source_id`, `source_version`, `title`, `section`, `page`) y
   cualquier clave adicional.
5. **Sin autocreación.** La escritura de `patient_memory` usa
   `get_collection` y falla si la colección física no existe. Su creación es una
   operación explícita. `knowledge_base` conserva `get_or_create_collection`.
6. **Colisión de identificadores.** Un `record_id` existente solo se admite como
   reintento idempotente si coinciden el ámbito, la procedencia y el
   `chunk_index`. Si pertenece a otro tenant, paciente, sesión, informe o versión,
   si cambia su `chunk_index`, o si sus metadatos están incompletos o contienen
   claves no permitidas, se lanza `PatientMemoryScopeConflictError` y no se
   escribe nada. No se comparan texto ni embedding.
7. **Errores visibles y reintento controlado.** El adaptador no reintenta ni
   convierte fallos en éxito. No se asume atomicidad transaccional entre la
   comprobación previa y el `upsert` del cliente Python persistente. La
   idempotencia por IDs estables permite que el futuro caso de uso reintente y
   registre auditoría de fallos parciales.
8. **Autorización fuera del adaptador.** El adaptador valida estructura y
   ámbito, pero no consulta SQL ni demuestra que el informe esté aprobado. El
   caso de uso deberá comprobar pertenencia del profesional, asignación del
   paciente, ámbito de la sesión, existencia de un informe SOAP aprobado y
   registrar el evento de auditoría antes de invocar el puerto.

## Contrato

### `PatientMemoryScope`

| Campo | Tipo | Regla |
| --- | --- | --- |
| `tenant_id` | `str` | No vacío ni solo espacios |
| `patient_id` | `str` | No vacío ni solo espacios |
| `session_id` | `str` | No vacío ni solo espacios; su prefijo no acredita autorización |
| `soap_report_id` | `str` | No vacío ni solo espacios |
| `soap_report_version` | `int` | `>= 1`, sin `bool` |

### `PatientMemoryWriteRecord`

| Campo | Tipo | Regla |
| --- | --- | --- |
| `record_id` | `str` | No vacío; único dentro del lote; estable para reintentos |
| `text` | `str` | No vacío ni solo espacios |
| `embedding` | `tuple[float, ...]` | No vacío, valores finitos, sin `bool`; misma dimensión en el lote |
| `chunk_index` | `int` | `>= 0`, sin `bool`; único dentro del lote |

### Flujo de escritura

1. Revalidar ámbito y registros antes de tocar el cliente.
2. Si el lote está vacío, terminar sin acceder a la colección.
3. Validar IDs únicos, `chunk_index` únicos, embeddings finitos y dimensión
   homogénea.
4. Obtener la colección existente de `patient_memory`.
5. Consultar los IDs existentes mediante
   `collection.get(ids=..., include=["metadatas"])`.
6. Rechazar cualquier colisión de ámbito, procedencia o `chunk_index`, y
   cualquier metadato incompleto o no permitido.
7. Construir los metadatos autorizados y ejecutar un único `upsert`.
8. Propagar cualquier error del backend sin reintento automático.

## Consecuencias

- La ingesta documental y cualquier código que solo reciba `VectorStoreWriter`
  no pueden escribir memoria del paciente.
- El contrato impide introducir procedencia de `knowledge_base` o metadatos
  libres en la memoria longitudinal.
- Un error de configuración del nombre físico de la colección falla de forma
  visible en lugar de crear una colección vacía.
- La comprobación previa de IDs reduce el riesgo de sobrescritura entre ámbitos,
  pero no elimina la ventana de concurrencia. La mitigación es el uso de IDs
  deterministas, la escritura idempotente y el tratamiento explícito de fallos
  por el caso de uso.
- La inmutabilidad estricta del contenido no se garantiza comparando texto o
  embedding; si se requiere, deberá añadirse una huella determinista en los
  metadatos.

## Criterio de aceptación

- El writer documental no acepta colección y solo puede escribir en
  `knowledge_base`; la ingesta rechaza en su constructor cualquier otra colección.
- `upsert_patient_memory` valida el lote completo antes de escribir.
- Un ID existente en otro ámbito, procedencia o `chunk_index` produce conflicto
  sin escritura.
- Un reintento con el mismo ámbito, procedencia y `chunk_index` es idempotente.
- La colección inexistente produce error visible y no se autocrea.
- Los metadatos escritos contienen exactamente las seis claves permitidas.
- Pruebas unitarias con fakes y una prueba de integración con Chroma real
  verifican aislamiento, conflicto y separación de colecciones.
- `ruff`, `mypy` y la suite de pruebas quedan en verde.

## Límites

- No define el caso de uso de persistencia ni la política de aprobación humana.
- No implementa autorización SQL, auditoría funcional ni workflow.
- No añade borrado, actualización libre ni reindexación.
- No modifica el esquema relacional ni las migraciones.
- No sustituye la revisión humana ni autoriza el uso clínico real.
