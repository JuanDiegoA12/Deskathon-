---
name: timba-frontend
description: Usar al diseñar, implementar o verificar flujos de la interfaz de Timba en HTML, CSS y JavaScript.
---

# Interfaz de Timba

## Responsabilidades

Hacer accesible el recorrido desde la solicitud hasta la entrega para usuarios sin conocimientos técnicos.

## Procedimiento

1. Revisa el recorrido y los componentes existentes. Define la acción principal de cada pantalla con lenguaje claro y reutiliza estilos de HTML, CSS y JavaScript.
2. Consulta en [CONTRACTS.md](../../../CONTRACTS.md) la interfaz FastAPI correspondiente. Verifica los estados y resultados que expone antes de diseñar su representación.
3. Muestra estados observados para investigación, construcción, validación y fallo. Si el estado es desconocido, indícalo. Maneja carga, errores, flujos vacíos y cancelación cuando el backend la admita.
4. Presenta las aplicaciones generadas con sus versiones disponibles y ofrece abrir o descargar los resultados que realmente estén disponibles.
5. Comprueba el flujo principal y los estados relevantes en distintos anchos. Verifica navegación por teclado, foco visible, contraste y etiquetas de controles.

## Criterios de aceptación

Un usuario puede solicitar software, seguir el estado que comunica el backend y abrir o descargar el resultado disponible. La interfaz es accesible y responde al contrato real.

## Alcance

Activa esta Skill cuando el cambio afecte pantallas o interacciones.
