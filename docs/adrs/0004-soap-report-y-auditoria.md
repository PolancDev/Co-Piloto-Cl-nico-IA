# ADR 0004: Informe SOAP versionado y auditoría funcional

- **Estado:** Implementado en `0002_soap_audit`.
- **Alcance:** `soap_report`, `audit_event` e índice auxiliar en `session`.
- **Relacionado:** ADR 0003.

## Contexto

La Fase 3 exige un registro relacional para el informe SOAP y la auditoría
funcional. La migración inicial `0001_longitudinal` dejó estas tablas fuera de
su alcance para validar primero el esquema de tenants, profesionales, pacientes
y sesiones. La migración `0002_soap_audit` incorpora el esquema mínimo
necesario.

SQL sigue siendo el registro oficial. ChromaDB continúa siendo memoria derivada
y no sustituye a estas tablas. El MVP utiliza exclusivamente datos sintéticos.

## Decisiones acordadas

- Ambas tablas incluyen `tenant_id` explícito, aunque la guía solo lo detalla
  para las entidades principales. Todas las lecturas y escrituras deben filtrar
  por tenant y profesional; el prefijo de `session_id` no acredita autorización.
- Las relaciones con `session` se comprueban con claves foráneas compuestas
  `(tenant_id, session_id) -> session(tenant_id, id)`. Para ello se crea el
  índice único auxiliar `uq_session_tenant_id_id` sobre `session`.
- `soap_report` conserva varias versiones por sesión. La restricción única
  `(session_id, version)` impide duplicar una versión.
- `approval` admite `draft`, `approved`, `rejected` y `superseded`. Solo
  `approved` se considera oficial. Un índice único parcial impide más de un
  informe aprobado por sesión; una versión aprobada puede pasar a `superseded`
  cuando se sustituye, conservando el historial.
- `audit_event` es una tabla de solo inserción. El puerto de aplicación no
  expone actualización ni borrado y dos triggers SQLite rechazan `UPDATE` y
  `DELETE`. La auditoría funcional se mantiene separada de los logs técnicos.
- `audit_event` no incluye todavía un campo de detalles o payload. Se mantiene
  el mínimo de la guía; si en fases posteriores se necesita más contexto, se
  añadirá mediante una nueva migración.

## Esquema de `soap_report`

| Columnas | Tipo | Regla |
| --- | --- | --- |
| `id` | TEXT | PK, no vacío |
| `tenant_id` | TEXT | NOT NULL, FK a `tenant.id` |
| `session_id` | TEXT | NOT NULL, parte de la FK compuesta a `session` |
| `version` | INTEGER | NOT NULL, `>= 1` |
| `content` | TEXT | NOT NULL, no vacío |
| `approval` | TEXT | NOT NULL, `draft`, `approved`, `rejected` o `superseded` |
| `created_at` | DATETIME | NOT NULL |

Restricciones e índices relevantes:

- `uq_soap_report_session_version` sobre `(session_id, version)`.
- `uq_soap_report_session_approved` único parcial sobre `(session_id)` con
  predicado `approval = 'approved'`.
- `ix_soap_report_tenant_session` sobre `(tenant_id, session_id)`.

## Esquema de `audit_event`

| Columnas | Tipo | Regla |
| --- | --- | --- |
| `id` | TEXT | PK, no vacío |
| `tenant_id` | TEXT | NOT NULL, FK a `tenant.id` |
| `session_id` | TEXT | NOT NULL, parte de la FK compuesta a `session` |
| `actor` | TEXT | NOT NULL, no vacío |
| `action` | TEXT | NOT NULL, no vacío |
| `timestamp` | DATETIME | NOT NULL |

Restricciones, índices y triggers relevantes:

- `ix_audit_event_tenant_session_timestamp` sobre
  `(tenant_id, session_id, timestamp)`.
- `trg_audit_event_no_update` y `trg_audit_event_no_delete` bloquean
  modificación y borrado en SQLite.

## Relaciones

- `tenant` 1 — N `soap_report`.
- `tenant` 1 — N `audit_event`.
- `session` 1 — N `soap_report` mediante `(tenant_id, session_id)`.
- `session` 1 — N `audit_event` mediante `(tenant_id, session_id)`.
- El profesional de un informe o evento se deriva de la sesión; no se duplica
  en estas tablas.

## Criterio de aceptación

La migración debe crear ambas tablas sobre una SQLite temporal vacía aplicando
`0002_soap_audit`. Las pruebas de integración verifican la creación correcta,
el rechazo de relaciones entre tenants, los duplicados de versión y de informe
aprobado, las restricciones `CHECK`, la inmutabilidad de `audit_event` y la
reversibilidad del `downgrade`.

## Límites

- No define todavía la política de aprobación humana ni la transición de
  estados; corresponden a los casos de uso y al flujo de revisión humana.
- No escribe eventos de auditoría automáticamente; los casos de uso de
  persistencia deberán hacerlo de forma explícita.
- No sustituye a la memoria vectorial ni guarda embeddings.
- No incluye datos reales ni identificadores personales en el MVP.
