# Arquitectura

## Componentes del núcleo

| Componente | Responsabilidad |
| --- | --- |
| [Contratos](timba/contracts.py) | DTO Pydantic y puertos para modelos, búsqueda, generación y validación técnica. |
| [Agentes](timba/specialized.py) y [prompts](timba/prompts.py) | Analista, Investigador, Arquitecto, Desarrollador y Verificador con dependencias inyectadas. |
| [Investigación pública](timba/public_research.py) | Búsqueda SearXNG y lectura acotada de fuentes HTTPS autorizadas. |
| [Entorno](timba/environment.py) | Inventario en solo lectura de recursos autorizados y sistemas declarados. |
| [Orquestador](timba/orchestrator.py) | Ejecuta una máquina de estados explícita y solo entrega artefactos aprobados por el validador. |
| [SQLite](timba/storage.py) | Guarda revisiones, eventos y reservas de ejecución por proyecto. |
| [Interfaz](timba/web/index.html) y [API](timba/api.py) | Sirven el espacio de trabajo, la configuración, el seguimiento y la biblioteca de entregas en la aplicación local. |
| [Composición web](timba/web_runtime.py) | Valida autorizaciones por UUID e inyecta los puertos y el explorador en los agentes. |
| [CLI](timba/cli.py) | Gestiona proyectos y ejecuta con composición explícita aquellos sin reserva web. |

## Flujo

Al guardar una solicitud se crea un borrador en `queued`. El inicio valida las opciones, vincula el proyecto al runtime y registra `execution_requested` en la misma transacción. El orquestador existente avanza por `analyzing`, `researching`, `designing`, `building` y `validating`. Si el análisis identifica información indispensable que falta, se registra el resultado del Analista y el proyecto pasa a `failed` con `invalid_input` antes de buscar. Si la validación aprueba, pasa a `completed`. Si el rechazo es reparable, el Desarrollador recibe el blueprint original, los hallazgos y las referencias candidatas en `repairing`. Se vuelven a validar los artefactos corregidos. Hay un máximo de dos reparaciones por proyecto. Un fallo definitivo termina en `failed`. La cancelación termina en `cancelled`.

Antes de entrar a `building`, la composición especializada contrasta el diseño con el formato explícito y el catálogo autorizado. Un diseño incompatible termina en `failed` con el evento `design_rejected` y la causa persistida. Al reanudar un checkpoint de construcción o reparación se comprueba el diseño registrado antes de invocar al Desarrollador. El presupuesto de reparaciones corresponde a validar candidatos de código.

## Consistencia y recuperación

- La revisión del proyecto y la secuencia de sus eventos se incrementan juntas. Cada transición valida la revisión anterior. SQLite guarda el estado y el evento en una misma transacción.
- Un bloqueo por proyecto coordina ejecutores locales en POSIX. El orquestador no mantiene una transacción SQLite abierta durante una llamada al agente.
- Al reiniciar, la ejecución explícita reanuda desde la última etapa guardada. Si el proceso se interrumpió durante una llamada, la etapa usa el mismo UUID de operación para que su adaptador pueda deduplicar el trabajo.
- La cancelación se persiste de inmediato y el agente puede consultarla cooperativamente. Los resultados tardíos de una etapa preexistente se descartan. Cualquier operación externa en curso depende del timeout y de la cancelación que implemente el adaptador.
- Los checkpoints anteriores avanzan desde su etapa persistida. Se conservan los identificadores `builder`, `validator` y `repairer`. Las composiciones antiguas construidas directamente con `AgentSet` mantienen el recorrido previo si omiten el Analista.
- El Arquitecto recibe requisitos, inventario portable y metadatos de evidencias numeradas. El contenido de las páginas se conserva como evidencia de origen, fuera de los prompts y de la especificación de construcción. Un hallazgo indica que el buscador lo devolvió y una lectura indica que el contenido fue recuperado. Ninguno acredita por sí mismo que una afirmación o licencia sea correcta.
- Los dobles viven en `tests/`. La selección de modelos, OpenCode, el sandbox y la validación técnica pertenecen al runtime de Juan. La composición y los límites se describen en [CONTRACTS.md](CONTRACTS.md).


