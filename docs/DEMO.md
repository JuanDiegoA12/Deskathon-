# Demo M08 · De una solicitud a software verificable

Muestra una conciliación con dos listados sintéticos inspirados en el Anexo Transaccional Simplificado (ATS). El ejercicio cubre el cruce contable y su exportación. Una operación tributaria real requiere revisar sus reglas, fuentes y formatos con especialistas. [Casos y oráculo de aceptación](aceptacion-ats.md)

## Estado y preparación

La ejecución integral está pendiente. En la comprobación de M08, la rama de Juan seguía en `c565708`, los servicios en `127.0.0.1:8000`, `:11434` y `:8888` no respondieron, Docker y OpenCode no estaban disponibles y faltaba `TIMBA_M05_DEPLOYMENT`. El núcleo y la descarga HTTP tienen evidencia con entradas controladas. La prueba histórica de Ollama cubrió inferencia estructurada con datos sintéticos. La aceptación real del ATS, su ZIP y el recorrido en Deska y MCP siguen pendientes. [Progreso y evidencia](../PROGRESS.md) · [Avance de Juan](../JUAN_PROGRESS.md)

En el equipo de Juan, prepara el entorno Python, el contexto Docker rootless y la imagen aprobada, el modelo Ollama local y la búsqueda SearXNG autorizada. El módulo `TrustedDeployment` debe aportar OpenCode aislado, verificación de precio cero y el catálogo de sondas independientes. Usa `FREE_ONLY=true`, `MAX_COST_USD=0`, un volumen local privado y los temas públicos de conciliación contable y CSV que habilite el operador. Carga los casos ATS antes de iniciar. [Arranque y configuración](../README.md#arranque-del-runtime-local) · [Catálogo y sondas ATS](aceptacion-ats.md)

Desde la raíz del repositorio, con el entorno, el token local y el despliegue preparados, usa una base dedicada para la sesión de demostración.

```bash
export TIMBA_DB="$PWD/timba-m08-demo.sqlite3"
TIMBA_RUNTIME_FACTORY=timba.m05_runtime:create_runtime \
  python -m uvicorn timba.api:create_default_app --factory --host 127.0.0.1 --no-proxy-headers --limit-concurrency 16
```

Consulta la disponibilidad desde la interfaz autenticada o mediante la lectura de evidencia de abajo. Para el recorrido completo, verifica `available: true`, los temas requeridos y `downloads: true`. Si el arranque falla, muestra el diagnóstico disponible o la ausencia del servidor, y pasa a la comprobación controlada al final del guion.

## Solicitud para pegar

> Necesito una CLI local en Python para conciliar dos listados CSV sintéticos, uno de movimientos ATS y otro contable. Ambos usan UTF-8, coma y el encabezado `clave,importe`. El punto de entrada es `app.py`. Recibe el contenido de cada listado en `--csv-a` y `--csv-b`, respectivamente, y exporta el reporte JSON por la salida estándar. Una ejecución correcta sale con código cero y con la salida de errores vacía. Para un CSV sin las columnas requeridas, usa código 2, stdout vacío y el mensaje `entrada CSV inválida` en stderr con nueva línea. Conserva la clave como texto, incluidos los ceros iniciales.
>
> Exporta un objeto JSON por clave con los campos `estado`, `a`, `b` y `delta`. Los arreglos `a` y `b` conservan todos los importes de cada lado, ordenados por valor ascendente y escritos como cadenas con dos decimales. Si falta un lado, su arreglo queda vacío. Distingue `coincidencia`, `diferencia`, `solo_a`, `solo_b`, `duplicado_a` y `duplicado_b`. Si una clave es única en ambos lados, `delta` es A menos B con precisión decimal, representado como cadena con dos decimales y signo negativo cuando corresponda. Para claves faltantes o duplicadas, usa `null`. El resultado lógico debe conservarse si cambia el orden de las filas.
>
> Incluye instrucciones de ejecución, manifiesto `timba.json` y pruebas de la aplicación. Usa el criterio `ATS_RECONCILIACION` del catálogo aprobado para esta ejecución. Explica en el resumen del diseño por qué elegiste el formato y el enfoque. Los datos son públicos y sintéticos. La aplicación se ejecuta localmente y trabaja con los dos listados aportados.

Usa [listado A](../tests/acceptance/ats/listado-a.csv) y [listado B](../tests/acceptance/ats/listado-b.csv) como entradas de prueba y conserva los [resultados esperados](../tests/acceptance/ats/esperado.json) en el entorno de validación del operador. En la composición local con OpenCode externo, deja la selección de recursos vacía. Las sondas cargan los CSV y el oráculo desde el entorno de confianza del operador.

## Recorrido en vivo

1. **Solicitud.** Abre `http://127.0.0.1:8000/`, pega el texto y pulsa **Guardar solicitud**. Conserva el UUID. En **Configuración de ejecución**, elige los temas públicos y deja los recursos sin seleccionar para este ejercicio. Si el despliegue requiere un ejecutor externo, el operador autoriza ese puerto para el UUID y confirma la clasificación pública antes de pulsar **Iniciar ejecución**. [Permisos y API](../README.md#interfaz-y-api-local)
2. **Investigación.** Sigue al Analista y al Investigador. En **Hallazgos del proyecto**, abre **Fuentes de investigación** y muestra los títulos y la procedencia de las fuentes registradas. La interfaz distingue **Resultado de búsqueda** (`search_hit`) y **Fuente leída** (`source_read`). Si la investigación no tuvo resultados o no estuvo disponible, muestra el estado observado.
3. **Selección.** En **Solución propuesta**, muestra el formato, el enfoque, el resumen y los entregables registrados por el Arquitecto. Explica la elección que haya documentado en relación con la necesidad. Para este conjunto de sondas, la CLI Python, su entrada, su exportación y el ID del criterio deben corresponder con el catálogo revisado por el operador. Un diseño incompatible queda pendiente de aceptación hasta resolver la cobertura.
4. **Generación y verificación.** Sigue las etapas de construcción y validación. El ejecutor autorizado construye el candidato con OpenCode. El verificador ejecuta las comprobaciones técnicas y las sondas independientes en el sandbox. Muestra la evidencia por `criterio.id` estable y el alcance de las comprobaciones. Las pruebas que viajan con la aplicación complementan los casos y resultados fijados por el operador. [Arquitectura de ejecución](../ARCHITECTURE.md#composición-y-entrega-m05) · [Sondas ATS](aceptacion-ats.md)
5. **Reparación, si ocurre.** Si aparece `repair_requested`, muestra el hallazgo, el paso por `repairing` y la nueva validación. Hay un máximo de dos reparaciones. Si el proyecto termina en `failed` o `cancelled`, muestra el estado y su motivo público. [Estados y transiciones](../ARCHITECTURE.md#flujo)
6. **Entrega y uso.** Con `completed`, abre **Entrega del proyecto**. Revisa los criterios y comprobaciones, descarga el ZIP aprobado y conserva su SHA-256. Sigue **Cómo usar la entrega** dentro de un entorno aislado autorizado. Inspecciona el ZIP y revisa el README y `timba.json`. Desde la raíz del artefacto, con copias autorizadas de ambos CSV junto a `app.py`, ejecuta el comando siguiente. Abre el JSON exportado y muestra una coincidencia con ceros iniciales, un faltante, un duplicado y una diferencia con signo. Compara las nueve claves y sus importes con el oráculo. Si la descarga o el uso no pueden comprobarse, consigna ese paso como pendiente. [Descarga de artefactos](../README.md#interfaz-y-api-local)

```bash
python app.py --csv-a "$(cat listado-a.csv)" --csv-b "$(cat listado-b.csv)" > resultado.json
```

## Lectura de evidencia durante la demo

En otra terminal, sustituye `UUID_DE_LA_INTERFAZ`. La API devuelve estado, eventos y hallazgos registrados. La entrega está disponible cuando el proyecto completa. Para más de 100 eventos, vuelve a consultar con la última secuencia como `after`.

```bash
timba_get() {
  printf 'Authorization: Bearer %s\n' "$TIMBA_API_TOKEN" | curl -fsS -H @- "$1"
}
timba_get "http://127.0.0.1:8000/runtime"
PROJECT_ID=UUID_DE_LA_INTERFAZ
BASE="http://127.0.0.1:8000/projects/$PROJECT_ID"
timba_get "$BASE"
timba_get "$BASE/events?after=-1&limit=100"
timba_get "$BASE/findings"
# Después de que el estado sea completed
timba_get "$BASE/delivery"
```

Al cerrar, registra la revisión del código, el UUID, el estado final, los eventos, la elección del plano, los resultados de las sondas y, si hubo descarga, la referencia y el SHA-256. Conserva únicamente evidencia autorizada para la audiencia.

## Segunda solicitud, si hay cobertura independiente

> Necesito una aplicación web local de control interno. Registra revisiones con período, responsable, estado y observación. Permite consultar las revisiones por período y descargar los hallazgos pendientes como CSV. En un conjunto sintético con dos períodos, verifica que el filtro aísle cada período y que la exportación incluya únicamente los hallazgos pendientes del período consultado.

Usa esta variante solo con un catálogo revisado para la aplicación web y un adaptador autorizado capaz de comprobar el filtro y la exportación de forma independiente. Usa otro UUID, temas públicos habilitados y datos sintéticos. Repite el recorrido y comunica el formato que realmente elija el Arquitecto. Si falta el adaptador, deja la variante pendiente.

## Comprobación controlada si falta el despliegue

Desde la raíz del repositorio en el entorno Python de pruebas, ejecuta los casos controlados del núcleo y su transporte de descarga. En pantalla, identifica los dobles y el ZIP de prueba. Conserva la salida real de Pytest.

```bash
python -m pytest -q tests/test_mock_runtime.py tests/test_m04.py tests/test_m08_ux.py \
  tests/test_m05_composition.py \
  tests/test_m05_criteria.py tests/test_m05_artifacts.py tests/acceptance/test_ats_fixtures.py
```

Esta vista permite explicar la orquestación, la aceptación y la descarga probadas con entradas controladas. Para mostrar Deska y MCP en vivo, usa el procedimiento de Juan únicamente después de comprobar el host Deska y sus acciones autorizadas. [Procedimiento Deska y MCP](../JUAN_PROGRESS.md#deska-y-mcp)
