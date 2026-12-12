# Demo M08 · De una solicitud a software verificable

Muestra una conciliación con dos listados sintéticos inspirados en el Anexo Transaccional Simplificado (ATS). El ejercicio cubre el cruce contable y su exportación. Una operación tributaria real requiere revisar sus reglas, fuentes y formatos con especialistas. [Casos y oráculo de aceptación](aceptacion-ats.md)

## Primera demostración integrada

La fase 6 usa el criterio `CSV_DUPLICADOS` y un proyecto nuevo. El catálogo de aceptación queda fijado en SQLite antes de llamar al Desarrollador. El perfil de ATS es independiente. [Contrato M11](../CONTRACTS.md#identidad-planes-y-observaciones-m11)

### Arranque en Fedora

Desde la raíz del checkout de fase 6, con la imagen local que Juan aprobó y el entorno `.venv` existente, ejecuta:

```bash
TIMBA_M05_DOCKER_IMAGE="$(docker --context "${TIMBA_DOCKER_CONTEXT:-rootless}" image inspect \
  --format '{{.Id}}' timba-sandbox:local)" bash scripts/demo_fase6.sh
```

Si ya tienes el SHA-256 aprobado registrado, puedes usar ese valor directamente. El script verifica que coincida con el ID actual de `timba-sandbox:local`, comprueba SELinux Enforcing, las huellas de los dos modelos en Ollama y una consulta pública a SearXNG. Comprueba dentro del sandbox la ejecución sin red, el usuario no privilegiado, seccomp, el volumen de solo lectura, Python y Pytest y los límites de CPU, memoria y procesos. Si falla un requisito, el script termina antes de habilitar la interfaz. El guion no cambia SELinux ni el firewall. OpenCode queda instalado para los despliegues que lo usan, mientras esta demo usa el constructor modular Ollama. El arranque y el preflight no hacen inferencias.

El guion crea un directorio privado bajo el hogar, con SQLite, artefactos y un token nuevo en el archivo `token` con permisos privados. Muestra la ruta del archivo sin mostrar el token. Uvicorn escucha en `127.0.0.1:8000`. Los valores predeterminados son el contexto Docker `rootless`, Ollama `http://127.0.0.1:11434` y SearXNG `http://127.0.0.1:8888/search`.

### Contrato público de CSV_DUPLICADOS

- Invocación `python app.py --csv '<texto CSV>'`. El CSV usa encabezado exacto `clave,importe`, comillas CSV y dos campos no vacíos por fila. El encabezado solo es válido. Las claves son texto exacto, incluidos los ceros iniciales. El importe está presente y no interviene en el conteo.
- Si la entrada es válida, stdout contiene exclusivamente `{"duplicados": {"<clave>": <cantidad>}}`. El objeto raíz tiene solo la propiedad `duplicados`, cuyo valor es un mapa de claves a enteros de al menos 2. El entero cuenta **todas** las apariciones. Sin duplicados devuelve `{"duplicados": {}}`. El orden de las filas y el orden de las propiedades JSON son irrelevantes. Código de salida 0 y stderr vacío.
- Si la entrada es inválida, el código de salida es 2, stdout queda vacío y stderr contiene exactamente `entrada CSV inválida` seguido de un salto de línea. El programa usa la biblioteca estándar de Python y se entrega con `tests/test_app.py` y `README.md`. Timba genera el manifiesto `timba.json`.

### Recorrido y evidencia

1. Abre Timba, introduce el token y confirma que el motor está disponible. Selecciona el tema público `CSV`. Crea un proyecto con esta solicitud y pulsa **Iniciar ejecución**.

   > Necesito una herramienta de línea de comandos en Python que reciba en `--csv` el texto CSV con columnas `clave,importe` y devuelva en JSON cuántas veces aparecen las claves repetidas. Conserva los ceros iniciales, cuenta todas las apariciones y rechaza entradas inválidas. Entrega `app.py`, `tests/test_app.py` y `README.md`. Usa solo la biblioteca estándar en la aplicación y procesa datos sintéticos, sin llamar a servicios externos.

2. Conserva UUID, eventos, fuentes y diseño. El formato esperado es `cli` y el único criterio del catálogo es `CSV_DUPLICADOS`. Los casos y sus resultados esperados se usan solo en la validación independiente.
3. El Desarrollador dispone de **3 inferencias en total y 1800 s de plazo de proyecto**, desde la primera reserva hasta el vencimiento. Incluye llamadas fallidas y reparaciones del Verificador. El contexto es de 8192 tokens. La primera llamada admite hasta 2048 tokens de salida para el módulo y 1024 para la suite. Si falla la sintaxis o la respuesta queda truncada, puede recuperar solo el archivo afectado una vez por intento. Un reintento por truncamiento pide un archivo conciso desde cero y admite hasta 3072 tokens para el módulo o 2048 para la suite, sujetos al contexto. El presupuesto de API es USD 0. Conserva el UUID y las líneas `modular inference` del registro. El registro de truncamiento identifica archivo, consumo y límite sin incluir el fragmento generado.
4. Revisa la ejecución de Pytest y las sondas en Docker rootless, el resultado de los controles de seguridad y la huella SHA-256 del ZIP. Si se aprueba, descarga desde la interfaz y guarda el archivo y la huella. Consulta su README y ejecuta una entrada sintética de tu elección dentro del sandbox aprobado. Si se rechaza, conserva el diagnóstico y la última etapa alcanzada.

Juan ya verificó el preflight en Fedora. La ejecución más reciente completó AG01, AG02 y AG03. AG04 se detuvo porque Ollama alcanzó el límite de salida. Las pruebas de desarrollo recorren desde la solicitud hasta la descarga del ZIP con transportes controlados, incluida la recuperación tras un truncamiento. Queda pendiente repetir en Fedora para confirmar la generación autónoma, la validación aislada del candidato generado y la descarga real de su ZIP.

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
