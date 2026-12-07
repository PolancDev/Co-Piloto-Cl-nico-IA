# Estudio ficticio de prueba: registro de actividades y estado de ánimo

> **ADVERTENCIA — CONTENIDO SINTÉTICO.** Este documento fue creado para probar fragmentación, búsqueda y citas en el RAG. El estudio, el protocolo, las personas y todos los resultados son inventados. No es una publicación, evidencia clínica ni una recomendación de tratamiento. No usar para tomar decisiones clínicas.

## Identificación

- ID de fuente: `SYN-PSY-DEP-001`
- Versión del documento: `0.1.0`
- Tipo: informe ficticio de estudio piloto
- Tema de prueba: registro de actividades y etiquetas de estado de ánimo
- Autoría: material original sintético del proyecto
- Referencias externas: ninguna

## Pregunta y objetivo simulados

La pregunta de recuperación de este ejemplo es: ¿qué fragmentos se relacionan con una disminución de actividades cotidianas, menor interés o una variación del ánimo registrada en una semana? El objetivo no es estudiar ni tratar la depresión real. Se busca probar si el RAG distingue el contenido sobre actividades del contenido que describe resultados numéricos.

El escenario inventa una comparación entre dos formatos de diario: una ficha que ordena actividades por día y otra que las agrupa por categorías. Ambos formatos son artefactos ficticios diseñados para ofrecer términos cercanos pero no idénticos, como “rutina”, “actividad”, “interés” y “registro semanal”.

## Diseño y participantes completamente ficticios

El protocolo de prueba imagina 36 personas adultas ficticias, organizadas en dos grupos simulados de 18. El documento no se basa en participantes, historias clínicas, encuestas, entrevistas ni datos de investigación. No hubo intervención ni procedimiento real.

En la narración inventada, cada grupo utiliza durante tres semanas uno de los dos formatos de diario. La ficha por día contiene siete filas, una por cada día de la semana. La ficha por categorías contiene cuatro apartados: actividad realizada, contexto, interés anotado y comentario libre. Estas características se incluyen para que las búsquedas puedan recuperar detalles del método y del formato.

## Variables de ejemplo

- **Registro de actividad:** número ficticio de días con al menos una anotación.
- **Interés anotado:** etiqueta de texto inventada que puede tomar los valores “bajo”, “variable” o “presente”.
- **Estado de ánimo semanal:** campo de demostración expresado como “sin cambio”, “variable” o “distinto al inicio”.
- **Completitud:** proporción simulada de formularios con los campos llenos.

Las categorías anteriores son campos creados para la prueba; no son instrumentos clínicos, escalas psicométricas ni una medida diagnóstica.

## Resultados inventados para pruebas de recuperación

El conjunto simulado registra una mediana ficticia de 5 días con anotaciones en el grupo de ficha por día y de 4 días en el grupo de ficha por categorías. En la etiqueta de interés, 7 de 18 registros del primer grupo aparecen como “variable” y 6 de 18 en el segundo. La completitud inventada es 82 % para la ficha diaria y 76 % para la ficha por categorías.

Una consulta por “menos interés en actividades cotidianas” debería recuperar el fragmento que define la etiqueta de interés. Una consulta por “cuántos días completaron el diario” debería recuperar el apartado con la mediana de días y no el fragmento de completitud.

**Todos los resultados y porcentajes son inventados para esta prueba de software.** No representan hallazgos clínicos, no prueban cambios en el ánimo y no deben compararse con estudios reales.

## Interpretación ficticia y límites

Para verificar el retrieval, basta con comprobar que términos semánticamente próximos como “hacer menos cosas”, “baja participación” y “pocas actividades registradas” encuentran los apartados pertinentes, y que la cita indica el ID `SYN-PSY-DEP-001` y la sección correcta.

El texto no permite diagnosticar depresión, medir gravedad ni recomendar actividades. No ofrece instrucciones terapéuticas, no describe riesgos o beneficios y no tiene bibliografía. Sus categorías y cifras no están validadas. Si el RAG presenta una respuesta, debe dejar claro que la fuente es ficticia.

## Consultas de prueba sugeridas

- “¿Qué formato tenía siete filas, una por cada día?”
- “¿Cuántos días de anotaciones se registraron en la ficha por categorías?”
- “¿Qué significa la etiqueta de interés variable en este documento?”

## Repetición de la advertencia

Documento enteramente ficticio, creado para verificar el funcionamiento del software. No es evidencia científica ni guía clínica; sus resultados no deben citarse como hallazgos reales.
