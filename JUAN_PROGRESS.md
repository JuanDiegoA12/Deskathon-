# Avance de Juan · 11 de diciembre de 2026

## Fase 2 · Activación operativa de M05/M10

### Revisión y alcance

- El checkout comenzó limpio en `feature/juan-core`, revisión `349998ba8e041499dc195fad8c492d8eac3b1598`. La referencia pública `feature/matu-core` devolvió el mismo SHA.
- El núcleo ya proporcionaba `TrustedDeployment`, autorización por proyecto, validación independiente, sello SHA-256 del ZIP y autenticación local M10. Se usaron los puertos y el catálogo ATS existentes.
- Archivos nuevos en [timba/runtime](timba/runtime) · `deployment.py`, `opencode_docker.py`, `opencode_worker.py`, `zen_price.py` y [test_juan_deployment.py](tests/test_juan_deployment.py). Cambiaron [builder.py](timba/runtime/builder.py), [sandbox.py](timba/runtime/sandbox.py), [.env.example](.env.example), [PROGRESS.md](PROGRESS.md) y este informe.

### Decisiones e implementación

- `timba.runtime.deployment:create_deployment` compone el ejecutor Docker, el comprobador oficial y las sondas de `tests.acceptance.ats_probes.ats_probes()`. El catálogo completo permanece en el proceso del operador y el entorno de validación. El generador recibe la interfaz pública del criterio mediante el núcleo.
- OpenCode v2.5.1 se monta como archivo de solo lectura con SHA-256 explícito. Docker usa un contenedor rootless de construcción separado de la validación, con workspace efímero de 8 MiB y copias de entradas propias. Verifica seccomp, UID 65534, capacidades eliminadas, `no-new-privileges`, cgroup, una CPU, hasta 512 MiB, 64 procesos, raíz de solo lectura y red directa deshabilitada. El entorno generado por el ejecutor excluye claves y credenciales del operador. La política de OpenCode concede lectura, edición, listado y búsqueda de archivos. El código candidato se prueba en el validador separado.
- El cliente nativo conserva su identidad de OpenCode. Su proxy de loopback llega a un socket Unix exclusivo y admite únicamente `CONNECT opencode.ai:443`, con DNS público validado y límites de conexiones, tiempo y bytes. TLS lo verifica el cliente nativo. El túnel controla el destino de la conexión y no inspecciona rutas ni contenidos HTTPS.
- El precio se verifica en el catálogo oficial sin autenticación ni prompts. Los modelos deben estar en la lista explícita, pertenecer a OpenCode, tener el endpoint de chat esperado y reportar cero en entrada, salida y cualquier tarifa de caché incluida. Datos incompletos, duplicados y cambios de precio bloquean la operación. El ejecutor recibe solo el modelo seleccionado, sin credenciales de facturación. La cuota gratuita es independiente del precio. [Catálogo público de OpenCode](https://opencode.ai/docs/console/api/models) · [Permisos de OpenCode](https://opencode.ai/docs/permissions/) · [Red de OpenCode](https://opencode.ai/docs/network/)
- El ejecutor limita la salida NDJSON y devuelve un paquete acotado de archivos regulares a un workspace temporal. El runner conserva los eventos existentes y traduce errores del proveedor a códigos públicos. El HTTP 429 se registra como `quota_exhausted`; el proyecto no obtiene un artefacto de esa ejecución.

### Arranque reproducible

En la raíz del checkout, carga la configuración del operador sin modificar su archivo. Revisa en `docker --context rootless image ls --no-trunc` cuál es la imagen aprobada. Durante esta comprobación, `timba-sandbox:local` resolvió a `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`. La validación requiere una imagen confiable con Python y Pytest. Se puede fijar `TIMBA_M05_OPENCODE_IMAGE` si se aprueba otra imagen base para el contenedor de construcción.

```bash
source "$HOME/.config/timba/runtime.env"
export TIMBA_RUNTIME_FACTORY=timba.m05_runtime:create_runtime
export TIMBA_M05_DEPLOYMENT=timba.runtime.deployment:create_deployment
export TIMBA_M05_OPENCODE_BINARY="$HOME/.opencode/bin/opencode"
export TIMBA_M05_OPENCODE_SHA256=68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b
export TIMBA_M05_PUBLIC_TOPICS='conciliación contable,CSV'
export TIMBA_M05_SOURCE_HOSTS=docs.python.org
export OPENCODE_MODEL=opencode/big-pickle
export FREE_ONLY=true MAX_COST_USD=0
.venv/bin/python -c 'from timba.runtime.deployment import create_deployment; create_deployment(); print("Aislamiento, precio y catálogo ATS verificados")'
TIMBA_TEST_OLLAMA=1 TIMBA_TEST_DOCKER_IMAGE="$TIMBA_M05_DOCKER_IMAGE" \
  .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py
read -rsp 'Token local de Timba: ' TIMBA_API_TOKEN
export TIMBA_API_TOKEN
.venv/bin/python -m uvicorn timba.runtime.deployment:create_app --factory \
  --host 127.0.0.1 --port 8000 --no-proxy-headers --limit-concurrency 16
```

`create_app` delega a la fábrica M10 habitual y carga los servicios síncronos desde un hilo de arranque. Consulta `GET /runtime` con Bearer según la [guía de seguridad](docs/SECURITY.md), o inicia sesión localmente en la interfaz. `available: true` acredita los controles de arranque, la imagen, Ollama y la búsqueda. La cuota se manifiesta al inferir. Detén Uvicorn con Ctrl+C. Las comprobaciones de esta sesión usaron bases SQLite temporales y dejaron el servicio existente de SearXNG como estaba.

### Evidencia observada

| Comprobación | Resultado |
| --- | --- |
| Suite Pytest completa | 278 aprobadas, 0 fallidas, 2 opt-in omitidas. Una advertencia de deprecación de Starlette TestClient. El sandbox de Codex bloqueaba sockets locales, así que la suite se ejecutó fuera de ese sandbox con aprobación. |
| Integraciones opt-in | 2 aprobadas, inferencia real con Ollama `qwen3:1.7b` y ejecución real en Docker rootless 29.10.2 con cgroup v2 y systemd. La imagen ejecutó Python 3.12.16 y Pytest 8.4.2. |
| JavaScript | 2 pruebas aprobadas y sintaxis verificada en los dos módulos del panel. El almacenamiento de las pruebas es simulado. |
| TrustedDeployment | Preflight real aprobado. El módulo cargó `ATS_RECONCILIACION` y las tres sondas versionadas. |
| Catálogo de OpenCode | `big-pickle`, `deepseek-v4.1-flash-free` y `mimo-v2.6-flash-free` reportaron cero en las tarifas verificadas. |
| OpenCode nativo aislado | Llegó al servicio de inferencia y recibió HTTP 429 `provider.free-limit` al pedir un archivo de texto sintético. La respuesta indicó casi 2 h 51 min de espera. La llamada terminó sin archivos, sin pago y sin reintentos posteriores. |
| FastAPI M10 | Uvicorn escuchó en loopback con token y base temporales. `GET /runtime` devolvió `available: true` y `downloads: true`. Sin credencial devolvió 401 y con Origin explícitamente externo devolvió 403. Uvicorn se detuvo al terminar. |
| SearXNG en Timba | El adaptador real `SearxngSearchProvider` de M05 devolvió ocho resultados públicos para una consulta sintética. |
| Demo ATS | El 429 bloqueó la prueba de generación, por lo que la solicitud ATS no se inició. La aprobación de los casos sobre un candidato real, la reparación y el ZIP real siguen pendientes. La suite cubre con dobles el rechazo y la ausencia de publicación de candidatos sin evidencia. |

### Deska y MCP en fase 2

Se conservó el manifest SDK 8 y el flujo de archivos anterior. Un paquete con permiso `agent` no puede declarar acceso a hosts de red. La API conserva Bearer, validación de origen y loopback. No hubo un host Deska accesible desde esta sesión. En Deska Desktop abre **Build a panel → Load a folder**, selecciona [deska/community-panel](deska/community-panel), activa las acciones si aparecen deshabilitadas y prueba `register_request`, `read_request`, `read_status` y `list_apps` desde una tarea supervisada. Comprueba la importación explícita de un estado público antes de mostrar el panel. [MCP de Deska](https://www.deska.dev/docs/panel-mcp) · [Pruebas de Deska](https://www.deska.dev/docs/panel-debugging)

### Siguiente ejecución y traspaso a Matu

- Cuando la cuota gratuita esté disponible, confirma un smoke de escritura de archivo con el cliente nativo aislado. A continuación, inicia la [solicitud ATS exacta](docs/DEMO.md#solicitud-para-pegar) con los dos temas públicos y sin seleccionar recursos. La interfaz debe registrar la autorización de ejecución externa para ese UUID.
- Comprueba eventos de Analista, Investigador, Arquitecto, Desarrollador y Verificador. Registra el formato realmente elegido, las observaciones del catálogo ATS, las reparaciones si las hay y el SHA-256 del ZIP entregado. Abre el README y verifica el ejemplo dentro del sandbox autorizado.
- Matu puede usar el módulo de despliegue con la interfaz M05/M10 existente. La validación y publicación siguen en el núcleo. Ollama permanece como proveedor local para los agentes del núcleo. La generación de OpenCode requiere cuota disponible en el cliente nativo.
- Superpowers aplicado en selección de skills, pruebas antes de implementar y verificación. Skills Timba aplicadas en `.agents/skills/timba-core/SKILL.md`, `.agents/skills/timba-runtime-integration/SKILL.md` y `.agents/skills/timba-deska-mcp/SKILL.md`. Se consultaron README, arquitectura, contratos, progreso, seguridad M10, guion de demo y catálogo ATS.

---

## Implementado

- **Inferencia.** Ollama usa HTTP directo al loopback y admite texto, JSON, listado de modelos y métricas disponibles. Groq usa una lista explícita de modelos y requiere que el operador confirme el plan gratuito. OpenRouter verifica los precios en su catálogo antes de transmitir el prompt y limita el precio y el fallback en la solicitud. El router exige USD 0, privilegia el procesamiento local por defecto y limita las llamadas y reintentos.
- **OpenCode.** Adaptador de construcción y reparación compatible con los contratos del núcleo. Prepara un workspace por operación, procesa eventos NDJSON, registra métricas observadas y publica referencias de artefactos solo tras completar la construcción. La ejecución autónoma queda bloqueada hasta componer un ejecutor aislado y un verificador vigente de precio.
- **Docker y validación.** Docker requiere daemon rootless local, seccomp, cgroup v2 y soporte efectivo de límites. Ejecuta sobre una copia de solo lectura con red deshabilitada, 1 CPU, hasta 512 MiB, 64 procesos y usuario 65534. El validador comprueba manifiesto, archivos, sintaxis, imports, patrones de riesgo y credenciales conocidas. La aprobación exige pruebas pytest obligatorias ejecutadas y aprobadas dentro del sandbox.
- **Deska.** Community Panel SDK 8 con solicitudes públicas, importación de progreso real, errores, resultado de validación, consumo y referencias de aplicaciones aceptadas. Las acciones locales son `register_request`, `read_request`, `read_status` y `list_apps`. La CLI valida solicitudes y exporta proyecciones públicas a partir de los contratos de Matu.

## Archivos

- Runtime nuevo en [timba/runtime](timba/runtime), con `core.py`, `models.py`, `builder.py`, `process.py`, `artifacts.py`, `sandbox.py`, `validation.py`, `deska.py` e `__init__.py`.
- Panel nuevo en [deska/community-panel](deska/community-panel), con `panel.json`, `index.html`, `panel.js`, `styles.css` y `actions.mjs`.
- Pruebas nuevas en [tests](tests), con `test_juan_models.py`, `test_juan_execution.py`, `test_juan_guards.py`, `test_juan_deska.py`, `test_juan_runtime_integration.py` y `juan_panel.test.mjs`.
- Configuración nueva en [.env.example](.env.example). Actualizados [.gitignore](.gitignore), [pyproject.toml](pyproject.toml), [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md) y [PROGRESS.md](PROGRESS.md).

## Contratos para Matu

| Entrada | Contrato y resultado |
| --- | --- |
| `ModelRouter.generate(request)` | `ModelRequest → ModelResponse` conserva la serialización existente y se enruta localmente por defecto. `ModelCall → ModelResult` añade sistema, sensibilidad, autorización, complejidad, formato, límites, duración y consumo. |
| `OpenCodeRunner.build(request)` y `repair(request)` | `BuildRequest → BuildResponse`. La composición proporciona `BuildOptions` con clasificación y permiso. `report(operation_id)` muestra eventos, duración, archivos y consumo. |
| `DockerSandbox.run(workspace, args, timeout)` | Recibe una carpeta autorizada y argumentos separados. Devuelve `ProcessResult` o `RuntimeFailure`. |
| `Validator.test(request)` y `verify(request)` | `TestRequest → ValidationResult`. `report(operation_id)` da recuentos, errores de pytest y duración si la validación se ejecutó. |
| `deska.submit_request(path, intake)` | Valida el JSON público y llama a la entrada inyectada. El núcleo debe vincular `request_id` con `ProjectState.id` y deduplicar el UUID. |
| `deska.export_snapshot(...)` | Recibe un `ProjectState` real, eventos opcionales y autorización explícita. Importar el JSON serializado con `by_alias=True`. |

Los puertos son síncronos. Desde una ruta FastAPI asíncrona, ejecútalos en un hilo de trabajo. Los fallos esperados salen como `RuntimeFailure` del núcleo. Los servicios guardan un historial en memoria de 64 operaciones recientes por instancia. Al reiniciar, el núcleo debe conservar el vínculo entre operaciones y artefactos.

## Instalación y configuración

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q -ra
node tests/juan_panel.test.mjs
TIMBA_TEST_OLLAMA=1 .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k ollama
TIMBA_DOCKER_CONTEXT=rootless TIMBA_TEST_DOCKER_IMAGE=sha256:ID_LOCAL .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k docker
```

- Carga las variables de [.env.example](.env.example) en el proceso. Mantén `FREE_ONLY=true` y `MAX_COST_USD=0`. Groq requiere credenciales de una organización Free y `GROQ_FREE_ACCOUNT=true`. OpenRouter requiere una credencial, un modelo `:free` concreto y su inclusión en `OPENROUTER_ALLOWED_MODELS`, separado por comas si hay varios. [Facturación de Groq](https://console.groq.com/docs/billing-faqs) · [Precio máximo de OpenRouter](https://openrouter.ai/docs/guides/routing/provider-selection).
- Crea un directorio privado para `ArtifactStore`. Prepara una imagen local confiable con Python, pytest y dependencias aprobadas. Usa el ID `sha256:` de la imagen y un contexto rootless del usuario con cgroup v2 y systemd. [Requisitos de Docker rootless](https://docs.docker.com/engine/security/rootless/tips/).
- Compón `IsolatedOpenCode` con workspace exclusivo, filtrado de credenciales, salida de red limitada a inferencia aprobada, permisos de herramientas restringidos y control efectivo de procesos. Requiere un verificador de precio de candidatos antes de cualquier construcción. La CLI instalada fue OpenCode v2.5.1 y su ayuda confirmó `run --format json` y `--standalone`. [CLI de OpenCode](https://opencode.ai/docs/cli/).
- El artefacto Python usa `timba.json` con `entrypoint`, `readme`, `tests` y `dependencies`. Declara dependencias por módulo importable. La imagen se prepara aparte y el sandbox se ejecuta sin descargar paquetes.

## Deska y MCP

1. En Deska Desktop 2.9.0 o posterior, abre **Build a panel → Load a folder** y selecciona [deska/community-panel](deska/community-panel). Autoriza el permiso `agent` para las acciones MCP.
2. Registra una descripción pública y guarda la solicitud JSON. Valídala con el comando siguiente. La composición futura de Matu recibirá el mismo modelo mediante `submit_request`.
3. Con un `ProjectState` real exportado por el núcleo, genera el estado público e impórtalo desde el panel. Si se dispone de ellos, pasa `--events`, `--provider`, `--model` y `--usage` para mostrar los datos observados.
4. Usa **Try an action** para comprobar las cuatro acciones con el panel abierto y cerrado. Comprueba el flujo desde una tarea supervisada autorizada. [Prueba del panel](https://www.deska.dev/docs/panel-debugging) · [Acciones de Deska](https://www.deska.dev/docs/panel-mcp).

```bash
.venv/bin/python -m timba.runtime.deska validate-request solicitud.json
.venv/bin/python -m timba.runtime.deska export-status solicitud.json estado-nucleo.json --public-snapshot > estado-panel.json
```

El manifest usa `schema: 1` y `sdk: 8`. La política de Deska impide declarar acceso de red junto con MCP, así que el intercambio es manual y local. Los documentos importados requieren revisión de la persona. La escritura del estado y resultados permanece bajo control del núcleo. Los agentes consultan las proyecciones mediante las acciones de lectura. [Manifest de Deska](https://www.deska.dev/docs/panel-manifest) · [Restricciones de Deska](https://www.deska.dev/docs/panel-sandbox).

## Evidencia, decisiones y límites

| Verificación | Resultado |
| --- | --- |
| Pytest sin servicios externos | 28 aprobadas, 0 fallidas, 2 omitidas por ser opt-in. |
| Node | 2 pruebas aprobadas, 0 fallidas, 0 omitidas. Pytest ejecuta estas mismas comprobaciones como un caso de integración local. |
| Ollama real | `/api/tags` confirmó `qwen3:1.7b`. La prueba de inferencia con un prompt sintético pasó. |
| Docker real | El contexto disponible era `default`. El socket `/var/run/docker.sock` devolvió `permission denied`. El smoke test rootless queda pendiente. |
| OpenCode real | La ayuda de la CLI se comprobó. La ejecución y los eventos se probaron mediante dobles. Faltan el ejecutor aislado y comprobación del catálogo gratuito. |
| Groq y OpenRouter | Adaptadores y fallos probados con dobles HTTP. Falta inferencia real con cuentas gratuitas autorizadas. |
| Deska y MCP reales | Manifest contrastado con el SDK y acciones verificadas con almacenamiento simulado. Falta cargar Dev Mode y comprobar las acciones desde el host Deska. |
| Orquestación | El checkout inspeccionado contiene los contratos de Matu. La composición y la persistencia del orquestador todavía están pendientes. |

Skills aplicadas: Superpowers para selección de skills, encuadre de diseño, TDD y verificación, más `timba-core`, `timba-runtime-integration`, `timba-deska-mcp` y `timba-frontend` del repositorio. La misión provista fijó el diseño y las prioridades para ejecutar de forma autónoma.

La clasificación de datos y la declaración Free de Groq dependen del operador. La inspección de código es heurística y la validación funcional cubre el manifiesto Python y las pruebas declaradas. Las métricas ausentes quedan como desconocidas. El panel guarda hasta ocho solicitudes locales para respetar el límite de llamadas del SDK. Exporta los registros que necesites conservar antes de quitarlos del panel.

## Próximos pasos

1. Verificar Docker rootless con una imagen aprobada y componer el ejecutor aislado de OpenCode.
2. Inyectar los puertos en el orquestador con política de datos y asociación entre solicitud y proyecto.
3. Probar los proveedores gratuitos con datos públicos sintéticos y verificar el manifest y el MCP en Deska Desktop.
