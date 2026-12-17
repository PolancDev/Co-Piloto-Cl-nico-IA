# Validación de la migración longitudinal

**Estado: validación automatizada ejecutada; pendiente de revisión manual.**
Los casos automatizados de este documento se han ejecutado en verde. La
comprobación manual del resultado y su revisión siguen pendientes.

## Objetivo

Revisar la revisión `0001_longitudinal` sobre una base SQLite temporal vacía,
con datos exclusivamente sintéticos. La prueba no es una autorización de uso
clínico ni valida las futuras aplicaciones o sus controles de acceso.

## Pasos

1. Revisar este documento, la prueba
   `tests/integration/test_longitudinal_migration.py` y la migración propuesta.
2. Comprobar que el entorno local del proyecto ya dispone de sus dependencias;
   no se instala ni sincroniza nada con el comando siguiente.
3. Desde la raíz del repositorio, ejecutar manualmente:

   ```powershell
   uv run --no-sync pytest -v tests/integration/test_longitudinal_migration.py
   ```

4. Revisar los resultados de cada caso y los errores. Una ejecución correcta
   termina sin fallos; si falla, conservar el diagnóstico y revisar la causa
   antes de dar la migración por validada.

Cada caso utiliza su propio `tmp_path`, aplica específicamente
`0001_longitudinal` —no `head`, que puede cambiar con futuras revisiones— y
abre su conexión SQLite. Antes de insertar datos, activa las claves foráneas y
comprueba que están activas. La conexión se cierra al finalizar cada caso.
Las rutas temporales y su limpieza dependen de pytest y su configuración; no
usar bases existentes ni datos reales.

## Casos previstos

- Existencia de `tenant`, `professional`, `patient`, `session` y la tabla
  técnica `alembic_version`; columnas y revisión esperadas.
- Alta de paciente sin crear una cita.
- Cita `scheduled` con fecha de agenda ficticia, sin texto ni fecha de
  realización; reprogramación que conserva el ID y una sola fila.
- Rechazo por clave foránea de un responsable de paciente de otro tenant y de
  una sesión con paciente o profesional de otro tenant.
- Rechazo de IDs duplicados: tenant, profesional y paciente —incluidos
  duplicados entre tenants— y sesión; rechazo del prefijo de sesión de otro
  tenant.
- Rechazo de `completed` sin `occurred_at` y de `scheduled` con texto.
  Se comprueban el tipo de restricción y, en los CHECK, su nombre.

## Límites

Las fechas y los nombres son ficticios. Estas pruebas verifican restricciones
de esquema, no autorización de usuarios ni aprobación humana para persistir
contenido. Tampoco prueban migraciones posteriores, reversión, datos existentes,
concurrencia o un despliegue de producción. La relación con un profesional
distinto dentro del mismo tenant no se rechaza: la sesión conserva su
profesional histórico, que puede diferir del responsable actual.
