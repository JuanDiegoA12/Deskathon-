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

## API local

```bash
TIMBA_DB=timba.sqlite3 python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1
```

| Método y ruta | Operación |
| --- | --- |
| `POST /projects` | Crea un proyecto con `{"brief":"Describir la aplicación"}` y devuelve su UUID y estado. |
| `GET /projects/{id}` | Consulta etapa, revisión, fechas, contador de reparaciones y error público. |
| `GET /projects/{id}/events?after=-1&limit=100` | Lee eventos en orden. Usa la última secuencia recibida como próximo `after`. |
| `GET /projects/{id}/result` | Lista referencias aceptadas de un proyecto completado. Devuelve HTTP 409 mientras no haya un resultado válido. |
| `POST /projects/{id}/cancel` | Cancela un proyecto activo. Repetir la cancelación devuelve el mismo estado. |

Usa el servidor en la interfaz local. Esta versión no incluye autenticación para exponer la API a otras redes. Las referencias de artefactos son opacas y la API no descarga ni ejecuta archivos.

## CLI

```bash
python -m timba --db timba.sqlite3 create "Crear una conciliación local"
python -m timba --db timba.sqlite3 show ID_DEL_PROYECTO
python -m timba --db timba.sqlite3 events ID_DEL_PROYECTO
python -m timba --db timba.sqlite3 cancel ID_DEL_PROYECTO
```

`result ID_DEL_PROYECTO` devuelve solo artefactos aprobados. Para ejecutar o reanudar, usa `run ID_DEL_PROYECTO --agents tu_modulo:fabrica` con una fábrica instalada de confianza que devuelva un `AgentSet`. `TIMBA_DB` permite compartir el mismo archivo con la API y `--db` prevalece en la CLI.

## Ejecución real y pruebas

La API predeterminada guarda solicitudes en cola. Configura los cinco agentes concretos mediante [create_specialized_agents](timba/specialized.py) en una fábrica local de confianza. Pasa las implementaciones de `ModelProvider`, `BuildRunner` y `TestRunner` del runtime autorizado de Juan, además del buscador. Usa la fábrica con `run ID_DEL_PROYECTO --agents tu_modulo:fabrica` o integra `create_app(store, orchestrator=...)` para iniciar el flujo desde HTTP.

**Privacidad.** Declara `PrivacyPolicy(model_is_local=True, runners_are_local=True, public_search_topics=("conciliación contable",))` solamente si comprobaste que el modelo y los ejecutores son locales y que el tema está autorizado para búsqueda pública. Los valores por defecto bloquean proveedores sin clasificar. Para datos públicos aprobados explícitamente, `external_model_projects` y `external_runner_projects` autorizan por separado los UUID de esos proyectos. Mantén ambas listas vacías para proyectos privados. El buscador recibe temas públicos exactos y términos de categoría, sin el texto original del proyecto.

**Búsqueda.** Usa `SearxngSearchProvider(endpoint=...)` con el endpoint HTTPS de una instancia autorizada sin costo y con formato JSON habilitado. Elegimos SearXNG porque permite consultar varios motores, mientras que MediaWiki se limita al wiki configurado. Los motores de la instancia pueden recibir las consultas. No hay instancia pública predeterminada. Opcionalmente, `PublicSourceReader(allowed_hosts=(...,))` lee fuentes de hosts exactos permitidos. El lector rechaza redirecciones, valida DNS e IP pública y aplica límites de tamaño y tiempo. Usa una lista vacía si no se autoriza lectura de páginas. [API de SearXNG](https://docs.searxng.org/dev/search_api.html) · [API de búsqueda de MediaWiki](https://www.mediawiki.org/wiki/API:Search)

**Entorno.** Inyecta `EnvironmentExplorer(resources=..., systems=...)` con archivos individuales y sistemas explícitamente autorizados. Cada declaración puede limitarse a un UUID de proyecto. La lectura de metadatos requiere seleccionar `csv_header` o `json_schema`. El inventario devuelve identificadores, formatos y nombres o tipos permitidos, sin rutas ni filas.

Los mocks viven únicamente en `tests/`. `python -m pytest -q` comprueba el recorrido, las restricciones de red y privacidad mediante fixtures y los flujos HTTP y CLI. Consulta [PROGRESS.md](PROGRESS.md) para ver qué se verificó en esta entrega.

## Skills de Codex

Codex busca Skills del repositorio en `.agents/skills/` desde el directorio de trabajo hasta la raíz Git. Una descripción pertinente permite la selección automática. En la app, puedes elegir la Skill si aparece en el selector. Si la sesión no la muestra, pide explícitamente «Lee y aplica `.agents/skills/<nombre>/SKILL.md` para esta tarea». Abre solo ese archivo y sigue sus referencias según lo que necesites.

La disponibilidad de herramientas se comprueba en cada sesión. Una Skill aporta instrucciones y referencias. Los conectores MCP, los plugins y los subagentes requieren que el entorno exponga sus herramientas y los permisos correspondientes.

[Documentación de Skills en Codex](https://learn.chatgpt.com/docs/build-skills) · [Especificación Agent Skills](https://agentskills.io/specification)

## Subagentes de Codex

Los perfiles en `.codex/agents/` son [timba-explorer](.codex/agents/timba-explorer.toml) para localizar código, [timba-researcher](.codex/agents/timba-researcher.toml) para verificar documentación y [timba-reviewer](.codex/agents/timba-reviewer.toml) para revisar cambios. La [configuración de proyecto](.codex/config.toml) fija el límite de subagentes y su esfuerzo predeterminado cuando el cliente carga esa capa. Cada perfil hereda el modelo disponible en la sesión sin fijar un identificador.

Si el cliente ofrece subagentes genéricos pero el rol no aparece, pide al agente principal que lea el `developer_instructions` del TOML correspondiente y lo use para encargar la tarea. Si no hay herramientas de subagentes, el agente principal aplica directamente solo las instrucciones pertinentes del perfil. El límite operativo se mantiene en [AGENTS.md](AGENTS.md).

[Guía de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

Las cinco Skills activas usan el prefijo `timba-`. Las ocho Skills anteriores se conservan en `.agents/retired-skills/` fuera del directorio de descubrimiento.
