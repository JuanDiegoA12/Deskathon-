---
name: timba-core
description: Usar al cambiar la arquitectura del núcleo Python, FastAPI, orquestación, estado SQLite o contratos Pydantic de Timba.
---

# Núcleo multiagente de Timba

## Responsabilidades

Mantener puntos de entrada claros, transiciones de estado explícitas y contratos estructurados entre los agentes y el runtime.

## Procedimiento

1. Localiza el punto de entrada FastAPI o la transición afectada. Consulta la decisión pertinente de [ARCHITECTURE.md](../../../ARCHITECTURE.md) y abre [CONTRACTS.md](../../../CONTRACTS.md) si el cambio afecta un límite.
2. Contrasta la responsabilidad de cada componente con [AGENTS.md](../../../AGENTS.md). Valida entradas y salidas con los modelos Pydantic vigentes. Mantén independientes los agentes y proveedores mediante el contrato del runtime.
3. Persiste con SQLite los cambios de estado que deban sobrevivir al proceso. Expresa las transiciones, reintentos, cancelación y recuperación con lógica determinista cuando las reglas se conozcan.
4. Define qué ocurre si una etapa falla antes o después de escribir. Evita publicar un resultado como válido hasta que cumpla las condiciones de entrega. Separa los dobles de prueba del modo real.
5. Ejecuta con Pytest las comprobaciones del contrato y de las transiciones afectadas. Según el cambio, cubre reintentos, recuperación y estados de error o cancelación.

## Criterios de aceptación

Los contratos verifican los datos en cada límite afectado. El estado y el resultado reflejan el desenlace real de la ejecución y las pruebas cubren el flujo cambiado.

## Alcance

Para cambios visuales usa `timba-frontend`. Para instalación de modelos o cambios de proveedor, usa `timba-runtime-integration`.
