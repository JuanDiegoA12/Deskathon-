# Timba y Desarrollo · Deskathon 2026

El objetivo del equipo es entregar una fábrica autónoma multiagente funcional para la hackatón.

## Puesta en marcha

Requiere Python 3.11 o superior y un entorno POSIX (Linux o macOS). El almacenamiento SQLite y sus bloqueos de ejecución se usan en el mismo equipo, sobre un volumen local.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,serve]'
python -m pytest -q
```

## Interfaz y API local

```bash
TIMBA_DB=timba.sqlite3 python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1
```

Abre `http://127.0.0.1:8000/`. Guarda la solicitud, revisa los recursos y permisos, e inicia la ejecución cuando haya un runtime disponible. La biblioteca conserva proyectos y entregas validadas. Reutilizar una solicitud crea otro proyecto sin copiar sus permisos.

| Método y ruta | Operación |
| --- | --- |
| `GET /runtime` | Indica si el runtime pudo cargarse al iniciar Timba, con un diagnóstico si falta algún requisito, y lista el catálogo permitido. El parámetro opcional `project_id` muestra recursos autorizados para ese proyecto. |
| `GET /projects` | Lista los proyectos recientes de la biblioteca local. |
| `POST /projects` | Guarda `{"brief":"Describir la aplicación","defer_start":true}` y devuelve el UUID. |
| `POST /projects/{id}/start` | Verifica las opciones, guarda los permisos bajo ese UUID y solicita la ejecución. |
| `GET /projects/{id}/execution` | Devuelve las opciones persistidas para reanudar el proyecto con el mismo runtime. |
| `GET /projects/{id}` | Consulta etapa, revisión, fechas, contador de reparaciones y error público. |
| `GET /projects/{id}/events?after=-1&limit=100` | Lee eventos en orden. Usa la última secuencia recibida como próximo `after`. |
| `GET /projects/{id}/result` | Lista referencias aceptadas de un proyecto completado. Devuelve HTTP 409 mientras no haya un resultado válido. |
| `GET /projects/{id}/delivery` | Consulta criterios, comprobaciones y artefactos aprobados con sus descargas disponibles. |
| `GET /projects/{id}/artifacts/{index}` | Descarga por posición dentro del resultado aprobado si el runtime autorizado resuelve la referencia. |
| `POST /projects/{id}/cancel` | Cancela un proyecto activo. Repetir la cancelación devuelve el mismo estado. |

Usa el servidor en la interfaz local. Para acceder desde otra red hace falta una capa de autenticación. Las referencias de artefactos son opacas. Las descargas disponibles se sirven como adjuntos y la apertura de aplicaciones queda deshabilitada hasta contar con un mecanismo de aislamiento.

## CLI

```bash
python -m timba --db timba.sqlite3 create "Crear una conciliación local"
python -m timba --db timba.sqlite3 show ID_DEL_PROYECTO
python -m timba --db timba.sqlite3 events ID_DEL_PROYECTO
python -m timba --db timba.sqlite3 cancel ID_DEL_PROYECTO
```

`result ID_DEL_PROYECTO` devuelve solo artefactos aprobados. Para ejecutar o reanudar, usa `run ID_DEL_PROYECTO --agents tu_modulo:fabrica` con una fábrica instalada de confianza que devuelva un `AgentSet`. `TIMBA_DB` permite compartir el mismo archivo con la API y `--db` prevalece en la CLI.

## Ejecución real y pruebas

La interfaz funciona sin runtime para guardar, consultar o cancelar solicitudes. Para habilitar el inicio, el operador configura:

```bash
TIMBA_RUNTIME_FACTORY=tu_modulo:fabrica TIMBA_DB=timba.sqlite3 \
  python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1
```

La fábrica devuelve [RuntimeBindings](timba/web_runtime.py) con `model`, `search`, `build` y `test` autorizados, un `runtime_id` explícito, las declaraciones `model_is_local` y `runners_are_local` y el catálogo de `public_search_topics`. Puede aportar `resources`, `systems`, `source_reader` y `artifact_resolver`. Cambia el identificador si cambias los proveedores, el catálogo o el espacio de artefactos. La composición web construye el inventario y el conjunto de agentes a partir de los recursos y permisos del proyecto. Si el proceso se interrumpe, reanuda desde su página con las opciones guardadas. La CLI sigue disponible para proyectos de la composición anterior sin reserva web.

