---
name: software-architect
description: Usar al definir o revisar límites de componentes, dependencias o decisiones de arquitectura.
---

# Arquitectura de software

## Responsabilidades

Delimitar qué componentes participan y evaluar el impacto de la decisión sobre los flujos y consumidores existentes.

## Procedimiento

1. Consulta los componentes pertinentes en [ARCHITECTURE.md](../../../ARCHITECTURE.md) y verifica su comportamiento en los puntos de entrada afectados. Identifica las suposiciones pendientes.
2. Evalúa el cambio mínimo que aproveche los componentes existentes. Para una integración externa, comprueba que el flujo requerido funcione dentro del presupuesto del proyecto.
3. Si afecta una interfaz, consulta [CONTRACTS.md](../../../CONTRACTS.md) y sus consumidores. Define cómo mantener la compatibilidad o ejecutar una transición autorizada y cómo verificarla.

## Criterios de aceptación

La decisión identifica los componentes, contratos, consumidores y supuestos pertinentes. Incluye una comprobación del flujo afectado.
