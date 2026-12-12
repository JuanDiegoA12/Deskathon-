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
- Las etapas de trabajo son `analyzing`, `researching`, `designing`, `building`, `validating`, `repairing`. Los demás estados del proyecto son `queued`, `completed`, `failed`, `cancelled`.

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

[timba/agents.py](timba/agents.py) define `AnalystAgent`, `ResearchAgent`, `ArchitectureAgent`, `BuildAgent` y `ValidationAgent`. `RepairAgent` se conserva como adaptador interno de compatibilidad que delega al mismo Desarrollador en la composición M03. Cada uno expone `role` y `run(task: AgentTask, *, is_cancelled: Callable[[], bool]) -> AgentResult`. El orquestador conserva el UUID de operación de una etapa y su intento cuando la reanuda. Los agentes consultan la cancelación antes de iniciar trabajo y durante operaciones que puedan interrumpir.

En `AgentTask.inputs`, `results` contiene los resultados previos pertinentes, indexados por rol. `artifact_refs` contiene la última versión candidata al validar o reparar. El núcleo acepta únicamente referencias candidatas aprobadas por una validación del mismo intento. Si el validador cambia las referencias de entrada, su resultado se rechaza. Los errores de ejecución preservan un código y un mensaje seguro, sin entregar artefactos.


## Integración M03

- Los cuatro puertos públicos y sus DTO conservan sus firmas. Los consumidores del estado deben admitir `analyzing` y el rol `analyst`. `create_specialized_agents` siempre configura ese paso. Los checkpoints iniciados antes de M03 conservan su etapa y UUID de operación. Usa la composición original para reanudar un checkpoint cuyo blueprint antiguo no cumpla el nuevo esquema.
- `BuildRequest.specification` contiene `blueprint` con formato, estrategia, entregables, referencias de evidencia y criterios de aceptación con IDs, además de `instructions` y `verification_instructions`. En reparación incluye `repair.attempt` y `repair.checks`; las referencias se pasan en `previous_artifacts`. El runner debe preservar criterios y resolver artefactos en su sandbox.
- `TestRequest` conserva sus referencias y su timeout. Para aprobar, el verificador M03 exige una comprobación en `ValidationResult.checks` por cada ID de criterio del blueprint. La comprobación comienza por el ID, por ejemplo `AC01: evidencia observada`. Una negativa reparable debe incluir hallazgos. La garantía asocia el resultado al intento y a las referencias candidatas. Los puertos conservan su esquema y la evidencia textual proviene del runtime de confianza.
- Coordinar con Juan antes de cambiar los puertos. Propuesta pendiente: metadatos tipados de rol y clasificación de privacidad en las solicitudes que los necesiten, criterios identificados opcionales en `TestRequest` y resultados por criterio en `ValidationResult`. Mientras tanto, la clasificación de proveedores y la autorización por UUID de proyecto se aplican en la composición local. Las comprobaciones deben basarse en los criterios que queden accesibles al runtime por los artefactos.

## Integración web M04

