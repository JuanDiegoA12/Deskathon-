# Arquitectura

## Componentes del núcleo

| Componente | Responsabilidad |
| --- | --- |
| [Contratos](timba/contracts.py) | DTO Pydantic y puertos para modelos, búsqueda, generación y validación técnica. |
| [Agentes](timba/agents.py) | Interfaces para investigación, arquitectura, construcción, validación y reparación. |
| [Orquestador](timba/orchestrator.py) | Ejecuta una máquina de estados explícita y solo entrega artefactos aprobados por el validador. |
| [SQLite](timba/storage.py) | Guarda revisiones y eventos por proyecto en una transacción. |
| [API](timba/api.py) y [CLI](timba/cli.py) | Exponen creación, consulta, eventos, resultado y cancelación. La CLI también ejecuta o reanuda con composición explícita. |

## Flujo

Al crear un proyecto se guarda en `queued`. El orquestador pasa por `researching`, `designing`, `building` y `validating`. Si la validación aprueba, pasa a `completed`. Si el rechazo es reparable, entra en `repairing` y vuelve a validar los artefactos corregidos. Hay un máximo de dos reparaciones por proyecto. Un fallo definitivo termina en `failed`. La cancelación termina en `cancelled`.

## Consistencia y recuperación

- La revisión del proyecto y la secuencia de sus eventos se incrementan juntas. Cada transición valida la revisión anterior. SQLite guarda el estado y el evento en una misma transacción.
- Un bloqueo por proyecto coordina ejecutores locales en POSIX. El orquestador no mantiene una transacción SQLite abierta durante una llamada al agente.
- Al reiniciar, la ejecución explícita reanuda desde la última etapa guardada. Si el proceso se interrumpió durante una llamada, la etapa usa el mismo UUID de operación para que su adaptador pueda deduplicar el trabajo.
- La cancelación se persiste de inmediato y el agente puede consultarla cooperativamente. Los resultados tardíos de una etapa preexistente se descartan. Cualquier operación externa en curso depende del timeout y de la cancelación que implemente el adaptador.
- Los adaptadores de prueba se encuentran en `tests/`. Para iniciar trabajo real, el operador suministra una composición `AgentSet` de confianza. La selección de modelos, OpenCode y el sandbox pertenecen al runtime de Juan. Las interfaces están en [CONTRACTS.md](CONTRACTS.md).
