# Timba y Desarrollo · Deskathon 2026

Timba convierte solicitudes escritas en lenguaje cotidiano en herramientas para tareas de tributación, contabilidad y auditoría.

**Aclaración sobre los contribuyentes.** El proyecto tiene dos integrantes: Matu (`mateocumbe-jpg`) y Juan (`JuanDiegoA12`). La cuenta `@timba` apareció por error entre los contribuyentes debido a una atribución accidental. Esa persona no participó en el desarrollo. **Timba** es el nombre de la aplicación.

## Descargar Timba

Elige el instalador para tu equipo Intel o AMD de 64 bits. Descárgalo, ábrelo y sigue los pasos de instalación.

| Sistema | Instalador |
| --- | --- |
| Windows 10 u 11 | [Descargar para Windows (.exe)](https://github.com/JuanDiegoA12/Deskathon-/releases/download/deskathon-2026-x64/Timba-Windows-x64.exe) |
| Ubuntu, Linux Mint o Debian | [Descargar el paquete .deb](https://github.com/JuanDiegoA12/Deskathon-/releases/download/deskathon-2026-x64/Timba-Linux-amd64.deb) |
| Fedora u openSUSE | [Descargar el paquete .rpm](https://github.com/JuanDiegoA12/Deskathon-/releases/download/deskathon-2026-x64/Timba-Fedora-openSUSE-x86_64.rpm) |
| Arch Linux o Manjaro | [Descargar el paquete .pkg.tar.zst](https://github.com/JuanDiegoA12/Deskathon-/releases/download/deskathon-2026-x64/Timba-Arch-Manjaro-x86_64.pkg.tar.zst) |

La primera preparación requiere internet, virtualización habilitada y 8 GB de RAM disponibles para el entorno. [Ver la publicación y las huellas SHA-256](https://github.com/JuanDiegoA12/Deskathon-/releases/tag/deskathon-2026-x64).

## Entrar a Timba con el instalador

1. Abre **Timba** desde el menú de aplicaciones de Linux o desde **Inicio → Timba** en Windows. En el primer arranque, espera a que termine la preparación.
2. Timba genera el token de este arranque y abre una ventana titulada **Copia tu clave de acceso y pégala en Timba**. Selecciona la clave completa y cópiala.
3. En el navegador que se abre dentro del escritorio de Timba, pega la clave en **Acceso a Timba** y entra. En cada nuevo arranque usa la clave que aparezca en esa sesión.

También puedes iniciar la aplicación instalada desde una terminal. En Linux ejecuta:

```bash
timba-portable
```

En Windows de 64 bits, desde PowerShell y con la ruta de instalación predeterminada:

```powershell
& "$env:ProgramW6432\Timba\Timba.exe"
```

Consulta los requisitos y el paquete de tu sistema en la [guía de instalación](packaging/portable/README.md).

## Puesta en marcha

Requiere Python 3.11 o superior y un entorno POSIX (Linux o macOS). El almacenamiento SQLite y sus bloqueos de ejecución se usan en el mismo equipo, sobre un volumen local.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,serve]'
python -m pytest -q
```

## Interfaz y API local

Desde la raíz del repositorio, con el entorno Python del apartado anterior activado, genera primero la clave para tu sesión de desarrollo. Ejecuta estos comandos en una terminal privada y copia el token que aparece:

```bash
TIMBA_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export TIMBA_API_TOKEN
printf '%s\n' "$TIMBA_API_TOKEN"
```

Inicia Timba en **esa misma terminal** y déjala abierta mientras uses la aplicación:

```bash
TIMBA_PROFILE=local TIMBA_DB=timba.sqlite3 python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1 --port 8000 --no-proxy-headers --limit-concurrency 16
```

Abre [Timba en este equipo](http://127.0.0.1:8000/), pega el token y entra. Pulsa Ctrl+C en la terminal cuando quieras detener el servidor. Este comando abre la interfaz y la API local. Para arrancar **la demo completa en un equipo Fedora ya preparado**, cierra antes el servidor de desarrollo con Ctrl+C. Desde la raíz del repositorio, con la imagen de sandbox aprobada y los servicios instalados, ejecuta:

```bash
TIMBA_M05_DOCKER_IMAGE="$(docker --context "${TIMBA_DOCKER_CONTEXT:-rootless}" image inspect \
  --format '{{.Id}}' timba-sandbox:local)" bash scripts/demo_fase6.sh
```

Cuando veas **Preflight aprobado**, abre el archivo privado `token` cuya ruta aparece en la terminal. Copia la clave de ese arranque y pégala en la pantalla de acceso. [Preparación y comprobaciones de la demo](docs/DEMO.md#arranque-en-fedora).

Guarda la solicitud, revisa los recursos y permisos, e inicia la ejecución cuando haya un runtime disponible. La biblioteca conserva proyectos y entregas validadas. Reutilizar una solicitud crea otro proyecto sin copiar sus permisos.

| Método y ruta | Operación |
| --- | --- |
| `GET /runtime` | Indica si el runtime pudo cargarse al iniciar Timba, con un diagnóstico si falta algún requisito, y lista el catálogo permitido. El parámetro opcional `project_id` muestra recursos autorizados para ese proyecto. |
| `GET /projects` | Lista los proyectos recientes de la biblioteca local. |
| `POST /projects` | Guarda `{"brief":"Describir la aplicación","defer_start":true}` y devuelve el UUID. |
| `POST /projects/{id}/start` | Verifica las opciones, guarda los permisos bajo ese UUID y solicita la ejecución. |
| `GET /projects/{id}/execution` | Devuelve las opciones persistidas para reanudar el proyecto con el mismo runtime. |
| `GET /projects/{id}` | Consulta etapa, revisión, fechas, contador de reparaciones y error público. |
| `GET /projects/{id}/events?after=-1&limit=100` | Lee eventos en orden. Usa la última secuencia recibida como próximo `after`. |
| `GET /projects/{id}/findings` | Muestra fuentes, diseño registrado y hallazgos visibles del proyecto. |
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

### Entrega a Juan · M10

Usa la revisión publicada de `feature/matu-core` que incluya M10 y registra su SHA con `git rev-parse HEAD`. Juan es responsable de toda la infraestructura de ejecución y su operación. El núcleo conserva los cuatro puertos públicos de [CONTRACTS.md](CONTRACTS.md#integración-local-m05). La composición de confianza mantiene la firma de `TrustedDeployment` y acepta sondas vinculadas por ID estable. Antes de habilitar la demo, revisa [el catálogo y las observaciones ATS](docs/aceptacion-ats.md) y carga `ats_probes()` desde el checkout en el módulo de despliegue. Los valores esperados residen en el entorno de validación de Juan.

**Configuración.** Activa el entorno Python del proyecto y configura el proceso desde raíz del repositorio. Usa el perfil local y el presupuesto de USD 0.

| Variable | Valor o requisito |
| --- | --- |
| `TIMBA_RUNTIME_FACTORY` | `timba.m05_runtime:create_runtime`. |
| `TIMBA_API_TOKEN` | Secreto URL-safe obligatorio para la API local. |
| `TIMBA_DB` | Archivo SQLite privado sobre un volumen local. Usa una base dedicada para la demo. |
| `TIMBA_M05_RUNTIME_ID` | Identificador de esta configuración. Usa uno nuevo si cambian las sondas o la ubicación de artefactos. |
| `TIMBA_M05_ARTIFACT_ROOT` | Directorio privado, exclusivo y existente. |
| `TIMBA_M05_DOCKER_IMAGE` | ID local `sha256:…` de la imagen aprobada con Python y las dependencias de validación. |
| `TIMBA_DOCKER_CONTEXT` | Contexto Docker rootless local con seccomp y cgroup v2 con systemd y límites efectivos. |
| `TIMBA_M05_SEARCH_ENDPOINT` | SearXNG autorizado con búsqueda JSON, por ejemplo `http://127.0.0.1:8888/search`. Para esa URL, configura `TIMBA_M05_SEARCH_LOOPBACK=true`. |
| `TIMBA_M05_PUBLIC_TOPICS` | Temas públicos autorizados, separados por comas. |
| `TIMBA_M05_SOURCE_HOSTS` | Hosts públicos exactos que el lector puede consultar, separados por comas. |
| `TIMBA_M05_DEPLOYMENT` | `modulo:funcion` de Juan con ejecutor de OpenCode aislado, comprobador de precio cero y sondas autorizadas. Debe rechazar modelos cuyo precio cero no pueda confirmar. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Perfil local `http://127.0.0.1:11434`, `qwen3:1.7b` y nube desactivada en el servicio. |
| `FREE_ONLY`, `MAX_COST_USD` | `true` y `0`. |
| `TIMBA_M05_ANALYST_TIMEOUT_SECONDS`, `TIMBA_M05_RESEARCHER_TIMEOUT_SECONDS`, `TIMBA_M05_ARCHITECT_TIMEOUT_SECONDS` | Límites opcionales. Valores por defecto de 60, 60 y 180 segundos. Rango mayor que cero y hasta 3600. |

**Disponibilidad y arranque.** Comprueba aislamiento y recursos del daemon, la presencia de la imagen, el modelo en Ollama y la respuesta JSON de búsqueda. Las dos pruebas opt-in verifican inferencia local y aislamiento con la imagen aprobada.

```bash
docker --context "${TIMBA_DOCKER_CONTEXT:-rootless}" info
docker --context "${TIMBA_DOCKER_CONTEXT:-rootless}" image inspect "$TIMBA_M05_DOCKER_IMAGE" --format '{{.Id}}'
curl -fsS --max-time 5 "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}/api/tags"
curl -fsS --max-time 5 --data-urlencode 'q=SearXNG' --data-urlencode 'format=json' "$TIMBA_M05_SEARCH_ENDPOINT"
TIMBA_TEST_OLLAMA=1 TIMBA_TEST_DOCKER_IMAGE="$TIMBA_M05_DOCKER_IMAGE"   python -m pytest -q tests/test_juan_runtime_integration.py
TIMBA_RUNTIME_FACTORY=timba.m05_runtime:create_runtime   python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1 --no-proxy-headers --limit-concurrency 16
```

Desde la interfaz autenticada consulta la disponibilidad. Para consultar `/runtime` por API, envía el Bearer según la [guía de seguridad](docs/SECURITY.md). Comprueba `available` y `downloads`. Si falta un requisito, la API devuelve un código `reason` y una acción. Corrige la causa y reinicia Timba. La disponibilidad se comprueba al cargar la fábrica. La capacidad efectiva de OpenCode debe verificarse durante la primera ejecución aislada autorizada.

#### Checklist de primera ejecución

- [ ] Desde el checkout, carga `ats_probes()` en `TrustedDeployment`. Confirma OpenCode aislado, comprobación vigente de precio cero, Ollama local y SearXNG con búsqueda JSON.
- [ ] Ejecuta los smoke tests de Ollama y Docker rootless. Comprueba además `python -I -m pytest --version` dentro del sandbox de validación usando la imagen aprobada. La disponibilidad de `/runtime` solo acredita las comprobaciones de arranque.
- [ ] En la interfaz, pega la solicitud del [guion ATS](docs/DEMO.md#solicitud-para-pegar), guarda el UUID, selecciona temas públicos y deja los recursos sin seleccionar para el ejecutor externo. Confirma que el insumo es público y autoriza OpenCode para ese proyecto.
- [ ] Verifica el diseño `cli`, el criterio `ATS_RECONCILIACION` y los dos casos válidos y el rechazo de entrada inválida del [oráculo sintético](docs/aceptacion-ats.md). Los demás formatos necesitan sus propias sondas y observaciones de confianza. Ante una interrupción con el proyecto activo, reanuda con la reserva y el runtime originales. Si queda en estado terminal, revisa el motivo y reutiliza el texto en otro borrador cuando corresponda.
- [ ] Si el proyecto completa, descarga el ZIP desde la interfaz. Revisa el README indicado en `timba.json` y comprueba su ejemplo en un entorno aislado autorizado. Conserva SHA de Git y del ZIP, ID de imagen, UUID, estado, diseño, eventos y resultados de las sondas.

## Skills de Codex

Codex busca Skills del repositorio en `.agents/skills/` desde el directorio de trabajo hasta la raíz Git. Una descripción pertinente permite la selección automática. En la app, puedes elegir la Skill si aparece en el selector. Si la sesión no la muestra, pide explícitamente «Lee y aplica `.agents/skills/<nombre>/SKILL.md` para esta tarea». Abre solo ese archivo y sigue sus referencias según lo que necesites.

La disponibilidad de herramientas se comprueba en cada sesión. Una Skill aporta instrucciones y referencias. Los conectores MCP, los plugins y los subagentes requieren que el entorno exponga sus herramientas y los permisos correspondientes.

[Documentación de Skills en Codex](https://learn.chatgpt.com/docs/build-skills) · [Especificación Agent Skills](https://agentskills.io/specification)

## Subagentes de Codex

Los perfiles en `.codex/agents/` son [timba-explorer](.codex/agents/timba-explorer.toml) para localizar código, [timba-researcher](.codex/agents/timba-researcher.toml) para verificar documentación y [timba-reviewer](.codex/agents/timba-reviewer.toml) para revisar cambios. La [configuración de proyecto](.codex/config.toml) fija el límite de subagentes y su esfuerzo predeterminado cuando el cliente carga esa capa. Cada perfil hereda el modelo disponible en la sesión sin fijar un identificador.

Si el cliente ofrece subagentes genéricos pero el rol no aparece, pide al agente principal que lea el `developer_instructions` del TOML correspondiente y lo use para encargar la tarea. Si no hay herramientas de subagentes, el agente principal aplica directamente solo las instrucciones pertinentes del perfil. El límite operativo se mantiene en [AGENTS.md](AGENTS.md).

[Guía de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

Las cinco Skills activas usan el prefijo `timba-`. Las ocho Skills anteriores se conservan en `.agents/retired-skills/` fuera del directorio de descubrimiento.

## Usuarios individuales en loopback

Usa una base dedicada. `TIMBA_PROFILE=local` conserva el acceso de M10 con `TIMBA_API_TOKEN`. Para activar el perfil multiusuario, crea una identidad administrativa local.

```bash
export TIMBA_PROFILE=multiuser
export TIMBA_DB="$PWD/timba-multiuser.sqlite3"
python -m timba bootstrap-admin administrador
```

Guarda la credencial emitida en un lugar privado. Para gestionar cuentas, configura `TIMBA_USER_TOKEN` en la terminal administrativa sin exponer su contenido. Usa `identity-create <nombre>`, `identity-rotate <uuid>` o `identity-revoke <uuid>`. En una base migrada, revisa `legacy-list` y usa `assign-legacy <proyecto> <propietario>` para cada asignación expresa. Arranca la API con los límites del perfil local y entra con la credencial individual. Para el primer ensayo real, sigue el [procedimiento de integración](docs/DEMO.md#primera-demostración-integrada).
