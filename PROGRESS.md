# Progreso

## Objetivo actual

Conectar el núcleo publicado con la composición real conforme a los contratos que comparte el equipo.

## Estado vigente

- **Implementado.** Paquete Python, puertos y DTO Pydantic, persistencia SQLite, máquina de estados, interfaces de cinco agentes, CLI y API FastAPI. El flujo maneja errores explícitos, cancelación cooperativa y hasta dos reparaciones con revalidación. Registra estados y eventos y entrega solo referencias aprobadas.
- **Contratos.** La primera versión compartida se publicó en `feature/matu-core` mediante `0b542f8`. [CONTRACTS.md](CONTRACTS.md) refleja además los invariantes de entrega probados en el núcleo.
- **Pruebas.** Pytest pasó 33 pruebas y registró un aviso de deprecación de Starlette sobre HTTPX. La suite verifica contratos, eventos y checkpoints atómicos, reanudación, contención de ejecutores, cancelación, reparación y flujos HTTP y CLI. Los dobles funcionan sin red y viven en `tests/`. Los componentes reales requieren pruebas de integración cuando estén disponibles.
- **Decisiones.** La API predeterminada encola proyectos y la composición real se inyecta explícitamente. Los ejecutores y el archivo SQLite comparten un volumen local POSIX. Las reparaciones responden a defectos de validación y no consumen un cupo por fallos de infraestructura.
- **Dependencia con Juan.** Falta suministrar la composición real y conectar Model Router, proveedores, OpenCode, sandbox y validadores técnicos. Frontend y Deska quedan fuera de este hito.
- **Siguiente tarea.** Acordar con Juan la primera composición real y ejecutar un recorrido local con sus adaptadores, incluyendo una prueba de timeout, rechazo y cancelación.

Mantener aquí solo el estado vigente y usar Git para el historial.
