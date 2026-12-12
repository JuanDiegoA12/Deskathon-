# Avance de Juan · 11 de diciembre de 2026

## Fase 4C · Evaluación de un modelo local de programación

**Aprobación integral de la prueba de suma.** `qwen2.5-coder:3b` produjo un candidato que pasó la validación técnica y los cinco casos independientes en Docker rootless desde la generación inicial. Se reutilizaron la especificación exacta de la fase 4B y la misma imagen Docker. Los dos modelos se ejecutaron con contexto de 4096 y límite de 1024 tokens de salida. Las ejecuciones fueron en momentos distintos. Este resultado cubre un paquete sintético y queda pendiente medir la capacidad de reparación de Coder.

| Modelo y operación | Tiempo real | Tokens de entrada / salida | Pytest del candidato | Casos independientes | Resultado |
| --- | ---: | ---: | --- | --- | --- |
| `qwen3:1.7b`, generación 4B | 45,07 s | 234 / 287 | 0 de 4 | 5 de 5 | Rechazado por `NameError` en los tests generados |
| `qwen3:1.7b`, reparación 1 | 59,63 s | 561 / 287 | 0 de 4 | No ejecutados | Rechazado. Las cuatro huellas coincidían con las del candidato inicial |
| `qwen3:1.7b`, reparación 2 | 58,42 s | Sin registro | No ejecutado | No ejecutados | Paquete rechazado antes de publicar |
| `qwen2.5-coder:3b`, generación 4C | 108,44 s | 248 / 293 | 1 de 1, con cuatro aserciones | 5 de 5 | Aprobado sin reparaciones |

