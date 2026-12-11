---
name: python-backend
description: Usar al implementar, corregir o revisar lógica, endpoints o integraciones de un backend en Python.
---

# Backend en Python

## Responsabilidades

Mantener la lógica del backend, validar las entradas en sus límites y aplicar las convenciones de errores del proyecto.

## Procedimiento

1. Localiza el punto de entrada, sus consumidores y las pruebas pertinentes. Si el cambio cruza un límite, consulta la interfaz correspondiente en [CONTRACTS.md](../../../CONTRACTS.md).
2. Reutiliza la lógica existente. Para escrituras o ejecuciones que admiten reintentos, considera qué estado queda tras un fallo parcial, una solicitud repetida o una operación concurrente.
3. Ejecuta las comprobaciones del flujo normal y sus fallos relevantes. Para integraciones, usa los dobles o fixtures del proyecto cuando permitan comprobar el comportamiento sin un servicio externo.

## Criterios de aceptación

El comportamiento se verifica desde el punto de entrada habitual. Los fallos producen respuestas coherentes con el contrato y la entrega indica qué casos quedaron sin verificar.
