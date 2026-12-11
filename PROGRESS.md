# Progreso

## Objetivo actual

Integrar los puertos del runtime de Juan con el núcleo de Matu para completar el recorrido desde una solicitud hasta una entrega validada.

## Estado vigente

- **Implementado.** El checkout `feature/matu-core` incluye los contratos compartidos, el router y sus proveedores, el adaptador OpenCode, el sandbox Docker, los validadores y el Community Panel de Deska con acciones MCP e intercambio local.
- **Últimas pruebas.** 28 pruebas aprobadas sin servicios externos y dos integraciones omitidas por defecto. La inferencia con Ollama local pasó en una ejecución opt-in separada.
- **Bloqueos.** Docker devolvió un error de permisos del socket. OpenCode requiere un ejecutor aislado con gratuidad verificada. La prueba de Deska Desktop y la composición del orquestador están pendientes.
- **Siguiente tarea.** Confirmar la ejecución real en Docker rootless e inyectar los puertos en el núcleo. El inventario, las decisiones, los comandos y las comprobaciones se mantienen en [JUAN_PROGRESS.md](JUAN_PROGRESS.md).