- **Recursos.** Antes de descargar había unos 5,3 GiB de RAM disponible y 196 GiB libres en disco. Se descargó solo el modelo Coder 3.09B en Q4_K_M de 1,9 GB y se conservó `qwen3:1.7b`. El pico comunicado por `/api/ps` fue 2 168 360 795 bytes para Coder y 1 886 629 395 bytes para Qwen3, 0 bytes de VRAM en ambos. La medida corresponde al tamaño del modelo cargado que reporta Ollama. [Ficha oficial](https://ollama.com/library/qwen2.5-coder:3b)
- **Ejecución.** Una solicitud real a Ollama en loopback con `FREE_ONLY=true` y `MAX_COST_USD=0`. Costo de API USD 0. `Validator` ejecutó pytest en 2,17 s. El test generado importó `sumar` y cubrió positivos, negativos, cero y decimales. La sonda del operador comprobó cinco entradas diferentes y verificó 1 CPU, 512 MiB, 64 procesos, UID 65534, seccomp, solo loopback y raíz y workspace en solo lectura. La sonda versionada pasó al repetirla sobre el mismo artefacto.
- **Diagnóstico de reparación.** El resumen de pytest de `Validator` informa el fallo de las pruebas. Por sí solo carece del archivo, del tipo de error y de la causa. El contrato transmite `repair.checks` al modelo. En 4B se aprovechó ese campo para indicar `test_suma.py`, `NameError` y la omisión del import de `sumar`. La primera reparación devolvió los mismos bytes. Ahora el adaptador registra la operación, el modelo y la referencia previa cuando el paquete completo es idéntico, devuelve `INVALID_OUTPUT` y evita publicar el duplicado. La regresión reproduce ese resultado. Coder no necesitó reparaciones ni generó errores.
- **Procedencia.** El proyecto es `5dc3c05f-76d3-436f-9c11-15fb9b9a9216` y el candidato es `2e885d0e-de5e-4926-8b6b-2aceb52274c7`. En `~/.local/share/timba/artifacts/` se conserva `.fase4c-5dc3c05f-76d3-436f-9c11-15fb9b9a9216.json` con la petición, la respuesta, las métricas y las observaciones. El workspace recuperado por `ArtifactStore` contiene `suma.py`, `test_suma.py`, `README.md` y el manifiesto `timba.json` que el adaptador creó a partir del JSON del modelo. El comprobante privado `.ollama-2e885d0e-de5e-4926-8b6b-2aceb52274c7.json`, en la carpeta del proyecto, identifica el modelo y guarda las huellas SHA-256 de los archivos.
- **Configuración.** Selecciona Coder con `OLLAMA_MODEL=qwen2.5-coder:3b` y usa el mismo comando de operación local de la fase 4B. El adaptador verifica su huella completa `f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225` antes de inferir y evita reutilizar una operación publicada por el otro modelo. El respaldo mantiene selección explícita y OpenCode sigue como motor principal.
- **Regresión.** 320 pruebas Python aprobadas, tres opt-in omitidas por defecto, una advertencia de deprecación de Starlette y dos pruebas JavaScript aprobadas. La sonda opt-in del candidato se ejecutó por separado y pasó.

## Fase 4B · Motor local de desarrollo con Ollama

### Viabilidad y resultado real

El adaptador produjo un módulo Python pequeño con `qwen3:1.7b` a través de Ollama 0.40.21 en loopback. La función generada pasó cinco observaciones independientes dentro de Docker. El modelo no consiguió dejar un candidato con su suite propia aprobada en la generación inicial y las dos reparaciones autorizadas. El respaldo queda disponible para selección explícita y pruebas guiadas. Esta evidencia no acredita su uso como respaldo autónomo de la fábrica.

| Operación | Resultado | Tiempo de construcción | Tokens de entrada / salida |
| --- | --- | ---: | ---: |
| Generación inicial | Cuatro archivos recuperados. Pytest ejecutó cuatro casos y los cuatro fallaron por `NameError` porque `test_suma.py` omitió importar `sumar`. | 45,07 s | 234 / 287 |
| Reparación 1 | Recuperó los mismos cuatro archivos con las mismas huellas SHA-256. Pytest volvió a registrar cuatro fallos. | 59,63 s | 561 / 287 |
| Reparación 2 | La salida fue rechazada por la validación del paquete antes de escribir un candidato. | 58,42 s | Sin registro |
| Sonda del operador | Cinco casos aprobados sobre `suma.py` del candidato inicial, en Docker rootless. Comprobó enteros, negativos, cero y decimales. | — | — |

`/api/ps` reportó hasta 1 886 629 395 bytes del modelo, con 0 bytes en VRAM. Esa es la memoria reportada para el modelo, no el RSS total del servicio. Docker aplicó 1 CPU, 512 MiB, 64 procesos, UID 65534, seccomp, solo loopback y montaje de solo lectura durante la sonda. El presupuesto de API fue USD 0. Las llamadas de inferencia se dirigieron solo a Ollama local. No se descargaron modelos ni se inició la demo ATS.

- Proyecto de prueba `9f627138-4423-49eb-817e-759cbcc1465d`. Candidato inicial `d74f64ba-2c36-495b-a000-e7179eede435`. Primera reparación `6b450bdf-63f5-46d1-ac52-6614303027b0`.
- En `~/.local/share/timba/artifacts/` quedan los dos candidatos, los registros `.ollama-<operación>.json` dentro de su carpeta de proyecto y cuatro archivos de evidencia `.fase4b-9f627138-4423-49eb-817e-759cbcc1465d*.json`. Cada candidato contiene `suma.py`, `test_suma.py`, `README.md` y `timba.json`.

### Implementación y selección explícita

- [`OllamaBuildRunner`](timba/runtime/local_builder.py) conserva `BuildRunner.build(BuildRequest) → BuildResponse`. Reutiliza el transporte Ollama, el manifiesto Python, `ArtifactStore` y la validación en Docker. La selección explícita se hace con la CLI del módulo o inyectando `OllamaBuildRunner.from_env(store)`. El runtime M05 mantiene OpenCode como motor principal.
- Valida el digest local aprobado `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7` antes de inferir. El paquete JSON se valida con Pydantic, límites de ruta y tamaño, comprobación de credenciales reconocibles y referencias de manifiesto. El límite es de ocho archivos generados más `timba.json`, 16 KiB por archivo, 32 KiB por paquete, 6 KB de contexto serializado, 1024 tokens de salida y hasta 300 s por construcción. Múltiples archivos se publican juntos, con hashes, modelo, métricas y registro de procedencia fuera del workspace que lee Docker. [API de Ollama y salida estructurada](https://docs.ollama.com/api/chat)
- La composición M05 reserva el runtime y los permisos por UUID y usa un adaptador específico de OpenCode. Para habilitar el motor local en el orquestador, el núcleo puede inyectar el `BuildRunner` local mediante `RuntimeBindings` con `runners_are_local=True`, un `runtime_id` propio, verificación de cobertura y el validador independiente vigente. Un fallback automático requeriría acordar una política persistida para fallos de disponibilidad o cuota, permitir como máximo un cambio a local por operación sin candidato y conservar la autorización, cancelación y el límite de reparaciones. Quedó deshabilitado en esta fase.

### Operación local

Prepara un `BuildRequest` JSON con `project_id` y `operation_id` UUID, `specification` y, para una reparación, la referencia en `previous_artifacts`. Usa un directorio privado existente.

```bash
export FREE_ONLY=true MAX_COST_USD=0
export OLLAMA_BASE_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen3:1.7b
export TIMBA_M05_ARTIFACT_ROOT="$HOME/.local/share/timba/artifacts"
.venv/bin/python -m timba.runtime.local_builder solicitud-build.json
```

El comando devuelve referencias y procedencia. Recupéralas con `ArtifactStore.resolve(project_id, ref)`. Ejecuta las pruebas del candidato mediante `Validator(store, DockerSandbox(...)).test(TestRequest(...))`. Para repetir las cinco observaciones independientes del candidato ya generado, usa la imagen aprobada. El comando siguiente no hace inferencia.

```bash
TIMBA_DOCKER_CONTEXT=rootless \
TIMBA_TEST_DOCKER_IMAGE=sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390 \
TIMBA_TEST_LOCAL_SUM_PROJECT=9f627138-4423-49eb-817e-759cbcc1465d \
TIMBA_TEST_LOCAL_SUM_REF=d74f64ba-2c36-495b-a000-e7179eede435 \
.venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k trusted_observations
```

### Archivos y regresión

- Nuevo [adaptador local](timba/runtime/local_builder.py) y [pruebas del adaptador](tests/test_juan_local_builder.py). Se amplió [el transporte Ollama](timba/runtime/models.py) para aceptar un esquema JSON local y [la prueba opt-in](tests/test_juan_runtime_integration.py) para verificar la suma de forma independiente. Se actualizaron `PROGRESS.md` y este informe.
- **318 pruebas Python aprobadas, 0 fallidas y 3 opt-in omitidas** en la suite general. La prueba opt-in de las cinco observaciones pasó por separado con el candidato de Ollama en Docker. Pasaron las dos pruebas JavaScript. Se conserva la advertencia de deprecación de Starlette TestClient.
- Trabajo iniciado en `c0c3cac` de `feature/juan-core`. Se aplicó `timba-runtime-integration` y Superpowers para TDD, diagnóstico y verificación.

---

## Fase 4 · Prueba real del motor aislado

### Resultado

El 11 de diciembre de 2026 a las 20:34, hora de Bogotá, el runner inició una prueba real con `opencode/big-pickle`. La solicitud pública sintética pedía `suma.py` con `sumar(a, b)`, las pruebas `test_suma.py`, un README y el manifiesto `timba.json`. El cliente nativo emitió `step_start` y recibió HTTP **429** `provider.free-limit`. Timba registró `quota_exhausted` y la operación terminó con código 1 del proceso nativo. El proveedor indicó `retryAfterMs: 80818000` (22 h 26 min 58 s). Se realizó una sola ejecución de generación.

El almacén del proyecto de prueba quedó vacío. No hubo referencias de artefactos, código generado, ejecución de pytest del candidato ni reparación. La tarifa cero se confirmó en el catálogo oficial antes de enviar la solicitud. El error no reportó tokens ni costo de la ejecución. El runtime conservó `FREE_ONLY=true` y `MAX_COST_USD=0`. [Catálogo oficial de OpenCode](https://opencode.ai/docs/console/api/models/)

- Revisión probada en `feature/juan-core`: `4e61fcc6d0df5b930b620d47a922bae88f69c607`.
- Proyecto de prueba `a2b8c2cf-625f-4316-9259-3efe289a083d`. Operación de construcción `ce14dd9b-4ac4-44e1-8d17-3479b14e06fb`.
- Evidencia local `~/.local/share/timba/artifacts/.fase4-a2b8c2cf-625f-4316-9259-3efe289a083d.json`.

### Aislamiento comprobado

- OpenCode v2.5.1 coincidió con el SHA-256 aprobado `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`.
- Docker Engine 29.10.2 operó en contexto `rootless`, con systemd, cgroup v2, seccomp y la imagen aprobada `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`.
- La sonda del contenedor de validación observó UID 65534, 1 CPU, 512 MiB, 64 procesos, swap 0, capacidades efectivas 0, `no_new_privs`, raíz y workspace de solo lectura, solo la interfaz `lo` y ausencia del socket Docker. La imagen contenía pytest 8.4.2.

### Corrección y verificación

- La revisión de permisos reprodujo que `umask 077` dejaba la política temporal de OpenCode en `0600`, ilegible para UID 65534. El ejecutor la prepara en `0444` dentro de un directorio privado `0700` y conserva el bind mount de solo lectura. El worker bloquea el arranque si el archivo no se puede leer como JSON desde ese montaje. El preflight corregido pasó en el Docker rootless real con `umask 077` y sin otra inferencia. Cambios en [opencode_docker.py](timba/runtime/opencode_docker.py), [opencode_worker.py](timba/runtime/opencode_worker.py) y [test_juan_deployment.py](tests/test_juan_deployment.py).
- **Regresión del repositorio:** 288 pruebas Python aprobadas, 0 fallidas, 2 opt-in omitidas y una advertencia de Starlette TestClient. Las dos pruebas JavaScript del panel pasaron. Estos resultados verifican el repositorio y son independientes de la prueba bloqueada de generación.
- El siguiente intento queda pendiente de cuota gratuita disponible. Debe repetir la suma sintética, recuperar los archivos por `ArtifactStore.resolve` y ejecutar los tests con `Validator` dentro de Docker. También queda pendiente observar el uso real de las herramientas de escritura con la política corregida. La demostración ATS no se inició.

---

## Fase 3 · Vínculo persistente entre Deska y Timba

### Cambios y decisiones

- La CLI del núcleo `python -m timba show` devuelve `ProjectStatus`: incluye `execution_requested` y omite los resultados y artefactos internos. El puente lee el `ProjectState` validado y los eventos desde la misma SQLite de Timba. La exportación ya no requiere un volcado de `show` ni correcciones manuales.
- La tabla `deska_requests` guarda un vínculo único por solicitud y por proyecto. El alta del proyecto en cola, su evento inicial y el vínculo se confirman en una sola transacción. El puente reutiliza la transacción y la validación del almacenamiento existente. Inserta el estado inicial dentro de esa transacción porque `SQLiteStore.create()` inicia la suya. La API, el orquestador y sus contratos conservan sus interfaces.
- Reimportar el mismo UUID y texto devuelve el proyecto vinculado, incluso tras reabrir la base. Un texto distinto con el mismo UUID, un intento de reasignar el vínculo o un proyecto asociado a otra solicitud producen un error. Los proyectos antiguos solo se vinculan mediante un UUID explícito y un texto coincidente.
- El formato de salida conserva `schema: 1`. La proyección incluye la revisión real, el código de error, el resultado de validación y referencias opacas de entregas aceptadas. Excluye texto de la solicitud, resultados internos, mensajes de error, detalles de eventos y credenciales reconocibles. Bloquea la exportación si la ejecución reservó recursos privados. Los campos de consumo quedan vacíos cuando el puente no dispone de métricas persistidas.
- Archivos de esta fase: [adaptador Python](timba/runtime/deska.py), [pruebas del puente](tests/test_juan_deska_sqlite.py), [PROGRESS.md](PROGRESS.md) y este informe.

### Operación desde la raíz del checkout

Indica la misma base SQLite que usas en Timba. Si omites `--db`, la CLI usa `TIMBA_DB` o `timba.sqlite3`. El archivo de solicitud debe venir del panel y declarar contenido público. El alta crea un proyecto en cola sin reservar su ejecución ni iniciar la generación.

```bash
TIMBA_DESKA_DB="$HOME/.local/share/timba/demo.sqlite3"
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" import-request solicitud.json
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" show-project UUID_DE_SOLICITUD
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" export-status UUID_DE_SOLICITUD --public-snapshot > estado-panel.json
```

Usa el valor `request_id` del primer comando para consultar y exportar. Abre `estado-panel.json` con **Importar estado de Timba**. El panel exige que una actualización tenga una revisión superior a la última importada.

Si el panel ya muestra un proyecto de la prueba manual anterior, registra primero su UUID explícito en la misma base para mantener el vínculo que ese panel conoce.

```bash
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" import-request solicitud.json --project-id UUID_DEL_PROYECTO_EXISTENTE
```

### Comprobaciones y límites

- Pytest completo con las integraciones de servicios desactivadas. **287 aprobadas, 0 fallidas, 2 omitidas** (Ollama y Docker opt-in) y una advertencia de deprecación de Starlette TestClient. Las nueve regresiones nuevas cubren concurrencia, rollback, reinicio, conflictos, estados completos, privacidad y la proyección compatible. La CLI se comprobó también en procesos independientes sobre una SQLite temporal.
- Node aprobó dos pruebas del panel y la comprobación de sintaxis. Las cuatro acciones MCP procesaron en una prueba local un snapshot real del adaptador con almacenamiento simulado. Las pruebas en Deska Desktop y la invocación de `read_status` desde OpenCode corresponden a la evidencia manual reportada por Juan. No se repitieron en esta sesión.
- El panel SDK 8 conserva el intercambio explícito de archivos con permiso `agent`. Esa configuración no admite acceso directo a hosts de red. Su lista de etapas aún no incluye `analyzing`. La consulta local muestra esa etapa y la exportación se rechaza mientras está activa. Las proyecciones posteriores incluyen hasta 25 eventos recientes compatibles; los eventos de análisis permanecen en SQLite. Añadir esa etapa al panel requiere una fase con cambios de interfaz autorizados. [MCP de Deska](https://www.deska.dev/docs/panel-mcp)
- Se partió de `4e0bc038316d233565d02a72c2a88c72a0214929` en `feature/juan-core`. Se usaron Superpowers para diagnóstico, TDD y verificación y las skills locales `timba-deska-mcp` y `timba-core`. La verificación usó datos sintéticos locales, sin proveedores externos ni generación de OpenCode.

---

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
| `deska.submit_request(path, intake)` | Valida el JSON público. `SQLiteDeskaIntake` guarda el vínculo persistente en la misma base que Timba y deduplica el UUID. |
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

En Deska Desktop abre **Build a panel → Load a folder** y selecciona [deska/community-panel](deska/community-panel). Autoriza `agent` para las acciones MCP. Usa el [flujo de fase 3](#operación-desde-la-raíz-del-checkout) para registrar la solicitud, exportar el estado de SQLite e importarlo en el panel. Para comprobar las cuatro acciones desde el escritorio, usa **Try an action** con el panel abierto y cerrado y una tarea supervisada autorizada. [Prueba del panel](https://www.deska.dev/docs/panel-debugging) · [Acciones de Deska](https://www.deska.dev/docs/panel-mcp)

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
