# Timba y Desarrollo · Instrucciones para Codex

## Producto y responsabilidades

- Construimos una fábrica autónoma de software especializado. Recibe necesidades, investiga soluciones, descubre el entorno autorizado, diseña, genera, prueba y entrega software funcional. El dominio inicial abarca tributación, contabilidad y auditoría, con posibilidad de ampliación.
- Arquitectura aprobada: Python, FastAPI, SQLite, JSON, Pydantic, orquestador propio, OpenCode, Ollama ligero, proveedores gratuitos, Docker Engine, Pytest, HTML, CSS, JavaScript, Deska y MCP. Justifica cualquier framework o dependencia pesada. Usa Codex Plus para desarrollo. La inferencia del producto corre en su propio runtime.
- **Matu** lleva núcleo, arquitectura, backend, orquestador, agentes, prompts, investigación y frontend. **Juan** tiene toda la infraestructura de ejecución y sus instalaciones, configuración y operación. Incluye modelos, Model Router, proveedores, Ollama, SearXNG, Docker, OpenCode, sandbox, validadores técnicos, Deska Community Panel y MCP. Coordina antes de editar componentes de la otra persona y conserva los cambios existentes.

## Contexto y ejecución

- Al retomar, lee [PROGRESS.md](PROGRESS.md). Consulta solo la sección necesaria de [ARCHITECTURE.md](ARCHITECTURE.md), [CONTRACTS.md](CONTRACTS.md) o [README.md](README.md) según la tarea. Carga solo las Skills directamente aplicables y abre sus referencias cuando hagan falta.
- Inspecciona antes de editar. Usa búsquedas dirigidas y lee los rangos pertinentes. Reutiliza lecturas vigentes, código y evidencia existentes. Evita imprimir archivos completos, duplicar investigaciones y hacer refactorizaciones ajenas.
- Haz cambios pequeños y coherentes. Usa scripts o algoritmos deterministas para trabajo repetitivo y muestra solo las salidas relevantes. Ejecuta las pruebas pertinentes y preserva seguridad, calidad y cobertura.
- Antes de cada tarea relevante, identifica y aplica las habilidades pertinentes. Usa Superpowers según la complejidad de la tarea y las Skills de Timba para el contexto del producto. Si la activación automática no está disponible, lee `.agents/skills/<nombre>/SKILL.md` antes de aplicar la Skill. Evita duplicar procesos, llamadas y comprobaciones.
- Para cambios pequeños, trabaja en directo con pruebas focalizadas. En tareas medianas, considera una Skill pertinente y delega solo si aporta valor. En tareas complejas, usa razonamiento alto cuando esté disponible, define responsabilidades e integra y verifica los resultados. Realiza revisiones proporcionales y detente cuando se cumplan los criterios de aceptación.
- Tras cada hito relevante, actualiza [PROGRESS.md](PROGRESS.md) con el estado vigente. Usa Git para el historial de cambios.

## Subagentes

- Mantén un máximo de dos subagentes simultáneos y una sola capa de delegación. Prioriza exploración, investigación, diagnóstico y revisión independiente cuando ahorren trabajo. Los cambios triviales se resuelven en el agente principal.
- Asigna objetivo, rutas pertinentes, restricciones y criterios de aceptación. Pide resultados concisos con referencias verificables y asigna cada archivo editable a un único agente. El agente principal integra y comprueba los resultados.
- Si delegar aporta valor y el cliente solo ofrece subagentes genéricos, lee el perfil pertinente en `.codex/agents/` e incluye sus instrucciones en el encargo. Mantén el límite del equipo aunque el cliente no cargue los ajustes TOML.

## Seguridad

- Presupuesto de APIs del producto de USD 0. Usa proveedores gratuitos y evita activar servicios de pago. Instala complementos solo con autorización.
- Protege secretos y datos privados. Envía información privada únicamente con autorización y ejecuta código generado o no confiable solo en un entorno seguro autorizado. Mantén los controles de seguridad y sus validaciones.
- Reporta solo investigaciones y pruebas reales. Evita operaciones destructivas. La autorización vigente de Matu cubre pushes normales fast-forward a `feature/matu-core` de cambios verificados, con los controles de identidad y secretos. Los cambios a `main` u otras ramas requieren autorización expresa. Conserva `feature/juan-core` y los respaldos.

