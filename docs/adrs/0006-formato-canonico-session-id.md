# ADR 0006: Formato canónico de `session_id`

- **Estado:** Aceptado.
- **Alcance:** dataset sintético, golden de evaluación, fixtures de pruebas y enlace entre SQL, memoria vectorial y auditoría.
- **Relacionado:** ADR 0003, ADR 0004 y ADR 0005.

## Contexto

La Fase 1 definió un dataset sintético con identificadores de sesión como
`SES-PAC001-001`, sin prefijo de tenant. En paralelo, el ADR 0003 y la
migración `0001_longitudinal` exigieron para `session.id` el formato
`<tenant_id>:<identificador_opaco>` y unicidad global, además de que el prefijo
coincida con `tenant_id`. La restricción `ck_session_id_formato` rechaza un ID
sin el separador y sin el prefijo del tenant.

Esa divergencia impedía que el mismo `session_id` del dataset y de los
fixtures se reutilizara para demostrar el enlace entre el registro SQL
(`session`, `soap_report`, `audit_event`), los metadatos de `patient_memory` y
las consultas aisladas por tenant y paciente.

## Decisión

1. **Formato único en todo el MVP.** Todo `session_id` usa
   `<tenant_id>:<identificador_opaco>`, sin un segundo `:` en la parte opaca.
   El dataset, el golden de evaluación y `tests/fixtures/synthetic_sessions.py`
   adoptan este formato con los mismos valores, por ejemplo
   `TEN-DEMO-01:SES-PAC001-001`.
2. **Identidad canónica compartida.** El mismo `session_id` canónico se usa en
   SQL, en los metadatos de `patient_memory` y en la auditoría. La prueba de
   integración de la Fase 3 verifica ese enlace sin mapeos intermedios.
3. **Sin relajar la migración.** No se modifica `ck_session_id_formato` ni se
   elimina la comprobación de coherencia entre prefijo y `tenant_id`.
4. **Sin mapeos en adaptadores.** Los adaptadores SQL y Chroma no transforman
   ni traducen identificadores; el prefijo no acredita autorización y los
   filtros de tenant y paciente siguen siendo obligatorios.
5. **Datos de ejemplo ilustrativos.** Los identificadores abreviados que pueda
   mostrar la guía se interpretan como ilustrativos; el contrato del repositorio
   es el formato canónico de este ADR.

## Alternativas descartadas

- **Relajar el `CHECK` de la migración.** Permitiría IDs sin prefijo, pero
  perdería la coherencia entre `tenant_id` y `session_id` y debilitaría la
  unicidad global y las claves foráneas compuestas `(tenant_id, session_id)`.
- **Mapear en un adaptador.** Guardar en SQL `TEN-DEMO-01:SES-PAC001-001` y
  exponer `SES-PAC001-001` en otro límite crearía dos identidades para la misma
  sesión, con riesgo de desenlaces incoherentes entre SQL, vector y auditoría.
- **Mantener dos formatos según el almacén.** Rompería la trazabilidad exigida
  por el proyecto y complicaría las consultas aisladas y la auditoría.

## Consecuencias

- Los `session_id` del dataset, del golden y de las fixtures se actualizan al
  formato canónico; los textos y el resto de campos no cambian.
- La prueba de integración
  `tests/integration/test_session_id_traceability.py` puede usar el mismo
  `session_id` canónico en SQL, Chroma y auditoría.
- No se modifica código de producción ni migraciones.
- Cualquier dato sintético nuevo debe respetar desde el inicio
  `<tenant_id>:<identificador_opaco>`; el prefijo sigue sin sustituir la
  autorización por tenant y profesional.
