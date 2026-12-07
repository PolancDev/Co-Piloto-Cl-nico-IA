# Baseline documental RAG v1

Solo material sintético; no es evidencia clínica ni apto para uso clínico.

## Configuración y métricas

```json
{
  "metadata": {
    "baseline": "document-retrieval-v1",
    "top_k": 5,
    "manifest_sha256": "a06f603945522020df2efcbc93b11e4af966d1cc9f5e8eed3d738d464aa789c3",
    "dataset_sha256": "30917f570954addc0d89c7ca41ef2d2ff3f267727a08013251495bf3e1d558aa",
    "sources": {
      "SYN-PSY-ANX-001": {
        "version": "0.1.0",
        "sha256": "4bad706bd077471be70c1edd5c901f439345ff112c53415cc1c09f5b24ee8c7c"
      },
      "SYN-PSY-DEP-001": {
        "version": "0.1.0",
        "sha256": "94db154d2ed44b904f82c143c2037a6e307d86d57f48b284bef43937060a7d18"
      },
      "SYN-PSY-WRK-001": {
        "version": "0.1.0",
        "sha256": "f43e9d848528c98c3931db3c4d9d5e8ee82612d611f23de460e841950d6c424a"
      }
    },
    "embedding_model": "all-MiniLM-L6-v2",
    "retrieval_version": "retrieval-v1",
    "chunking_version": "sin versión explícita (TextChunker actual)",
    "chunk_size": 600,
    "chunk_overlap": 100,
    "chunks": {
      "SYN-PSY-ANX-001": 10,
      "SYN-PSY-DEP-001": 10,
      "SYN-PSY-WRK-001": 10
    }
  },
  "metrics": {
    "valid_cases": 18,
    "error_cases": 0,
    "official": true,
    "precision_at_k": 0.22222222222222224,
    "recall_at_k": 0.8888888888888888,
    "mrr_at_k": 0.5333333333333333,
    "latency_median_ms": 18.159000028390437,
    "latency_p95_ms": 62.903599929995835
  }
}
```

Precisión = aciertos únicos/K; recall = aciertos únicos/esperados; MRR = inversa del primer rango original, o cero. Agregación macro.
Latencia por consulta: `perf_counter`, incluye embedding y retrieval; excluye inicialización y reportes. P95: nearest rank (ceil(0,95 × n)); mediana habitual.
Se excluyen errores técnicos de métricas exploratorias; solo es oficial sin errores.
El catálogo se etiquetó antes de consultar rankings. Página y sección son las indexadas, no necesariamente páginas físicas o encabezados reales.
Cobertura pequeña (18 consultas); latencias específicas de esta máquina.

## Casos ordenados por peor recall

### anx-06: ¿Cuántas personas asistieron en cada grupo del taller ficticio, sin referirse a las reducciones?

```json
{
  "id": "anx-06",
  "question": "¿Cuántas personas asistieron en cada grupo del taller ficticio, sin referirse a las reducciones?",
  "anchor": "Asistencia: 20 en A y 18 en B.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.0,
  "recall": 0.0,
  "reciprocal_rank": 0.0,
  "first_hit_rank": null,
  "latency_ms": 15.280299936421216,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0003",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0003",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ]
}
```

### dep-04: ¿Qué mediana de días anotados se inventó para cada formato de diario?

```json
{
  "id": "dep-04",
  "question": "¿Qué mediana de días anotados se inventó para cada formato de diario?",
  "anchor": "5 días para ficha diaria y 4 para categorías.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.0,
  "recall": 0.0,
  "reciprocal_rank": 0.0,
  "first_hit_rank": null,
  "latency_ms": 21.683000028133392,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0003",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ]
}
```

### anx-01: ¿Cuántos adultos integraban cada grupo del piloto de evaluaciones?

