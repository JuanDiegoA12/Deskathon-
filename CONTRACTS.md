# Contratos

## Interfaces verificadas

Pendiente de verificación en el checkout del producto. Por cada interfaz confirmada, enlazar la definición o prueba que fija el contrato y registrar las entradas, salidas, errores y requisitos de compatibilidad. Añadir permisos y efectos secundarios cuando correspondan. Usar el código, los esquemas y las pruebas como referencia para actualizar este índice.

## Límites a verificar entre Matu y Juan

| Límite | Evidencia que debe quedar enlazada |
| --- | --- |
| Orquestador ↔ Model Router y proveedores | Solicitud estructurada, selección admitida, errores de capacidad o cuota, timeout y resultado. |
| Orquestador ↔ OpenCode runner y sandbox | Solicitud de ejecución, estado y cancelación, resultado y referencias a artefactos, errores y garantías de aislamiento. |
| Orquestador ↔ validadores técnicos | Entrada a validar, resultado y evidencia, criterios para aceptar, rechazar o reintentar. |

Son puntos de revisión compartidos. Acordar los cambios entre ambos responsables antes de editar sus consumidores. Registrar aquí la versión, los modelos o esquemas reales y la prueba de compatibilidad cuando existan. Aplicar el mismo criterio a FastAPI y MCP cuando sus consumidores cambien.