## Interfaz y entrega

La interfaz deriva el estado de los cinco agentes de las transiciones y eventos SQLite. La reparación aparece en el Desarrollador. Las consultas incrementales se detienen al cerrar el proyecto. Si falta el runtime, el usuario puede guardar, consultar o cancelar la solicitud y el inicio devuelve un error explícito.

Los permisos de inicio quedan ligados al UUID y a la revisión de configuración del runtime. La composición verifica el alcance de los recursos al iniciar o reanudar. Los puertos externos solo reciben proyectos confirmados como públicos y la búsqueda utiliza temas públicos autorizados. El transporte HTTP loopback de SearXNG requiere una configuración explícita del operador. El lector público conserva la validación HTTPS y el bloqueo de redirecciones.

La entrega consulta la versión aprobada y usa el resolutor de esa misma configuración para obtener archivos. FastAPI sirve los bytes como adjuntos. La ejecución o apertura de software generado queda fuera del origen de la fábrica.

## Runtime y Deska integrados

`timba.runtime` reúne Model Router, OpenCode, almacenamiento privado de artefactos, validación y sandbox de Juan. La composición web permanece en `timba.web_runtime`. El panel SDK 8 y las acciones MCP intercambian registros de forma local mediante proyecciones explícitas del estado. El estado y los resultados siguen bajo control del núcleo. [Avance y límites de Juan](JUAN_PROGRESS.md)

## Composición y entrega M05

La [fábrica M05](timba/m05_runtime.py) une los puertos existentes. Ollama recibe solicitudes JSON locales. OpenCode se mantiene detrás del ejecutor aislado de confianza, la comprobación de precio y la autorización del UUID y del intento persistidos. El sandbox rootless de validación opera por separado. La fábrica verifica los servicios al arrancar y la interfaz muestra el primer bloqueo detectado. La comprobación de búsqueda usa un término público fijo. Cada agente de inferencia tiene su propio plazo y conserva el límite del puerto de modelos.

El Arquitecto recibe referencias y menciones de componentes, funcionalidades y normas de vocabulario cerrado, y declaraciones de licencia reconocidas. Las menciones conservan la distinción entre extracto de búsqueda y fuente leída. La aplicación de una norma y el alcance de una licencia requieren comprobación. Los títulos, enlaces y textos web se conservan en el informe de investigación. El modelo recibe únicamente valores del catálogo para esas señales.

El [verificador por criterio](timba/m05_criteria.py) recupera el blueprint y las referencias candidatas del checkpoint. Después de la validación técnica, compara en el sandbox resultados de casos autorizados por formato e ID estable. El despliegue fija los criterios obligatorios, sus entradas y resultados esperados. Una omisión o un criterio sin cobertura impide aprobar la entrega. El [resolutor ZIP](timba/m05_artifacts.py) sirve solo referencias aceptadas de proyectos completados, vuelve a comprobar aperturas y límites y entrega un adjunto binario.

## Identidad y aceptación extensible

El perfil multiusuario verifica credenciales individuales contra verificadores en SQLite y asocia cada proyecto a un propietario de servidor. Los tokens, oráculos y argumentos privados permanecen fuera de la proyección del diseño y del constructor. Administración local y ejecución de proyectos tienen alcances distintos. El perfil permanece en loopback.

Un proveedor de planes de confianza fija los casos del proyecto antes de construir. La base liga el plan a la revisión del diseño y a las capacidades autorizadas. La ejecución utiliza esa misma política en cada intento. Los contratos de observación aceptan tecnologías distintas; el despliegue aporta la implementación aislada y el validador técnico apropiados. Los escáneres se integran por resultados tipados y asociados a la huella candidata.

Para la demostración, la composición dedicada selecciona un catálogo explícito. Los casos ATS y CSV de duplicados son independientes aunque sean CLI. La rama integrada conserva el análisis de requisitos, la compuerta de diseño y el constructor modular de Juan.
