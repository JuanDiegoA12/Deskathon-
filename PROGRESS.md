# Progreso

## M04 · Interfaz principal y preparación de ejecución real

- **Implementado.** Interfaz responsive servida por FastAPI con solicitudes, biblioteca, permisos por proyecto, seguimiento de cinco agentes, eventos SQLite, cancelación y consulta de entregas. La descarga opcional usa el resolutor de la ejecución aprobada. La apertura de aplicaciones requiere aislamiento y queda deshabilitada.
- **Integración.** El backend guarda la autorización de inicio vinculada al UUID y al identificador del runtime. Los cuatro puertos mantienen sus firmas. La composición web vive en `timba.web_runtime` para convivir con el runtime publicado por Juan en `feature/juan-core` (`c565708`). Sin fábrica configurada, la interfaz comunica que el runtime está desconectado.
- **Verificación.** Pytest aprobó 139 pruebas y registró un aviso de deprecación de Starlette sobre HTTPX. En navegador se verificó guardar una solicitud ATS, cancelar, ver eventos persistidos y consultar formulario y biblioteca a 390 px. La conexión loopback de SearXNG pasó con un servidor local controlado.
- **Pendiente real.** No se ejecutó generación con OpenCode y Docker ni una consulta a motores SearXNG. El runtime de Juan queda en su rama. La descarga real requiere un exportador del almacén de artefactos y la aprobación exige comprobaciones asociadas a cada criterio.
- **Siguiente tarea.** Acordar con Juan una fábrica concreta, comprobar el sandbox y ejecutar un proyecto público acotado con búsqueda autorizada y descarga auditada. Los límites están en [CONTRACTS.md](CONTRACTS.md#integración-web-m04).

Mantener aquí solo el estado vigente y usar Git para el historial.

## M05 · Integración en curso

Ventana máxima local del 11 de diciembre de 2026, 08:57–13:57 (Guayaquil).
Bases verificadas tras fetch: Matu `89ae047`, Juan `c565708`, ancestro `0b542f8`. Respaldo local `backup/matu-core-pre-m05`. El detalle original del runtime está en [JUAN_PROGRESS.md](JUAN_PROGRESS.md).
