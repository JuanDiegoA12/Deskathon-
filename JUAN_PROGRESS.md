# Avance de Juan · 11 de diciembre de 2026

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
