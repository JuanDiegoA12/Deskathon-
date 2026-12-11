# Timba y Desarrollo · Instrucciones para Codex

## Producto y responsabilidades

- Construimos una fábrica autónoma de software especializado. Recibe necesidades, investiga soluciones, descubre el entorno autorizado, diseña, genera, prueba y entrega software funcional. El dominio inicial abarca tributación, contabilidad y auditoría, con posibilidad de ampliación.
- Arquitectura aprobada: Python, FastAPI, SQLite, JSON, Pydantic, orquestador propio, OpenCode, Ollama ligero, proveedores gratuitos, Docker Engine, Pytest, HTML, CSS, JavaScript, Deska y MCP. Justifica cualquier framework o dependencia pesada. Usa Codex Plus para desarrollo. La inferencia del producto corre en su propio runtime.
- **Matu** lleva backend, orquestador, agentes, prompts, contratos, investigación y frontend principal. **Juan** lleva modelos, proveedores, Model Router, OpenCode runner, sandbox, validadores técnicos, Deska Community Panel y MCP de Deska. Coordina antes de editar componentes de la otra persona y conserva los cambios existentes.

## Contexto y ejecución

- Al retomar, lee [PROGRESS.md](PROGRESS.md). Consulta solo la sección necesaria de [ARCHITECTURE.md](ARCHITECTURE.md), [CONTRACTS.md](CONTRACTS.md) o [README.md](README.md) según la tarea. Carga solo las Skills directamente aplicables y abre sus referencias cuando hagan falta.
- Inspecciona antes de editar. Usa búsquedas dirigidas y lee los rangos pertinentes. Reutiliza lecturas vigentes, código y evidencia existentes. Evita imprimir archivos completos, duplicar investigaciones y hacer refactorizaciones ajenas.
- Haz cambios pequeños y coherentes. Usa scripts o algoritmos deterministas para trabajo repetitivo y muestra solo las salidas relevantes. Ejecuta las pruebas pertinentes y preserva seguridad, calidad y cobertura.
- Aplica Superpowers cuando corresponda para planificación, TDD, depuración sistemática y revisión. Usa las Skills de Timba para el contexto del producto y evita repetir los mismos procesos, planes o conclusiones.
- Para cambios pequeños, trabaja en directo con pruebas focalizadas. En tareas medianas, considera una Skill pertinente y delega solo si aporta valor. En tareas complejas, usa razonamiento alto cuando esté disponible, define responsabilidades e integra y verifica los resultados. Realiza revisiones proporcionales y detente cuando se cumplan los criterios de aceptación.
- Tras cada hito relevante, actualiza [PROGRESS.md](PROGRESS.md) con el estado vigente. Usa Git para el historial de cambios.

## Subagentes

- Mantén un máximo de dos subagentes simultáneos y una sola capa de delegación. Prioriza exploración, investigación, diagnóstico y revisión independiente cuando ahorren trabajo. Los cambios triviales se resuelven en el agente principal.
- Asigna objetivo, rutas pertinentes, restricciones y criterios de aceptación. Pide resultados concisos con referencias verificables y asigna cada archivo editable a un único agente. El agente principal integra y comprueba los resultados.
- Aplica este límite como regla del equipo en cualquier sesión, incluso si el cliente no carga los ajustes TOML.

## Seguridad

- Presupuesto de APIs del producto de USD 0. Usa proveedores gratuitos y evita activar servicios de pago. Instala complementos solo con autorización.
- Protege secretos y datos privados. Envía información privada únicamente con autorización y ejecuta código generado o no confiable solo en un entorno seguro autorizado. Mantén los controles de seguridad y sus validaciones.
- Reporta solo investigaciones y pruebas reales. Evita operaciones destructivas y solicita autorización antes de cambiar `main` o hacer push.

## Comunicación

Usa estos campos al terminar. Incluye los archivos relevantes en IMPLEMENTADO.

```text
IMPLEMENTADO:
PRUEBAS:
BLOQUEOS:
SIGUIENTE PASO:
```
