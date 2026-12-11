# Progreso

## M05 · Integración local

- **Ventana.** 11 de diciembre de 2026, 08:57–13:57 (Guayaquil). Se trabajó hasta agotar las comprobaciones útiles disponibles sin ampliar permisos ni esperar artificialmente.
- **Integración.** Merge local `92ebc02` de Matu `89ae047` y Juan `c565708`, con ancestro `0b542f8`. Respaldo `backup/matu-core-pre-m05`. La prueba preexistente de Deska se ajustó para aportar un resultado completado válido según Matu. Los puertos públicos se conservaron.
- **Implementado.** Fábrica M05, Ollama local estructurado, autorización de construcción por ejecución, cancelación, evidencia por criterio con casos de confianza y ZIP estable de referencias aprobadas.
- **Pruebas.** Pytest 200 aprobadas, 0 fallidas y 2 omitidas por falta de Ollama y Docker rootless. Node 2 aprobadas. En navegador se comprobó que la interfaz comunica la falta de configuración del runtime.
- **Prueba HTTP.** Uvicorn respondió 200 con un ZIP sintético de 148 bytes y contenido idéntico al fixture. UUID `8c5c43ac-90de-4abd-9b17-a2718e5bdc6d`, referencia `c72f70a3-6470-422b-824a-627012dd2d29`, SHA256 `b615c070e93b463caaa596a6f8d858123b70db1d1fd5efc8784365a6e8aed301`. El expediente y archivo pertenecían a un directorio temporal.
- **Bloqueos.** El entorno tiene cgroup v2, pero carece de Docker rootless operativo y de una imagen aprobada. Los puertos loopback 11434 y 8888 no respondieron. Falta un ejecutor aislado de OpenCode con salida limitada, una comprobación de precio vigente y sondas aprobadas para el blueprint real. No hubo ejecución del proyecto ATS. El host Deska y MCP no se ejecutaron.
- **Siguiente tarea.** Aprovisionar el contexto rootless, la imagen, Ollama y SearXNG autorizados. Validar el ejecutor y el verificador de precio antes de autorizar el proyecto sintético de extremo a extremo.

[Configuración](README.md#composición-m05) · [Contratos](CONTRACTS.md#integración-local-m05) · [Avance de Juan](JUAN_PROGRESS.md)
