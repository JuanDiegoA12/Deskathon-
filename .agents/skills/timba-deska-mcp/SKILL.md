---
name: timba-deska-mcp
description: Usar al desarrollar o verificar el Community Panel de Deska, sus acciones MCP o su puente con Timba.
---

# Deska y MCP

## Responsabilidades

Integrar acciones de Deska con el orquestador usando capacidades y permisos comprobados, y mantener la entrada independiente de Timba.

## Procedimiento

1. Consulta la documentación oficial de Deska para el Community Panel y el manifest pertinente. Verifica qué capacidades y herramientas están disponibles. Comprueba el acceso a localhost y la ejecución Python cuando la solución dependa de ellos.
2. Consulta el límite MCP en [CONTRACTS.md](../../../CONTRACTS.md). Si se necesita un puente, confirma viabilidad, permisos, destino y costo antes de usar un puente autorizado.
3. Localiza las interfaces que registran solicitudes, consultan progreso, registran resultados y listan aplicaciones generadas. Valida esquemas de entrada y salida MCP y conserva los estados reales del orquestador.
4. Aplica permisos mínimos y usa datos empresariales solo dentro del alcance autorizado. Comprueba primero la capacidad más pequeña que permita verificar el flujo.
5. Prueba las acciones disponibles con la integración real y comprueba la entrada independiente de Deska. Registra la capacidad, el método y el resultado. Si se usa una simulación, deja pendiente la prueba real.

## Criterios de aceptación

Cada acción entregada tiene esquemas verificados y evidencia de una prueba real. Las acciones indisponibles y las comprobaciones simuladas quedan registradas como pendientes. Timba sigue operable por su entrada independiente.

## Evidencia de integración

Registra qué versión del manifest y qué acción concreta se verificaron. Para operaciones que escriben, confirma el resultado desde el destino autorizado con datos de prueba adecuados.
