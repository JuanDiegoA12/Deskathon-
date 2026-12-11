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

La API predeterminada guarda las solicitudes en cola. La composición real todavía debe integrarse con los componentes de Juan. Para iniciar una ejecución confiable al crear un proyecto, integra `create_app(store, orchestrator=...)` o usa la CLI con una fábrica explícita. Un proceso que se reinicia puede reanudar el proyecto desde el último checkpoint mediante `run`.

Los mocks viven únicamente en `tests/`. `python -m pytest -q` cubre el recorrido simulado, los puertos locales, la persistencia y los flujos HTTP y CLI sin usar proveedores ni APIs externas. Consulta [PROGRESS.md](PROGRESS.md) para ver el estado verificado.

## Skills de Codex

Codex busca Skills del repositorio en `.agents/skills/` desde el directorio de trabajo hasta la raíz Git. Una descripción pertinente permite la selección automática. En la app, puedes elegir la Skill si aparece en el selector. Si la sesión no la muestra, pide explícitamente «Lee y aplica `.agents/skills/<nombre>/SKILL.md` para esta tarea». Abre solo ese archivo y sigue sus referencias según lo que necesites.

La disponibilidad de herramientas se comprueba en cada sesión. Una Skill aporta instrucciones y referencias. Los conectores MCP, los plugins y los subagentes requieren que el entorno exponga sus herramientas y los permisos correspondientes.

[Documentación de Skills en Codex](https://learn.chatgpt.com/docs/build-skills) · [Especificación Agent Skills](https://agentskills.io/specification)

## Subagentes de Codex

Los perfiles en `.codex/agents/` son [timba-explorer](.codex/agents/timba-explorer.toml) para localizar código, [timba-researcher](.codex/agents/timba-researcher.toml) para verificar documentación y [timba-reviewer](.codex/agents/timba-reviewer.toml) para revisar cambios. La [configuración de proyecto](.codex/config.toml) fija el límite de subagentes y su esfuerzo predeterminado cuando el cliente carga esa capa. Cada perfil hereda el modelo disponible en la sesión sin fijar un identificador.

Si el cliente ofrece subagentes genéricos pero el rol no aparece, pide al agente principal que lea el `developer_instructions` del TOML correspondiente y lo use para encargar la tarea. Si no hay herramientas de subagentes, el agente principal aplica directamente solo las instrucciones pertinentes del perfil. El límite operativo se mantiene en [AGENTS.md](AGENTS.md).

[Guía de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

Las cinco Skills activas usan el prefijo `timba-`. Las ocho Skills anteriores se conservan en `.agents/retired-skills/` fuera del directorio de descubrimiento.
