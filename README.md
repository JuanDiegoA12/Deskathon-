# Timba y Desarrollo · Deskathon 2026

El objetivo del equipo es entregar una fábrica autónoma multiagente funcional para la hackatón.

## Puesta en marcha

Los requisitos y comandos de arranque y pruebas se documentarán a partir del checkout del producto. Consulta [PROGRESS.md](PROGRESS.md) para continuar el trabajo.

## Skills de Codex

Codex busca Skills del repositorio en `.agents/skills/` desde el directorio de trabajo hasta la raíz Git. Una descripción pertinente permite la selección automática. En la app, puedes elegir la Skill si aparece en el selector. Si la sesión no la muestra, pide explícitamente «Lee y aplica `.agents/skills/<nombre>/SKILL.md` para esta tarea». Abre solo ese archivo y sigue sus referencias según lo que necesites.

La disponibilidad de herramientas se comprueba en cada sesión. Una Skill aporta instrucciones y referencias. Los conectores MCP, los plugins y los subagentes requieren que el entorno exponga sus herramientas y los permisos correspondientes.

[Documentación de Skills en Codex](https://learn.chatgpt.com/docs/build-skills) · [Especificación Agent Skills](https://agentskills.io/specification)

## Subagentes de Codex

Los perfiles en `.codex/agents/` son [timba-explorer](.codex/agents/timba-explorer.toml) para localizar código, [timba-researcher](.codex/agents/timba-researcher.toml) para verificar documentación y [timba-reviewer](.codex/agents/timba-reviewer.toml) para revisar cambios. La [configuración de proyecto](.codex/config.toml) fija el límite de subagentes y su esfuerzo predeterminado cuando el cliente carga esa capa. Cada perfil hereda el modelo disponible en la sesión sin fijar un identificador.

Si el cliente ofrece subagentes genéricos pero el rol no aparece, pide al agente principal que lea el `developer_instructions` del TOML correspondiente y lo use para encargar la tarea. Si no hay herramientas de subagentes, el agente principal aplica directamente solo las instrucciones pertinentes del perfil. El límite operativo se mantiene en [AGENTS.md](AGENTS.md).

[Guía de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

Las cinco Skills activas usan el prefijo `timba-`. Las ocho Skills anteriores se conservan en `.agents/retired-skills/` fuera del directorio de descubrimiento.