El merge local integra los adaptadores de Juan de `feature/juan-core` (`c565708`). La composición web sigue en `timba.web_runtime` y los adaptadores en `timba.runtime`. La fábrica M05 conecta ambos mediante `timba.m05_runtime:create_runtime`. Consulta el [contrato de integración](CONTRACTS.md#integración-web-m04) y el [avance publicado por Juan](https://github.com/JuanDiegoA12/Deskathon-/blob/c565708cf44d53da4cc0ac8b4dbfaac3ac590506/JUAN_PROGRESS.md).

**Privacidad.** Antes de iniciar, selecciona temas públicos del catálogo. Si un puerto es externo, autorízalo para ese UUID y confirma que los insumos son públicos. El backend rechaza enviar proyectos con recursos privados seleccionados o señales de credenciales a puertos externos. Las opciones quedan fijadas a esa ejecución y su runtime. El buscador recibe temas autorizados y términos de categoría, sin el texto original de la solicitud.

**Búsqueda.** Usa `SearxngSearchProvider(endpoint=...)` con el endpoint HTTPS de una instancia autorizada sin costo y con formato JSON habilitado. Elegimos SearXNG porque permite consultar varios motores, mientras que MediaWiki se limita al wiki configurado. Los motores de la instancia pueden recibir las consultas. No hay instancia pública predeterminada. Opcionalmente, `PublicSourceReader(allowed_hosts=(...,))` lee fuentes de hosts exactos permitidos. El lector rechaza redirecciones, valida DNS e IP pública y aplica límites de tamaño y tiempo. Usa una lista vacía si no se autoriza lectura de páginas. [API de SearXNG](https://docs.searxng.org/dev/search_api.html) · [API de búsqueda de MediaWiki](https://www.mediawiki.org/wiki/API:Search)

**Entorno.** Declara archivos individuales en `resources` y sistemas en `systems` de `RuntimeBindings`. La composición inyecta el explorador con el alcance autorizado para cada proyecto. Cada declaración puede limitarse a un UUID de proyecto. La lectura de metadatos requiere seleccionar `csv_header` o `json_schema`. El inventario devuelve identificadores, formatos y nombres o tipos permitidos, sin rutas ni filas.

### SearXNG local con Docker

La API de búsqueda puede usar una instancia propia con JSON habilitado. Desde un directorio de configuración autorizado crea `searxng-config/settings.yml` con:

```yaml
use_default_settings: true
search:
  formats: [html, json]
server:
  limiter: false
  public_instance: false
```

Con Docker Engine rootless 28 o posterior, fija `TIMBA_SEARXNG_IMAGE` a un digest oficial verificado y publica el contenedor en IPv4 de loopback.

```bash
docker run -d --name timba-searxng \
  -p 127.0.0.1:8888:8080 \
  -v "$PWD/searxng-config:/etc/searxng" \
  -v timba-searxng-cache:/var/cache/searxng \
  -e SEARXNG_BASE_URL=http://127.0.0.1:8888/ \
  -e SEARXNG_SECRET="$(openssl rand -hex 32)" \
  "${TIMBA_SEARXNG_IMAGE:?Configura la imagen oficial por digest SHA256}"
```

En la fábrica configura `SearxngSearchProvider("http://127.0.0.1:8888/search", allow_local=True)`. Esa excepción solo admite la IP literal, el puerto explícito y la ruta `/search`. Mantiene el bloqueo de redirecciones y no se aplica al lector de fuentes. Habilita únicamente motores que tengas autorizados y que respeten el presupuesto. Los motores habilitados pueden recibir los temas públicos consultados. [Instalación oficial](https://docs.searxng.org/admin/installation-docker.html#manual-instancing) · [Formatos de búsqueda](https://docs.searxng.org/admin/settings/settings_search.html) · [Puertos en Docker](https://docs.docker.com/engine/network/port-publishing/)

Los mocks viven únicamente en `tests/`. `python -m pytest -q` comprueba el recorrido, las restricciones de red y privacidad mediante fixtures y los flujos HTTP y CLI. Consulta [PROGRESS.md](PROGRESS.md) para ver qué se verificó en esta entrega.

## Arranque del runtime local

```bash
TIMBA_RUNTIME_FACTORY=timba.m05_runtime:create_runtime python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1
```

Juan prepara los servicios y el módulo de despliegue. Desde la raíz del repo, activa el entorno Python de [puesta en marcha](#puesta-en-marcha) y ejecuta las pruebas. Confirma que Docker usa el socket rootless local, que la imagen aprobada está presente, que Ollama tiene el modelo local cargado y la nube desactivada, y que SearXNG acepta consultas públicas en JSON. Configura `FREE_ONLY=true`, `MAX_COST_USD=0`, `OLLAMA_BASE_URL=http://127.0.0.1:11434` y `OLLAMA_MODEL=qwen3:1.7b` para el perfil local. Usa un volumen local para `TIMBA_DB` y el módulo de despliegue de Juan disponible en el entorno Python.

Configura las variables siguientes antes de ejecutar el comando de arranque.

| Variable | Valor requerido |
| --- | --- |
| `TIMBA_M05_RUNTIME_ID` | Identificador de la revisión de esta composición. |
| `TIMBA_M05_ARTIFACT_ROOT` | Directorio privado, exclusivo y existente. |
| `TIMBA_M05_DOCKER_IMAGE` | ID `sha256:…` de una imagen local aprobada con las dependencias de validación. |
| `TIMBA_DOCKER_CONTEXT` | Contexto local rootless. Se comprueban seccomp, cgroup v2 con systemd y límites efectivos. |
| `TIMBA_M05_SEARCH_ENDPOINT` | Instancia SearXNG autorizada. Para localhost configura también `TIMBA_M05_SEARCH_LOOPBACK=true`. |
| `TIMBA_M05_PUBLIC_TOPICS` | Temas públicos autorizados separados por comas. |
| `TIMBA_M05_DEPLOYMENT` | `modulo:funcion` de confianza que devuelve `TrustedDeployment`. |
| `TIMBA_M05_SOURCE_HOSTS` | Lista opcional de hosts públicos exactos separados por comas. |
| `TIMBA_M05_ANALYST_TIMEOUT_SECONDS` | Plazo de inferencia del Analista, 60 s por defecto. |
| `TIMBA_M05_RESEARCHER_TIMEOUT_SECONDS` | Plazo para planificar búsquedas, 60 s por defecto. |
| `TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS` | Plazo de inferencia del Arquitecto local, 180 s por defecto. |

Los plazos son segundos finitos mayores que cero y de hasta 3600. La fábrica comprueba Docker rootless, la imagen, el modelo Ollama y una consulta SearXNG de hasta cinco segundos con el término público fijo `SearXNG`. El adaptador solicita JSON local y mantiene el permiso de inferencia externa desactivado. `TrustedDeployment` aporta un ejecutor de OpenCode aislado, una comprobación de precio vigente y pruebas funcionales aprobadas por el operador. OpenCode recibe autorización externa únicamente cuando coincide la ejecución reservada del proyecto público confirmado. El comprobador debe rechazar todo modelo cuyo precio cero no pueda confirmar. Configurar permisos de herramientas en OpenCode complementa el aislamiento del proceso y la restricción de salida de red. [Permisos oficiales de OpenCode](https://opencode.ai/docs/permissions/)

Abre la interfaz local y consulta la disponibilidad del runtime. Si hay un bloqueo, puedes guardar la solicitud y volver a consultar después de que el operador corrija la causa y reinicie Timba. Con el runtime disponible, selecciona los temas y permisos del proyecto, inicia la ejecución y consulta sus eventos. La entrega muestra los criterios y las comprobaciones. El ZIP se habilita al aprobar el candidato.

Para el primer ATS, vincula `CriterionProbe` y `ProbeCase` al blueprint revisado siguiendo la [guía de aceptación](docs/aceptacion-ats.md). Cada criterio requiere evidencia específica de sus sondas. El recorrido con servicios instalados y el ZIP real quedan pendientes de validar en el equipo de Juan.

## Skills de Codex

Codex busca Skills del repositorio en `.agents/skills/` desde el directorio de trabajo hasta la raíz Git. Una descripción pertinente permite la selección automática. En la app, puedes elegir la Skill si aparece en el selector. Si la sesión no la muestra, pide explícitamente «Lee y aplica `.agents/skills/<nombre>/SKILL.md` para esta tarea». Abre solo ese archivo y sigue sus referencias según lo que necesites.

La disponibilidad de herramientas se comprueba en cada sesión. Una Skill aporta instrucciones y referencias. Los conectores MCP, los plugins y los subagentes requieren que el entorno exponga sus herramientas y los permisos correspondientes.

[Documentación de Skills en Codex](https://learn.chatgpt.com/docs/build-skills) · [Especificación Agent Skills](https://agentskills.io/specification)

## Subagentes de Codex

Los perfiles en `.codex/agents/` son [timba-explorer](.codex/agents/timba-explorer.toml) para localizar código, [timba-researcher](.codex/agents/timba-researcher.toml) para verificar documentación y [timba-reviewer](.codex/agents/timba-reviewer.toml) para revisar cambios. La [configuración de proyecto](.codex/config.toml) fija el límite de subagentes y su esfuerzo predeterminado cuando el cliente carga esa capa. Cada perfil hereda el modelo disponible en la sesión sin fijar un identificador.

Si el cliente ofrece subagentes genéricos pero el rol no aparece, pide al agente principal que lea el `developer_instructions` del TOML correspondiente y lo use para encargar la tarea. Si no hay herramientas de subagentes, el agente principal aplica directamente solo las instrucciones pertinentes del perfil. El límite operativo se mantiene en [AGENTS.md](AGENTS.md).

[Guía de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

Las cinco Skills activas usan el prefijo `timba-`. Las ocho Skills anteriores se conservan en `.agents/retired-skills/` fuera del directorio de descubrimiento.
