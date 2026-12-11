# Timba · Software especializado con evidencia

## Guion oral · 90 segundos

Un equipo contable recibe dos listados que deberían coincidir. Tiene que identificar faltantes, explicar diferencias de centavos y dejar constancia de los duplicados. Si ese trabajo vuelve cada mes, resolverlo a mano consume tiempo y hace difícil repetir el mismo criterio.

Con Timba, la persona describe su necesidad en la web y autoriza los recursos para ese proyecto. El equipo puede seguir qué se investigó, qué solución se eligió y qué comprobaciones respalda la entrega. En nuestro primer ejercicio, la solicitud es una conciliación de listados sintéticos inspirados en el ATS.

La propuesta es una fábrica de software con un verificador independiente del generador. El Arquitecto puede proponer reutilizar, adaptar, integrar o construir según la evidencia y el entorno autorizado. Para publicar una entrega, el candidato tiene que superar las pruebas técnicas y los casos que el operador fijó de antemano. Si aparece un fallo reparable, Timba registra el hallazgo y vuelve a validar la corrección.

La web en español permite redactar la solicitud, revisar permisos, seguir el estado y descargar una entrega aprobada. La ejecución local conserva el historial en SQLite y el perfil de demostración exige un presupuesto de cero dólares para APIs. El mismo recorrido puede extenderse a control interno, auditoría e integraciones con sistemas autorizados cuando existan criterios y pruebas independientes para esos formatos.

El núcleo y la descarga ya se comprobaron con casos controlados. El recorrido completo de ATS en el equipo de Juan, su ZIP y la ejecución en Deska y MCP siguen pendientes del despliegue y la verificación real. [Estado del proyecto](../PROGRESS.md) · [Guion de demostración](DEMO.md)

## Para preguntas del jurado

- **Qué recibe el equipo.** El expediente conserva la solicitud, los eventos y la decisión de diseño. Una entrega aprobada permite consultar sus criterios y comprobaciones y descargar los archivos si el runtime dispone del resolutor. En el ejercicio ATS, las sondas comprueban multiplicidad de filas, faltantes, diferencias decimales y exportación. [Guía de aceptación](aceptacion-ats.md) · [Interfaz y API](../README.md#interfaz-y-api-local)
- **Cómo funciona.** Python y FastAPI conectan la web HTML, CSS y JavaScript con el orquestador. SQLite conserva estado y eventos. Los contratos Pydantic delimitan los puertos de modelos, búsqueda, construcción y verificación. El perfil local combina Ollama, SearXNG autorizado, OpenCode aislado y validación en Docker rootless. La integración Deska y MCP usa proyecciones públicas. [Arquitectura](../ARCHITECTURE.md) · [Avance de la integración](../JUAN_PROGRESS.md)
- **Qué hace cada agente.** El Analista precisa la necesidad, el Investigador busca fuentes, el Arquitecto elige y especifica la solución, el Desarrollador construye y repara, y el Verificador ejecuta las comprobaciones. [Flujo del orquestador](../ARCHITECTURE.md#flujo)
- **Cómo controla la entrega.** El operador fija resultados esperados y los vincula al identificador estable de cada criterio. El verificador observa el comportamiento en el sandbox. La web expone las referencias aprobadas y sirve el ZIP como adjunto. Para usar el software generado se necesita un entorno aislado autorizado. [Contrato del runtime](../CONTRACTS.md#integración-local-m05) · [Guion de demostración](DEMO.md)
- **Qué requiere ampliar el alcance.** El primer conjunto independiente cubre una CLI Python con exportación por salida estándar. Una aplicación web, una extensión o una integración ERP exige su propio catálogo de aceptación, recursos autorizados y un adaptador capaz de observar la interfaz real. Los insumos del ejercicio son sintéticos y sus reglas cubren la conciliación descrita. Para uso tributario real se requiere validación especializada. [Guía de aceptación](aceptacion-ats.md)
