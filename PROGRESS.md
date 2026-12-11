# Progreso

## M03 · Agentes especializados

- **Implementado.** La composición M03 incorpora Analista, Investigador, Arquitecto, Desarrollador y Verificador. El Desarrollador también prepara las reparaciones. Los checkpoints, el límite de dos reparaciones y la validación de la última versión se mantienen.
- **Investigación y entorno.** Adaptador SearXNG para una instancia HTTPS autorizada, lector público con límites y evidencia de procedencia, y explorador de archivos expresamente autorizados en solo lectura. El modelo recibe metadatos de los hallazgos, sin texto de páginas externas.
- **Privacidad e integración.** Los cuatro puertos de Juan conservan sus firmas. Los modelos y ejecutores sin clasificar se bloquean por defecto. La búsqueda recibe solo temas públicos preaprobados. Se propusieron metadatos tipados de privacidad, rol y criterios para coordinar con Juan.
- **Pruebas.** Pytest aprobó 109 pruebas. Starlette emitió un aviso de deprecación relativo a HTTPX. Se verificaron el flujo especializado, los límites de red con fixtures, el descubrimiento sin lectura de filas y la regresión del núcleo. El recorrido completo con un runtime real y un endpoint SearXNG operativo queda pendiente.
- **Siguiente tarea.** Conectar la composición a los adaptadores de Juan y a una instancia SearXNG autorizada. Ejecutar un proyecto público acotado y verificar la evidencia por criterio y la licencia de fuentes pertinentes.

Mantener aquí solo el estado vigente y usar Git para el historial.