```json
{
  "id": "anx-01",
  "question": "¿Cuántos adultos integraban cada grupo del piloto de evaluaciones?",
  "anchor": "48 participantes, dos grupos de 24.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.2,
  "first_hit_rank": 5,
  "latency_ms": 62.903599929995835,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0009",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### anx-02: En el taller educativo sobre evaluaciones, ¿cuánto duraba el escenario simulado?

```json
{
  "id": "anx-02",
  "question": "En el taller educativo sobre evaluaciones, ¿cuánto duraba el escenario simulado?",
  "anchor": "Duración de cuatro semanas.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.2,
  "first_hit_rank": 5,
  "latency_ms": 14.340099995024502,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0003",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0010",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0009",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### anx-03: ¿Qué usaba el segundo grupo para anotar pensamientos anticipatorios, en lugar de una agenda?

```json
{
  "id": "anx-03",
  "question": "¿Qué usaba el segundo grupo para anotar pensamientos anticipatorios, en lugar de una agenda?",
  "anchor": "Grupo B: hoja de reflexión para registrar pensamientos anticipatorios.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 14.683500048704445,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0009",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0006",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0010",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### anx-04: ¿Qué ejemplos ilustran la etiqueta de aplazar tareas de preparación?

```json
{
  "id": "anx-04",
  "question": "¿Qué ejemplos ilustran la etiqueta de aplazar tareas de preparación?",
  "anchor": "Posponer la preparación o no abrir el documento de estudio.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0006",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.4,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 15.075100003741682,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0006",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0009",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0008",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### anx-05: En el ejemplo de preocupación ante exámenes, ¿cuáles son las cifras simuladas de evitación para A y B?

```json
{
  "id": "anx-05",
  "question": "En el ejemplo de preocupación ante exámenes, ¿cuáles son las cifras simuladas de evitación para A y B?",
  "anchor": "Evitación: 12 de 24 y 9 de 24.",
  "expected": [
    {
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.3333333333333333,
  "first_hit_rank": 3,
  "latency_ms": 15.446800040081143,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0005",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0009",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": true,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0007",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0006",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### dep-01: ¿Cómo se repartían las 36 personas simuladas del estudio de diarios?

```json
{
  "id": "dep-01",
  "question": "¿Cómo se repartían las 36 personas simuladas del estudio de diarios?",
  "anchor": "Dos grupos simulados de 18.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0003",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.4,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 14.095599995926023,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0003",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0004",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0003",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### dep-02: En el diario agrupado por categorías, ¿qué cuatro campos se incluían?

```json
{
  "id": "dep-02",
  "question": "En el diario agrupado por categorías, ¿qué cuatro campos se incluían?",
  "anchor": "Actividad realizada, contexto, interés anotado y comentario libre.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.3333333333333333,
  "first_hit_rank": 3,
  "latency_ms": 16.531400033272803,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0004",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0009",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0003",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### dep-03: ¿Cuáles eran los valores posibles del campo de ánimo semanal ficticio?

```json
{
  "id": "dep-03",
  "question": "¿Cuáles eran los valores posibles del campo de ánimo semanal ficticio?",
  "anchor": "Sin cambio, variable o distinto al inicio.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 16.1035000346601,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0002",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0007",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### dep-05: En las variables del diario, ¿qué representa la completitud y no el interés?

```json
{
  "id": "dep-05",
  "question": "En las variables del diario, ¿qué representa la completitud y no el interés?",
  "anchor": "Proporción simulada de formularios con los campos llenos.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.4,
  "recall": 1.0,
  "reciprocal_rank": 0.5,
  "first_hit_rank": 2,
  "latency_ms": 22.811900009401143,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### dep-06: ¿Qué porcentajes inventados de formularios completos corresponden al formato diario y al de categorías?

```json
{
  "id": "dep-06",
  "question": "¿Qué porcentajes inventados de formularios completos corresponden al formato diario y al de categorías?",
  "anchor": "82 % diario y 76 % categorías.",
  "expected": [
    {
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.5,
  "first_hit_rank": 2,
  "latency_ms": 26.10279992222786,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0009",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-01: ¿En qué difieren los dos calendarios de organización de tareas ficticios?

```json
{
  "id": "wrk-01",
  "question": "¿En qué difieren los dos calendarios de organización de tareas ficticios?",
  "anchor": "A por bloques horarios y B por fecha límite.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0003",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0004",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.4,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 22.63899997342378,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0004",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0003",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0006",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0007",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0002",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-02: ¿Qué duración tenía el escenario de los calendarios laborales, no el taller educativo?

```json
{
  "id": "wrk-02",
  "question": "¿Qué duración tenía el escenario de los calendarios laborales, no el taller educativo?",
  "anchor": "Dos semanas simuladas.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0004",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.3333333333333333,
  "first_hit_rank": 3,
  "latency_ms": 25.01870004925877,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0003",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0007",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0004",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-ANX-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-ANX-001-0003",
      "title": "Estudio ficticio de prueba: preocupación ante evaluaciones",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-03: ¿Qué categorías se asignaron a la carga laboral percibida en la prueba?

```json
{
  "id": "wrk-03",
  "question": "¿Qué categorías se asignaron a la carga laboral percibida en la prueba?",
  "anchor": "Baja, media o alta.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.5,
  "first_hit_rank": 2,
  "latency_ms": 25.906700058840215,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0002",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0001",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0005",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-04: ¿Qué cuenta la variable de interrupciones de la bitácora hipotética?

```json
{
  "id": "wrk-04",
  "question": "¿Qué cuenta la variable de interrupciones de la bitácora hipotética?",
  "anchor": "Recuento numérico inventado de eventos registrados.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.5,
  "first_hit_rank": 2,
  "latency_ms": 20.291000022552907,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0006",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0007",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0003",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-DEP-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-DEP-001-0006",
      "title": "Estudio ficticio de prueba: registro de actividades y estado de ánimo",
      "section": "36",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-05: ¿Cuáles son las medianas simuladas de pausas en los calendarios A y B?

```json
{
  "id": "wrk-05",
  "question": "¿Cuáles son las medianas simuladas de pausas en los calendarios A y B?",
  "anchor": "5 para A y 4 para B.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0007",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 1.0,
  "first_hit_rank": 1,
  "latency_ms": 17.914799973368645,
  "ranking": [
    {
      "rank": 1,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0007",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0003",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0004",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0006",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```

### wrk-06: ¿Cuáles son las opciones de la etiqueta textual de sensación de control laboral?

```json
{
  "id": "wrk-06",
  "question": "¿Cuáles son las opciones de la etiqueta textual de sensación de control laboral?",
  "anchor": "Menor, igual o mayor.",
  "expected": [
    {
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0006",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "status": "ok",
  "precision": 0.2,
  "recall": 1.0,
  "reciprocal_rank": 0.2,
  "first_hit_rank": 5,
  "latency_ms": 18.40320008341223,
  "ranking": [
    {
      "rank": 1,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0008",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 2,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0002",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 3,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0009",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 4,
      "hit": false,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0005",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    },
    {
      "rank": 5,
      "hit": true,
      "source_id": "SYN-PSY-WRK-001",
      "source_version": "0.1.0",
      "chunk_id": "SYN-PSY-WRK-001-0006",
      "title": "Estudio ficticio de prueba: carga laboral y pausas planificadas",
      "section": "Intro",
      "pagina_indexada_no_fisica": 1
    }
  ],
  "missing": []
}
```
