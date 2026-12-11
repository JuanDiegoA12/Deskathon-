---
name: testing-security
description: Usar en pruebas de regresión, revisión defensiva de código o verificación de controles de seguridad.
---

# Pruebas y seguridad defensiva

## Responsabilidades

Verificar el comportamiento y los controles afectados mediante comprobaciones reproducibles y comunicar hallazgos que se puedan corregir.

## Procedimiento

1. Define el comportamiento esperado y localiza las pruebas, la configuración y los controles pertinentes. Prioriza rutas modificadas, autorización, validación, protección de credenciales y manejo de errores cuando estén afectados.
2. Ejecuta las pruebas pertinentes con datos sintéticos en un entorno autorizado. Verifica los rechazos esperados y que los controles eviten efectos secundarios. Limita la revisión a análisis defensivo y comprobaciones de comportamiento.
3. Registra el método, alcance y resultado. Para cada hallazgo, incluye ubicación, impacto, evidencia depurada y corrección. Ejecuta de nuevo las comprobaciones afectadas tras corregir.

## Criterios de aceptación

La evidencia permite repetir las comprobaciones. Cada hallazgo indica el estado de la corrección y cualquier verificación pendiente con su motivo.
