# ADR 0003: Esquema longitudinal inicial

- **Estado:** Implementado en `0001_longitudinal`.
- **Alcance:** `tenant`, `professional`, `patient` y `session`.
- **Relacionado:** El esquema de informes SOAP y auditoría se amplía en ADR 0004.

## Contexto

La fase 3 incorpora SQLite como registro oficial. Chroma es memoria derivada
y no recibe borradores ni contenido sin aprobación humana explícita.
El MVP utiliza exclusivamente datos sintéticos.

## Decisiones acordadas

- Un profesional pertenece a un tenant. Un paciente tiene un profesional
  responsable en ese mismo tenant. `patient_id` es único en todo el sistema.
- `session_id` es único en todo el sistema y usa el formato
  `<tenant_id>:<identificador_opaco>`. Se guarda además `tenant_id` por separado:
  el prefijo no acredita autorización. Si el formato evoluciona, se mantienen
  estables los IDs ya emitidos.
- El alta del paciente y la creación de la primera cita son acciones
  distintas. Sin fecha de cita, solo se crea el paciente. Al agendar, se crea
  una sesión `scheduled`. Reprogramarla cambia `scheduled_at` sin cambiar el ID.
- La sesión conserva el profesional histórico. Una futura reasignación dentro
  del tenant no modifica sesiones pasadas. Las transferencias entre tenants
  quedan fuera de esta migración.

## Esquema propuesto

| Tabla | Campos |
| --- | --- |
| `tenant` | `id`, `name`, `created_at` |
| `professional` | `id`, `tenant_id`, `role`, `created_at` |
| `patient` | `id`, `tenant_id`, `professional_id` (responsable actual), `created_at` |
| `session` | `id`, `tenant_id`, `patient_id`, `professional_id` (histórico), `scheduled_at`, `occurred_at`, `status`, `sanitized_text`, `created_at` |

- Los campos `id` son claves primarias. Las relaciones comprobarán tanto el ID
  como el tenant: un paciente no puede tener un responsable de otro tenant y
  una sesión no puede referenciar a un paciente o profesional de otro tenant.
  La coherencia de tenant no sustituye los controles de acceso.
- Los estados iniciales propuestos son `scheduled`, `completed` y `cancelled`.
  `occurred_at` queda vacío hasta que se celebra la sesión. `completed` no
  significa que un informe SOAP esté aprobado.
- `sanitized_text` es opcional y queda vacío al agendar. Registrar la cita o su
  estado no autoriza a guardar el contenido. La escritura de texto sanitizado
  queda reservada al futuro caso de uso con aprobación humana explícita.
- No se incluyen identificadores personales, `session_number`, informes SOAP,
  eventos de auditoría ni operaciones vectoriales en esta primera migración.
  La migración `0002_soap_audit` incorpora `soap_report` y `audit_event`; ver
  ADR 0004.

## Criterio de aceptación de la migración

Crear las cuatro tablas en una SQLite temporal vacía mediante la migración.
Probar un alta sin cita, una cita sin texto ni fecha real, una reprogramación
que conserva el ID y el rechazo de identificadores duplicados, de un ID de
sesión con tenant incoherente y de relaciones entre tenants. La prueba de
aislamiento debe ejecutarse con las restricciones referenciales activas.
