# Arquitectura

## Componentes y flujo

- El [núcleo compartido](timba/contracts.py) define DTO y puertos para el orquestador.
- El [router](timba/runtime/models.py) decide el proveedor con prioridad de privacidad y presupuesto de USD 0.
- El [adaptador OpenCode](timba/runtime/builder.py) prepara artefactos. Requiere un ejecutor aislado y una verificación de gratuidad.
- El [validador](timba/runtime/validation.py) verifica el artefacto Python y delega pytest al [sandbox Docker](timba/runtime/sandbox.py).
- El [Community Panel](deska/community-panel/panel.json) de Juan expone acciones MCP y usa el [intercambio local](timba/runtime/deska.py) para integrarse con la entrada independiente de Timba.
- La composición FastAPI y el orquestador pertenecen a Matu. Los resultados comprobados de esta rama se registran en [JUAN_PROGRESS.md](JUAN_PROGRESS.md).

## Decisiones de diseño

Registrar solo decisiones confirmadas que cambien cómo se trabaja en el sistema. Incluir la razón y la evidencia. Los detalles de las interfaces se mantienen en [CONTRACTS.md](CONTRACTS.md).

## Flujo de referencia aprobado

Este flujo describe el diseño acordado. La evidencia del estado implementado se mantiene en [PROGRESS.md](PROGRESS.md).

1. La interfaz web recibe la necesidad y consulta el estado a través de FastAPI.
2. El orquestador coordina la investigación, el descubrimiento autorizado, el diseño, la generación y la validación. El estado persistente permite seguir la ejecución y recuperar su contexto.
3. El runtime resuelve modelos y proveedores, ejecuta la generación y coordina la validación técnica en el sandbox. El orquestador consume sus resultados mediante contratos estructurados.
4. La entrega expone los resultados verificados. Deska y MCP pueden integrar el flujo cuando se comprueben sus capacidades. La fábrica conserva una entrada independiente de Deska.

## Dependencias entre componentes

La lógica de estados pertenece al orquestador. El runtime encapsula proveedores, Model Router, runner, sandbox y validadores detrás de interfaces compartidas. El diseño del núcleo debe seguir siendo utilizable al cambiar de proveedor o dominio. Los puntos exactos de integración se registran en [CONTRACTS.md](CONTRACTS.md) con su evidencia en código.
