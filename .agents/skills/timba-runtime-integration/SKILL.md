---
name: timba-runtime-integration
description: Usar al integrar Model Router, OpenCode, Ollama, proveedores, sandbox o validadores con el núcleo de Timba.
---

# Integración con el runtime

## Responsabilidades

Verificar la interacción del orquestador con el runtime que mantiene Juan y sus garantías de ejecución.

## Procedimiento

1. Lee el límite pertinente en [CONTRACTS.md](../../../CONTRACTS.md) antes de cambiar una integración. Localiza las definiciones y pruebas que usan ambas partes y coordina cualquier cambio en archivos del runtime.
2. Detecta qué proveedores y modelos están disponibles y qué cuotas se verificaron. Aplica el presupuesto de [AGENTS.md](../../../AGENTS.md) y maneja explícitamente agotamiento de cuota, indisponibilidad y timeout.
3. Valida entradas y resultados estructurados. Minimiza los datos enviados y protege secretos en diagnósticos. Verifica el aislamiento antes de ejecutar código generado.
4. Mantén separados los modos de prueba y real. Propaga los fallos de conectividad o capacidades ausentes para que el orquestador represente el estado correcto.
5. Ejecuta pruebas reproducibles de integración para éxito y fallos pertinentes. Documenta qué ruta real se verificó y qué comprobaciones solo usaron dobles de prueba.

## Criterios de aceptación

La integración respeta el contrato, los límites de proveedor y el aislamiento. Los fallos son explícitos y las comprobaciones distinguen el alcance real del simulado.

## Alcance

Para cambios de pantalla que conservan el contrato usa `timba-frontend`.
