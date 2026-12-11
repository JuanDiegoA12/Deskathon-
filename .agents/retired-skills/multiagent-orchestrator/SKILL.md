---
name: multiagent-orchestrator
description: Usar cuando una tarea del repositorio tiene frentes independientes que pueden beneficiarse de subagentes.
---

# Orquestación de subagentes

## Responsabilidades

Definir el alcance de cada frente y mantener en el agente principal la integración y la verificación.

## Procedimiento

1. Confirma que la sesión ofrece subagentes y que el trabajo permite delegación. Agrupa las investigaciones que comparten evidencia o causa, y resuelve directamente las tareas triviales y las dependencias secuenciales.
2. Asigna un único responsable por archivo editable. Delega en paralelo las partes independientes y respeta el límite de [AGENTS.md](../../../AGENTS.md).
3. Inicia cada subagente sin historial heredado si la herramienta lo permite. Incluye solo objetivo específico, archivos relevantes, restricciones, criterios de aceptación y formato de salida. Pide cambios o hallazgos, pruebas ejecutadas y bloqueos en la salida.
4. Continúa con el trabajo independiente. Integra los resultados en el agente principal, revisa el diff y ejecuta las comprobaciones de integración pertinentes. Si faltan herramientas o el costo de coordinación supera el beneficio, procede en serie.

## Criterios de aceptación

Cada frente tiene alcance verificable, la edición tiene un único responsable por archivo y el agente principal comprueba el resultado integrado.