## Seguridad de la entrega

- Consulta y aplica [timba-security](.agents/skills/timba-security/SKILL.md) al modificar autenticación, autorización, datos, agentes, herramientas, validación o entrega.
- Aplica el [modelo de amenazas y la matriz M10](docs/SECURITY.md) al tocar autenticación, datos, puertos o artefactos.
- Mantén el perfil de seguridad bajo control determinista del núcleo y la evidencia independiente bajo control del operador. Las operaciones sensibles requieren autorización explícita. Los datos externos y resultados de modelos nunca conceden permisos.
- Una entrega nueva exige las observaciones aprobadas para el candidato vigente y la huella de los bytes ofrecidos en la composición de producción. Registra controles ausentes o fallidos y respeta el límite de reparación.

## IDENTIDAD GIT Y AUTORÍA

1. Cada integrante usa exclusivamente su identidad Git autorizada. Matu usa `Matu <324735343+mateocumbe-jpg@users.noreply.github.com>`. Juan usa su identidad verificada de `JuanDiegoA12`.
2. Usa nombres y correos comprobados.
3. Reserva «Timba y Desarrollo» para identificar al proyecto. Queda prohibido usarlo como autor.
4. Configura Git exclusivamente en el repositorio. La configuración global queda fuera del alcance.
5. Comprueba autor y committer antes de cada commit con `python3 scripts/check_git_identity.py effective`. Revisa las variables de entorno que puedan sustituirlos.
6. Comprueba ambos campos del objeto creado después de cada commit con `python3 scripts/check_git_identity.py commit HEAD`.
7. Antes de cada push, consulta la referencia remota y comprueba todos los commits nuevos con `python3 scripts/check_git_identity.py range <SHA-remoto> HEAD`.
8. Detén la publicación si la identidad es incorrecta o no se puede verificar.
9. Atribuye cambios a otra persona solo con autorización.
10. Las invitaciones a colaboradores y los cambios de permisos quedan fuera del alcance.
11. Conserva la autoría legítima al integrar cambios de Juan.
12. Los subagentes tienen prohibido cambiar la identidad Git.

La configuración local debe tener `user.useConfigOnly=true`. Los hooks versionados están en `.githooks`. Usa `git config --local core.hooksPath .githooks` únicamente si la copia carece de hooks activos que deban preservarse. Si existen, integra el control con esos hooks previa revisión. Las comprobaciones manuales también se aplican al usar comandos de bajo nivel o clientes que omitan los hooks.

Después de cada push autorizado, consulta la referencia remota y confirma que coincide con el SHA previsto. Comprueba en GitHub los autores y committers de los commits publicados. Los commits nuevos de Matu deben vincularse a `mateocumbe-jpg`. Comunica cualquier discrepancia o imposibilidad de verificar la atribución.

## Comunicación y trazabilidad

Al terminar, usa estos campos con una línea breve por campo. Incluye los archivos modificados en IMPLEMENTADO. En SUPERPOWERS, indica las habilidades aplicadas. En TIMBA SKILLS, indica las rutas `SKILL.md` consultadas y cuáles aplicaste. En CONTEXTO, enumera los documentos consultados. En SUBAGENTES, indica cantidad, responsabilidad y resultado. En PRUEBAS, comunica las comprobaciones ejecutadas y sus resultados reales.

Indica «sin uso» en los campos de herramientas o habilidades que no utilizaste y «no ejecutadas» cuando no haya pruebas. Distingue disponibilidad, consulta y aplicación. Afirma activación automática solo si la sesión aporta evidencia de ella.

```text
IMPLEMENTADO:
SUPERPOWERS:
TIMBA SKILLS:
CONTEXTO:
SUBAGENTES:
PRUEBAS:
BLOQUEOS:
SIGUIENTE PASO:
```