- `TIMBA_RUNTIME_FACTORY=modulo:funcion` carga una fábrica de confianza que devuelve [RuntimeBindings](timba/web_runtime.py). Incluye los cuatro puertos, un `runtime_id` explícito, la localidad del modelo y de los ejecutores y el catálogo de temas públicos. El identificador cambia al modificar proveedores, catálogo o espacio de artefactos. La composición web reserva `timba.web_runtime` para convivir con `timba.runtime` de Juan.
- `POST /projects/{id}/start` recibe `resource_ids`, `public_search_topics`, `authorize_external_model`, `authorize_external_runners` y `public_input_confirmed`. El backend verifica los recursos por UUID, exige un tema autorizado y pide confirmación pública para cada destino externo aplicable. Rechaza recursos privados seleccionados o señales de datos sensibles en proyectos con puertos externos.
- El inicio devuelve HTTP 202 si registra la ejecución. Devuelve 503 sin runtime, 422 para configuración o autorización inválida y 409 ante estado terminal o cambio de permisos o runtime en una reserva. Repetir el inicio con la misma configuración permite reanudar desde el checkpoint sin duplicar un ejecutor activo. `GET /projects/{id}/execution` muestra las opciones guardadas o `null`.
- `GET /projects/{id}/findings` proyecta información pendiente, fuentes con su procedencia, formato y estrategia del diseño, y comprobaciones de una validación rechazada. Los campos de una etapa sin resultados quedan vacíos o en `null`. Se conserva el documento interno en SQLite.
- `GET /projects/{id}/delivery` devuelve los criterios del blueprint, las comprobaciones del Verificador y las referencias aprobadas. El resolutor opcional `(project_id: UUID, ref: str) -> ArtifactDownload | None` recibe únicamente referencias de la ejecución completada que corresponden a su configuración. Debe verificar pertenencia al proyecto y entregar un nombre seguro y bytes, con límite HTTP de 16 MiB. Una entrega sin resolutor conserva el resultado y omite enlaces. La apertura aislada queda pendiente.
- Para conectar con `feature/juan-core` (`c565708`), usar `ModelRouter.generate`, `OpenCodeRunner.build` y `Validator.test` a través de la fábrica. `ArtifactStore.resolve` de Juan devuelve un directorio del runtime. La integración debe exportar desde ese directorio un adjunto seguro y acotado con el UUID validado. La aprobación genérica de `Validator.test` requiere evidencia identificada por criterio para que el Verificador M03 acepte la entrega. El sandbox y el ejecutor aislado de OpenCode requieren comprobación real antes de habilitar generación en la interfaz. [Avance y contratos de Juan](https://github.com/JuanDiegoA12/Deskathon-/blob/c565708cf44d53da4cc0ac8b4dbfaac3ac590506/JUAN_PROGRESS.md)

## Integración local M05

- `timba.m05_runtime:create_runtime` devuelve `RuntimeBindings`. Adapta `ModelRequest` a `ModelCall` JSON local y devuelve `ModelResponse` sin campos adicionales. El permiso externo de OpenCode se verifica con UUID, revisión del runtime, fase e intento. La cancelación persistida señaliza el ejecutor mediante el contrato existente.
- `TrustedDeployment` requiere un ejecutor aislado, un comprobador de precio cero vigente y sondas aprobadas. El proceso de OpenCode es independiente del sandbox de pruebas. La composición no dispone de un ejecutor en el host como alternativa.
- `CriterionProbe.criterion_id` vincula una sonda de confianza por `(format, id)` sin distinguir mayúsculas. El Arquitecto recibe solo el catálogo público de IDs, descripciones e interfaces. El núcleo conserva el significado autorizado. Todos los IDs del formato elegido son obligatorios. Un ID desconocido, omitido o sin cobertura requiere validación adicional e impide aprobar. Los despliegues antiguos pueden seguir usando sondas por texto. Cada despliegue utiliza un único modo de enlace.
- En la salida estructurada del Arquitecto con catálogo, `criterion_ids` identifica todos los criterios seleccionados. El núcleo comprueba la cobertura y materializa las definiciones canónicas en `Blueprint.acceptance_criteria`. La respuesta del modelo con JSON inválido, el límite de tokens y los campos fuera de contrato tienen diagnósticos distintos. Los diagnósticos del contrato muestran campos conocidos y tipos de error sin valores del modelo.
- El esquema del Investigador enumera los temas autorizados del proyecto. El del Arquitecto limita referencias a las fuentes presentadas y sistemas al inventario habilitado. El núcleo vuelve a validar el contenido antes de buscar o construir. Si el catálogo activo carece de un criterio solicitado explícitamente, el diseño se rechaza antes del constructor.
- La composición local verifica la cobertura contra el diseño persistido antes de invocar OpenCode, tanto al construir como al reparar. Si falta cobertura, registra `validation_failed` y los IDs que requieren validación adicional. El Verificador repite la comprobación al evaluar el candidato.
- Cada `ProbeCase` define un entrypoint Python relativo, argumentos, stderr, código de salida y la observación esperada en stdout. `stdout` permite texto exacto y `stdout_json` un objeto JSON con claves únicas, comparado por estructura y valores. Los argumentos y resultados esperados permanecen en el catálogo del operador. La validación toma el candidato del checkpoint vigente y exige que pasen los casos de cada criterio en el sandbox.
- El resolutor ZIP limita a 500 entradas, 2 MiB por archivo y 16 MiB totales. Rechaza rutas y enlaces inseguros y señales conocidas de credenciales. El adjunto mantiene las cabeceras de M04. Una referencia válida pertenece al UUID completado y al runtime que reservó su ejecución.
- `RuntimeBindings.inference_timeouts` permite ajustar Analista, Investigador y Arquitecto y conserva el valor de 60 s para composiciones existentes. La fábrica local usa 180 s para el Arquitecto. Los adaptadores reciben el plazo en el campo existente `ModelRequest.timeout_seconds`.
- `GET /runtime` conserva `available` y `message`, y añade `reason` con un código de diagnóstico o `null`. El HTTP 503 de inicio conserva `detail` como texto. La disponibilidad se evalúa al componer el runtime y se vuelve a evaluar al reiniciar la aplicación.
- El resultado del Analista puede incluir `user_inputs`, `deliverables`, `input_formats`, `output_formats`, `acceptance_criteria` y `delegated_decisions`. Son listas de texto opcionales en estados históricos. Una entrada como `texto csv` identifica texto serializado, y `csv_export` describe únicamente la exportación. El núcleo vincula cada `missing_indispensable` con una dependencia pendiente de la solicitud y explica su motivo. Los entregables y las entradas futuras no causan un bloqueo de diseño. El orquestador conserva `requirements_incomplete` para los faltantes efectivos.
- En el resultado del Analista, `Analysis.required_format` es un campo aditivo y opcional. Enumera `cli`, `web_app`, `local_app`, `extension`, `erp_module`, `script` e `integration`. Un valor nulo conserva la elección delegada o ambigua. Los análisis históricos se siguen leyendo y el núcleo puede recuperar un formato explícito de la solicitud original.
- `RuntimeBindings.design_coverage` es una comprobación opcional de `Blueprint`. M05 le inyecta `CriterionTestRunner.coverage_issues`. Junto con el formato solicitado y el catálogo, el orquestador la utiliza antes de `building` y al reanudar construcciones o reparaciones. El rechazo se registra en `design_rejected` con código y causa, manteniendo el diseño observado y sin usar los intentos de reparación de código.
- Los análisis nuevos pueden incorporar `user_requirements` a `BuildRequest.specification` con el formato, los requisitos y las restricciones archivados. Las operaciones históricas cuyo análisis carece del campo nuevo conservan la forma de la petición de construcción. Los cuatro puertos públicos conservan sus firmas.
- Las cuatro firmas públicas y `timba/contracts.py` conservan el contrato de M04.

## Perfil y evidencia de seguridad M10

- Los cuatro puertos conservan sus firmas. El diseño puede llevar un `security_profile` generado por el núcleo a partir del formato, permisos y controles adicionales. El perfil viaja como parte del blueprint en `BuildRequest.specification`.
- `ValidationResult.security` es un reporte aditivo. Persiste observaciones por control y huellas SHA-256 por referencia del candidato. Las composiciones web exigen cobertura y evidencia aplicable. La composición M05 declara controles de sondas por `ProbeCase.security_controls`, con argumentos y expectativas en la configuración del operador.
- El ZIP M05 se vuelve a medir al descargar. El resolver rechaza una divergencia del digest o un digest ausente en una entrega sellada. Los proyectos históricos con resultado previo a M10 conservan su esquema.
- El perfil HTTP local requiere `Authorization: Bearer <token>` para el estado, proyectos, eventos y artefactos. `/delivery` incluye el reporte de la entrega aprobada cuando existe. `/findings` expone los controles registrados sin referencias internas de candidatos. Consulta el [procedimiento de seguridad](docs/SECURITY.md).

## Identidad, planes y observaciones M11

- En `TIMBA_PROFILE=multiuser`, la API resuelve el Bearer individual en el servidor. El UUID de usuario no se recibe en el cuerpo. Propietario y alcance siguen al proyecto también en trabajos de fondo. Administración de credenciales y asignación de proyectos históricos se realizan mediante CLI local. El rol administrador gestiona identidades y migración. Los proyectos sin asignar quedan fuera de la API multiusuario. El perfil local conserva el token de M10 en su propia base.
- `PlanProvider(PlanContext)` aporta sondas de confianza por proyecto. `CriterionTestRunner.authorize_plan` liga las definiciones y las revisiones de capacidad al UUID, al diseño persistido, al runtime y a la política de escáneres. SQLite conserva el primer plan; cambiar oráculos o catálogo requiere una nueva ejecución autorizada. El Desarrollador recibe criterios públicos, sin resultados esperados.
- `ObservationRegistry` selecciona `Capability` por identificador, tipo, formato y revisión. El adaptador recibe `ObservationContext` con proyecto, operación, referencia, SHA-256, workspace y plazo; devuelve `ObservationEvidence` tipada con el mismo vínculo. El núcleo compara JSON, procesos, archivos, respuestas HTTP, manifest y mensajes, operaciones ERP o integración. El adaptador técnico `TestRunner` se inyecta al componer para la tecnología real. La capacidad ausente o evidencia ajena bloquea la aprobación.
- `ScannerRegistry` acepta `ScanBinding` de Bandit, pip-audit, Gitleaks y Semgrep. Cada enlace declara revisión de política y plazo. Cada adaptador recibe `ScanRequest` y devuelve `RawScan` solo cuando completa una ejecución aislada dentro del plazo. Repite la solicitud tipada y fija versión y huella. El núcleo verifica el vínculo completo y descarta el informe original tras normalizarlo, sanea ruta e ID y rechaza informes incompletos. Un resultado requerido `not_run` o hallazgo alto/crítico bloquea. Los hallazgos comprobados aportan diagnóstico de reparación; una herramienta ausente no consume reparaciones.
- `timba.final_demo:create_runtime` selecciona una única fábrica de sondas de confianza por `TIMBA_FINAL_PROBES_FACTORY=modulo:funcion`. Reutiliza la composición local y las guardas de Juan y activa su constructor modular. Usa un `TIMBA_M05_LOCAL_RUNTIME_ID` inequívoco para el catálogo elegido. El plan se congela antes del primer llamado al constructor.

## Demostración CSV de fase 6

- La fábrica `tests.acceptance.csv_duplicates_probes:csv_duplicates_probes` aporta solo el criterio `CSV_DUPLICADOS`. El Desarrollador recibe el contrato observable y el Verificador conserva los casos y oráculos privados en el plan M11. Los controles del formato CLI se aplican junto con los de la sonda. El contrato de entrada, JSON y códigos de proceso está en [el guion de demostración](docs/DEMO.md#contrato-público-de-csv_duplicados).
- La composición de demostración conserva las firmas de los cuatro puertos y pasa el plazo de 1800 s mediante `BuildRequest.timeout_seconds`. SQLite registra cada llamada reservada antes de acceder al modelo. Las respuestas estructuradas recuperables quedan en la base privada y se vuelven a validar al reanudar. Si Ollama alcanza el límite de tokens, se guardan solo los datos de consumo y se descarta el fragmento. Una llamada interrumpida sin respuesta recuperable sigue consumida. Un proyecto admite tres llamadas modulares, incluidas las fallidas, las recuperaciones de archivos y las reparaciones de validación. Cada intento admite una sola recuperación de archivo, por sintaxis o por truncamiento.
- Antes de registrar el diseño local, la demo aplica las reglas del manifiesto modular. Conserva las rutas solicitadas, elige el punto de entrada autorizado cuando el usuario lo delega y exige que sea compatible con las sondas. El constructor valida los mismos bytes UTF-8 que publica. Para un candidato de una sola suite, el validador dirige los fallos de aserción al módulo y los errores de la suite al archivo de pruebas. La validación independiente vuelve a evaluar cualquier reparación.
