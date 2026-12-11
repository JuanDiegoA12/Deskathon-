# Arquitectura

## Componentes del núcleo

| Componente | Responsabilidad |
| --- | --- |
| [Contratos](timba/contracts.py) | DTO Pydantic y puertos para modelos, búsqueda, generación y validación técnica. |
| [Agentes](timba/specialized.py) y [prompts](timba/prompts.py) | Analista, Investigador, Arquitecto, Desarrollador y Verificador con dependencias inyectadas. |
| [Investigación pública](timba/public_research.py) | Búsqueda SearXNG y lectura acotada de fuentes HTTPS autorizadas. |
| [Entorno](timba/environment.py) | Inventario en solo lectura de recursos autorizados y sistemas declarados. |
| [Orquestador](timba/orchestrator.py) | Ejecuta una máquina de estados explícita y solo entrega artefactos aprobados por el validador. |
| [SQLite](timba/storage.py) | Guarda revisiones y eventos por proyecto en una transacción. |
| [API](timba/api.py) y [CLI](timba/cli.py) | Exponen creación, consulta, eventos, resultado y cancelación. La CLI también ejecuta o reanuda con composición explícita. |

## Flujo

Al crear un proyecto se guarda en `queued`. La composición M03 lo ejecuta en `analyzing`, `researching`, `designing`, `building` y `validating`. Si el análisis identifica información indispensable que falta, se registra el resultado del Analista y el proyecto pasa a `failed` con `invalid_input` antes de buscar. Si la validación aprueba, pasa a `completed`. Si el rechazo es reparable, el Desarrollador recibe el blueprint original, los hallazgos y las referencias candidatas en `repairing`. Se vuelven a validar los artefactos corregidos. Hay un máximo de dos reparaciones por proyecto. Un fallo definitivo termina en `failed`. La cancelación termina en `cancelled`.

## Consistencia y recuperación

- La revisión del proyecto y la secuencia de sus eventos se incrementan juntas. Cada transición valida la revisión anterior. SQLite guarda el estado y el evento en una misma transacción.
- Un bloqueo por proyecto coordina ejecutores locales en POSIX. El orquestador no mantiene una transacción SQLite abierta durante una llamada al agente.
- Al reiniciar, la ejecución explícita reanuda desde la última etapa guardada. Si el proceso se interrumpió durante una llamada, la etapa usa el mismo UUID de operación para que su adaptador pueda deduplicar el trabajo.
- La cancelación se persiste de inmediato y el agente puede consultarla cooperativamente. Los resultados tardíos de una etapa preexistente se descartan. Cualquier operación externa en curso depende del timeout y de la cancelación que implemente el adaptador.
- Los checkpoints anteriores avanzan desde su etapa persistida. Se conservan los identificadores `builder`, `validator` y `repairer`. Las composiciones antiguas construidas directamente con `AgentSet` mantienen el recorrido previo si omiten el Analista.
- El Arquitecto recibe requisitos, inventario portable y metadatos de evidencias numeradas. El contenido de las páginas se conserva como evidencia de origen, fuera de los prompts y de la especificación de construcción. Un hallazgo indica que el buscador lo devolvió y una lectura indica que el contenido fue recuperado. Ninguno acredita por sí mismo que una afirmación o licencia sea correcta.
- Los dobles viven en `tests/`. La selección de modelos, OpenCode, el sandbox y la validación técnica pertenecen al runtime de Juan. La composición y los límites se describen en [CONTRACTS.md](CONTRACTS.md).
