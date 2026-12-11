# Contratos compartidos de Timba

La definición ejecutable vive en [timba/contracts.py](timba/contracts.py). Los DTO de Pydantic v2 se serializan con `model_dump(mode="json")` y se reconstruyen con `model_validate` o `model_validate_json`. Rechazan campos desconocidos. Los UUID se representan como cadenas, las fechas incluyen zona horaria y los campos de datos aceptan JSON finito.

## Puertos de runtime

Los puertos son síncronos y estructurales. Cada adaptador implementa su método y se inyecta desde la composición de la aplicación. El código del núcleo es independiente de proveedores, Router, OpenCode y sandbox.

| Puerto | Firma | Datos y resultado |
| --- | --- | --- |
| `ModelProvider` | `generate(request: ModelRequest) -> ModelResponse` | UUID de operación, `prompt`, pista de modelo opcional y timeout de 60 s. Devuelve `text`, `provider` y `model`. Juan resuelve la selección y los límites dentro del Router. |
| `SearchProvider` | `search(request: SearchRequest) -> SearchResponse` | UUID, `query`, límite de 1 a 50 y timeout de 30 s. Devuelve `hits` de título, URL y extracto. Una lista vacía es una respuesta válida. |
| `BuildRunner` | `build(request: BuildRequest) -> BuildResponse` | UUID de operación y proyecto, `specification` JSON, referencias previas opcionales y timeout de 600 s. Devuelve una lista no vacía de `artifact_refs` opacas. El runtime gestiona la ejecución y el aislamiento. |
| `TestRunner` | `test(request: TestRequest) -> ValidationResult` | UUID de operación y proyecto, referencias de artefactos y timeout de 300 s. Devuelve `passed`, `repairable` y `checks`. Una validación negativa distingue rechazo reparable de rechazo definitivo. |

Los timeouts son segundos positivos con máximo de 3600. Cada adaptador debe hacer cumplir su timeout y tratar el UUID de operación como clave de idempotencia para la misma solicitud. Si un agente realiza varias llamadas para una tarea, asigna un UUID estable distinto a cada llamada. Los artefactos se identifican por referencias que el runtime puede resolver en su entorno autorizado.

## Errores y validación

- Las solicitudes y respuestas inválidas producen `pydantic.ValidationError` al construir o validar su DTO.
- Los adaptadores comunican fallos esperados con `RuntimeFailure(Failure(code=…, message=…, retryable=…))`. Los códigos son `unavailable`, `quota_exhausted`, `timeout`, `invalid_input`, `invalid_output`, `cancelled`, `execution_failed` y `validation_failed`. El mensaje debe ser apto para clientes y excluir secretos, trazas, comandos y datos privados.
- `retryable` describe el fallo para el consumidor. El núcleo no promete reintentos de infraestructura automáticos. El presupuesto de reparaciones se aplica a validaciones negativas reparables, no a fallos de cuota o conectividad.
- Una validación ejecutada que encuentre defectos devuelve `ValidationResult(passed=False, …)`. Un fallo para ejecutar la validación se comunica como `RuntimeFailure`.

## Agentes, estado y eventos

- `AgentTask` lleva `operation_id`, `project_id`, `stage`, `brief`, contador `attempt` de 0 a 2 e `inputs` JSON. La propiedad `role` deriva de la etapa. La construcción inicial usa 0 y las reparaciones usan 1 o 2.
- `AgentResult` devuelve el mismo `operation_id`, el rol y `ok`. Un fallo incluye `error`. Construcción y reparación exitosas incluyen `artifact_refs`. Una validación ejecutada correctamente incluye un `ValidationResult` incluso cuando `passed=False`.
- `ProjectState` contiene UUID, solicitud, etapa, contador de reparaciones, revisión, fechas y el último resultado por rol. `accepted_artifacts` identifica únicamente artefactos aceptados por la validación. `ProjectEvent` contiene UUID del proyecto, secuencia, fecha, tipo, etapa y datos JSON. La secuencia es local al proyecto y empieza en 0.
- Las etapas de trabajo son `researching`, `designing`, `building`, `validating`, `repairing`. Los demás estados del proyecto son `queued`, `completed`, `failed`, `cancelled`.

## Ejemplos para el runtime

```python
from uuid import uuid4

from timba.contracts import (
    ErrorCode, Failure, ModelProvider, ModelRequest, RuntimeFailure, ValidationResult,
)

request = ModelRequest(
    operation_id=uuid4(), prompt="Resume la evidencia disponible.", timeout_seconds=30
)

def invoke(provider: ModelProvider):
    return provider.generate(request)

quota_failure = RuntimeFailure(
    Failure(code=ErrorCode.QUOTA_EXHAUSTED, message="Cuota agotada.", retryable=True)
)
rejected = ValidationResult(
    passed=False, repairable=True, checks=["No se verificó el cálculo esperado."]
)
```

## Composición de agentes y reanudación

[timba/agents.py](timba/agents.py) define `ResearchAgent`, `ArchitectureAgent`, `BuildAgent`, `ValidationAgent` y `RepairAgent`. Cada uno expone `role` y `run(task: AgentTask, *, is_cancelled: Callable[[], bool]) -> AgentResult`. El orquestador conserva el UUID de operación de una etapa y su intento cuando la reanuda. Los agentes consultan la cancelación antes de iniciar trabajo y durante operaciones que puedan interrumpir.

En `AgentTask.inputs`, `results` contiene los resultados previos pertinentes, indexados por rol. `artifact_refs` contiene la última versión candidata al validar o reparar. El núcleo acepta únicamente referencias candidatas aprobadas por una validación del mismo intento. Si el validador cambia las referencias de entrada, su resultado se rechaza. Los errores de ejecución preservan un código y un mensaje seguro, sin entregar artefactos.
