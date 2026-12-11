---
name: deska-mcp
description: Usar cuando una tarea del Deskathon requiera descubrir, verificar o usar una capacidad de Deska mediante MCP.
---

# Integración Deska mediante MCP

## Responsabilidades

Verificar que el entorno expone la capacidad solicitada y que la operación se ajusta a los permisos y al presupuesto.

## Procedimiento

1. Revisa las herramientas disponibles y la configuración pertinente sin mostrar credenciales. Si el proyecto documenta la interfaz, consulta su entrada en [CONTRACTS.md](../../../CONTRACTS.md). Confirma la identidad del servidor, el esquema de la herramienta y el alcance autorizado.
2. Verifica operación, destino y costo antes de llamar la herramienta. Si la capacidad está disponible y autorizada, compruébala primero con la lectura mínima pertinente. Limita los datos enviados a lo indispensable.
3. Si falta una capacidad, permiso o información de costo, registra el bloqueo. Si permite avanzar, usa una simulación local con datos sintéticos y deja pendiente la prueba real.

## Criterios de aceptación

El resultado indica qué capacidades y operaciones se verificaron, bajo qué alcance y con qué resultado. Si hubo simulación, documenta la comprobación real pendiente.
