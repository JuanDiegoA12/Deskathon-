# Progreso

## Distribución de escritorio x86-64

El constructor incluye Fedora Cloud, la exportación Docker aprobada de Juan y las dependencias Python fijadas por SHA-256. El invitado prepara los modelos y los servicios locales. El lanzador de escritorio conserva la biblioteca en el disco privado. La demo manual de Juan conserva su expediente por ejecución. Se comprobó un arranque QEMU con SELinux, lectura del medio NoCloud y entrada al aprovisionamiento en una prueba sin red. La instalación limpia completa en cada sistema y el ZIP de AG05 en una ejecución real siguen pendientes. [Instalación y construcción](packaging/portable/README.md).

## Arranque de la demostración

El lanzador reserva 127.0.0.1:8000 antes de crear un expediente o ejecutar el preflight. Si el puerto está ocupado, muestra el motivo y termina. Uvicorn recibe el mismo socket reservado. La regresión controlada pasó con 500 pruebas Python y tres integraciones optativas omitidas. La repetición real de AG04 en Fedora sigue pendiente.

## Fase 6D · Recuperación del límite de salida de Ollama

- En Fedora, AG01, AG02 y AG03 terminaron. AG04 falló porque Ollama devolvió el motivo de finalización `length`. La captura no permite saber cuál de los archivos se truncó. Las pruebas con transportes controlados reproducen ambos casos.
- AG04 puede recuperar una vez el archivo afectado, dentro de las tres inferencias y el plazo de 1800 s del proyecto. Conserva los límites iniciales de 2048 tokens para el módulo y 1024 para las pruebas. Cuando queda contexto, el reintento admite hasta 3072 y 2048 respectivamente. Se descarta la salida incompleta, y la base privada conserva solo sus métricas para reanudación.
- El diagnóstico identifica el archivo y el límite agotado. Pasaron 499 pruebas Python y dos de Node. Quedaron tres integraciones optativas sin ejecutar. La prueba HTTP recorre el truncamiento hasta el ZIP sellado con dobles. Queda pendiente repetir la generación y comprobar el ZIP en Fedora. [Guion de la demo](docs/DEMO.md#arranque-en-fedora).

## Fase 6C · Revisión integral de la demostración

- AG01 conserva las entradas de texto incluso si el modelo las describe como archivos en disco. AG02 limita los temas al catálogo autorizado. AG03 solo puede citar las referencias presentadas y los sistemas habilitados, interpreta correctamente «aplicación local CLI» y rechaza un catálogo que carece de un criterio pedido explícitamente.
- La demo concilia las rutas pedidas y el punto de entrada de las sondas antes de registrar el diseño. Reutiliza el manifiesto del constructor modular. AG04 comprueba los bytes UTF-8 que publica. AG05 distingue fallos de aserciones de problemas de la suite y aporta al constructor un archivo concreto para reparar.
- Las revisiones independientes reprodujeron los defectos de diseño, construcción y validación. La regresión completa aprobó 492 pruebas Python y dos de Node. Tres integraciones reales optativas quedaron omitidas. La prueba HTTP recorre la demo, verifica el plan privado, cubre una reparación y comprueba la huella y los archivos del ZIP con transportes y sandbox dobles. Pendiente repetir en Fedora con el runtime real.

## Fase 6B · Temas de búsqueda autorizados del Investigador

- En la segunda ejecución de la demo en Fedora, AG01 terminó y AG02 falló con `invalid_output`. La interfaz mostró «El plan de búsqueda incluye temas no autorizados». El esquema del Investigador aceptaba cualquier texto y el núcleo lo rechazaba al contrastar el plan con la lista del proyecto.
- AG02 ahora incluye en el esquema solo los temas autorizados para el proyecto. El núcleo sigue comprobando el plan completo antes de llamar al buscador y rechaza cualquier tema nuevo si un proveedor ignora el esquema. El transporte controlado de Ollama reproduce la clase de fallo y comprueba el avance al Arquitecto con `CSV`.
- Pasaron 482 pruebas Python y dos de Node. Tres integraciones optativas quedaron omitidas. La revisión 6C integra esta corrección. [Guion de la demo](docs/DEMO.md#arranque-en-fedora).

## Fase 6A · Corrección del Analista

- Juan confirmó el preflight en Fedora. En la primera ejecución real de `CSV_DUPLICADOS`, el proyecto `dd307e47-868b-4141-82ef-4edeb611beeb` terminó en `failed` con `requirements_incomplete` e `invalid_input`. AG01 registró `ok=true` para `20e98716-63cb-57eb-a437-7ebd80bf9148`. El Investigador y las etapas posteriores no se ejecutaron.
- La respuesta de SQLite se conserva íntegra en `tests/fixtures/analysis_phase6a.json`. El primer supuesto faltante repetía un ejemplo del prompt y el segundo reformulaba el ejemplo de entregables. El replay anterior a la corrección reprodujo el bloqueo, pues la normalización solo descartaba contradicciones reconocidas y dejaba que afirmaciones no sustentadas llegaran al orquestador.
- El prompt pasó de 808 a 618 bytes. AG01 conserva requisitos, sus entregables y decisiones explícitas, distingue texto de archivos y mantiene entrada y salida separadas. El replay reconoce `--csv` como texto y JSON como salida y llega al Investigador. Se conservan los bloqueos por dependencias reales, la exportación CSV opcional y sus controles de seguridad, los cuatro puertos y los catálogos de aceptación.
- Verificación con dobles y pruebas locales. Pasaron 480 pruebas Python y dos de Node, con tres integraciones reales optativas omitidas. Queda pendiente repetir la demo con un proyecto nuevo en Fedora tras publicar esta corrección. [Procedimiento](docs/DEMO.md#arranque-en-fedora).

## Fase 6 · CSV_DUPLICADOS y reparación sintáctica

- La demo selecciona exclusivamente `CSV_DUPLICADOS`. El operador controla 11 sondas sintéticas con observaciones de proceso y resultados explícitos. El plan M11 conserva sus entradas y oráculos en SQLite. El Desarrollador solo recibe el contrato público. ATS conserva su propio catálogo y sus archivos.
- El constructor modular puede pedir una sola corrección sintáctica del archivo rechazado por intento. Analiza Python sin ejecutarlo, usa el mismo modelo y valida la nueva respuesta antes de ensamblar. La base privada contabiliza hasta tres inferencias por proyecto, incluso fallos, dentro de 1800 s acumulados y con los límites de tokens vigentes. Una respuesta recuperable se vuelve a validar al reanudar. Las llamadas sin respuesta recuperable siguen consumidas.
- Pasaron 461 pruebas Python y dos de Node. Quedaron tres integraciones reales optativas sin ejecutar. La revisión independiente reprodujo problemas de reanudación ya cubiertos por regresión y señaló dos casos CSV que se añadieron al catálogo. Se comprobó la sintaxis del guion de Fedora.
- Juan ejecutará el [procedimiento de Fedora](docs/DEMO.md#arranque-en-fedora) con la infraestructura existente. Quedan pendientes el preflight en su equipo, la generación de extremo a extremo, la validación real del candidato y su ZIP. La fase 6 parte de `b55f5e5` y queda lista localmente para solicitar publicación en `feature/matu-core`.

## Fase 5G · Generación ATS modular detenida en el archivo principal

- El constructor local distingue los archivos que solicita al modelo del manifiesto reservado. La modalidad modular explícita obtiene un plan del Blueprint, pide un archivo por inferencia y usa los mecanismos existentes para ensamblar y validar el paquete.
- Ollama recibió solo la solicitud de `app.py` con `qwen2.5-coder:3b`. Respondió en 341,100 s, con 949 tokens de entrada, 520 de salida, fin `stop` y costo de API USD 0. El JSON era válido, pero el código tenía una llave sin cerrar en la línea 37.
- El proyecto aislado cerró en `failed`. No hubo segunda inferencia, candidato, reparaciones, pytest del candidato, sondas ATS, Verificador ni ZIP. Se verificó Docker rootless y pasaron 412 pruebas Python y dos JavaScript. [Diagnóstico, evidencia y reproducción](JUAN_PROGRESS.md#fase-5g--generación-modular-del-desarrollador).

## Fase 5F · Presupuesto de Ollama verificado y salida ATS rechazada

- Se conservó el límite por defecto de 1024 tokens y se hizo configurable para desarrollo JSON local. La prueba usó `qwen2.5-coder:3b`, 8192 tokens de contexto, 3072 de salida, hasta 1800 s de inferencia y costo de API USD 0.
- El único POST terminó en 182,038 s con 1013 tokens de entrada, 141 de salida y fin `stop`. El JSON declaró cuatro archivos con solo marcadores `...` e incluyó `timba.json`, reservado para el manifiesto que escribe Timba. El constructor rechazó la respuesta antes de guardar un candidato.
- El proyecto aislado cerró en `failed`. No hubo reparaciones, Verificador, pytest del candidato, sondas ATS ni ZIP. El control de Docker rootless y la huella del modelo pasaron. Regresión con 388 pruebas Python y dos JavaScript aprobadas. [Diagnóstico, evidencia y comando exacto](JUAN_PROGRESS.md#fase-5f--presupuesto-del-desarrollador-y-prueba-ats-aislada).

## Fase 5E · Construcción ATS detenida en el Desarrollador

- Se reutilizaron el Blueprint aprobado de la fase 5D y los resultados históricos íntegros de Analista e Investigador. Los dos proyectos de prueba arrancaron en `building` con el runtime real de producción.
- El primer POST con `qwen2.5-coder:3b` agotó 300 segundos. La recuperación recibió JSON truncado en 469,209 segundos, con 1300 tokens de entrada, 1024 de salida y fin `length`. Los dos proyectos cerraron en `failed`, con costo de API USD 0.
- Se comprobaron los límites efectivos de Docker rootless. La generación quedó sin candidato, reparaciones, validación, sondas ATS ni ZIP. Pasaron 382 pruebas Python y dos JavaScript. [Procedencia, evidencia y reproducción](JUAN_PROGRESS.md#fase-5e--construcción-y-verificación-ats-aisladas).

## Fase 5D · Blueprint ATS válido en prueba real aislada

- **Diagnóstico y corrección.** El Arquitecto de la ejecución histórica recibió JSON que el puerto pudo leer y Pydantic rechazó. La respuesta original no se conservó. El contrato con catálogo ahora pide solo IDs de criterio y mantiene las definiciones canónicas y la compuerta de cobertura.
- **Resultado real.** Un solo POST local con Qwen3 y los resultados originales de Analista e Investigador produjo un Blueprint CLI con `ATS_RECONCILIACION`. La compuerta previa aprobó el diseño y el prompt de construcción quedó dentro del presupuesto. Tiempo 113,16 s, 1103 tokens de entrada, 166 de salida, fin `stop` y costo API USD 0.
- **Verificación.** 377 pruebas Python y dos JavaScript aprobadas. La ejecución de construcción y verificación ATS queda pendiente. [Evidencia y comando](JUAN_PROGRESS.md#fase-5d--arquitecto-aislado-y-compuerta-previa-a-construcción).

## Fase 5C · Requisitos del Analista

- **Corrección.** El Analista separa insumos, entregables, formatos de entrada y salida, criterios y decisiones delegadas. Los requisitos explícitos verificables corrigen contradicciones puntuales. La compuerta sigue bloqueando la información verdaderamente indispensable o pendiente de aclarar.
- **Evidencia.** 368 pruebas Python y dos JavaScript aprobadas. Qwen3 completó la inferencia aislada con dos falsos faltantes restantes y Coder agotó su plazo. La respuesta original de Qwen3 aprobó las siete comprobaciones al revalidarla offline con el ajuste final.
- **Pendiente.** Confirmar el ajuste final en vivo antes de repetir la fábrica completa. [Métricas, evidencia y comandos](JUAN_PROGRESS.md#fase-5c--requisitos-del-analista-y-revalidación-aislada).

## Fase 5B · Demostración ATS detenida en análisis

- **Resultado real.** El proyecto `6ab5f7b1-4ba5-4d67-8c56-fa6e5a41eadc` conservó `required_format=cli` y cerró en `failed`. El Analista marcó como ausentes tres requisitos presentes en la solicitud. La inferencia local de `qwen3:1.7b` tardó 99,05 s, con 409 tokens de entrada y 352 de salida. Costo de API USD 0.
- **Verificación.** Antes de la demo pasaron 354 pruebas Python y dos JavaScript. Docker rootless, la imagen aprobada, Ollama, los modelos instalados y SearXNG pasaron el preflight. El código del panel aceptó el estado exportado `failed`.
- **Pendiente.** Corregir la clasificación de faltantes y exportación del Analista antes de otra ejecución. La demostración terminó con cero reparaciones, sin candidato ni ZIP. [Causa, evidencia y comando exacto](JUAN_PROGRESS.md#fase-5b--ejecución-real-ats-detenida-en-el-analista).

## Fase 5A · Compuerta de diseño antes de building

- **Corrección.** Timba conserva formatos obligatorios, acota el esquema del Arquitecto al catálogo aplicable y bloquea la transición a `building` si el diseño contradice la solicitud o la cobertura autorizada. El evento `design_rejected` persiste la causa y no consume reparaciones de código.
- **Verificación.** 354 pruebas Python aprobadas, tres opt-in omitidas y dos pruebas JavaScript aprobadas. La suite determinista confirma la transición de una CLI ATS cubierta y el rechazo de un diseño web incompatible sin invocar al Desarrollador.
- **Pendiente.** La prueba ATS con inferencia real y las mediciones de rendimiento corresponden a la siguiente ejecución. [Diagnóstico, contratos, medición offline y comando](JUAN_PROGRESS.md#fase-5a--formato-obligatorio-y-validación-antes-de-construir).

## Fase 5 · Primera ejecución ATS con el runtime local

- **Composición.** Selección explícita con `RuntimeBindings`, Qwen3 local para tareas estructuradas, Coder local para construcción, y las compuertas de cobertura y seguridad existentes. OpenCode mantiene su composición principal.
- **Resultado real.** Tres proyectos registrados en SQLite. Los primeros dos cerraron por timeout del Analista y del Arquitecto, respectivamente. El tercero completó tres agentes y quedó en `failed` cuando la compuerta rechazó el diseño `web_app` sin cobertura ATS. El intento de construcción terminó antes de invocar Coder. No se publicaron artefactos.
- **Verificación.** 323 pruebas Python y dos JavaScript aprobadas. La exportación terminal se importó con el código real del panel; Deska Desktop queda pendiente. [Evidencia, contrato pendiente y comando exacto](JUAN_PROGRESS.md#fase-5--primera-ejecución-ats-con-el-runtime-local).

## Fase 4C · Coder local en la prueba de suma

- **Resultado real.** `qwen2.5-coder:3b` aprobó el paquete sintético de suma en la generación inicial. Pytest aprobó una prueba con cuatro aserciones y la sonda independiente aprobó cinco casos en Docker rootless. La construcción tardó 108,44 s y consumió 248 tokens de entrada y 293 de salida. Costo de API USD 0.
- **Implementado.** El adaptador admite la selección explícita de Coder con huella aprobada y rechaza reparaciones idénticas al candidato previo con registro de operación y referencia. OpenCode sigue como principal. El resultado de Coder se limita a la suma. Su capacidad de reparación queda sin medir.
- **Verificación.** 320 pruebas Python aprobadas, tres opt-in omitidas por defecto y dos pruebas JavaScript aprobadas. La sonda opt-in del candidato pasó por separado. [Comparación, procedencia y configuración](JUAN_PROGRESS.md#fase-4c--evaluación-de-un-modelo-local-de-programación).

## Fase 4B · Respaldo local con Ollama

- **Implementado.** `OllamaBuildRunner` crea candidatos Python con JSON estructurado, conserva el contrato de construcción y registra modelo, consumo y huellas. La elección del respaldo es explícita y OpenCode sigue como principal en M05.
- **Resultado real.** `qwen3:1.7b` produjo cuatro archivos. La función pasó cinco casos independientes en Docker rootless. Los cuatro tests generados fallaron por un import omitido. La primera reparación devolvió archivos idénticos y la segunda produjo un paquete rechazado. Ningún candidato obtuvo aprobación integral.
- **Pruebas y pendiente.** 318 pruebas Python aprobadas, tres opt-in omitidas por defecto y dos JavaScript aprobadas. La sonda opt-in pasó por separado. La activación en el orquestador y el fallback automático requieren coordinación. [Evidencia y configuración](JUAN_PROGRESS.md#fase-4b--motor-local-de-desarrollo-con-ollama).

## Fase 4 · Prueba real de OpenCode aislado

- **Resultado.** OpenCode alcanzó Big Pickle tras la verificación de tarifa cero y recibió HTTP 429. La ejecución de la suma sintética terminó sin archivos ni pruebas del candidato.
- **Aislamiento.** Las sondas verificaron Docker rootless, la imagen y los límites. La política temporal de OpenCode ahora permanece legible por el usuario del contenedor con `umask 077` y montada en solo lectura. El preflight corregido pasó sin inferencia.
- **Pruebas y pendiente.** 288 pruebas Python aprobadas, dos opt-in omitidas y dos JavaScript aprobadas. La generación, la recuperación y pytest del candidato dependen de que se restablezca la cuota gratuita. [Evidencia de fase 4](JUAN_PROGRESS.md#fase-4--prueba-real-del-motor-aislado).

## Fase 3 · Deska y MCP

- **Implementado.** El puente importa el JSON público, guarda el vínculo en la SQLite de Timba y consulta el estado completo desde el almacenamiento. La asociación es idempotente y no inicia ejecución.
- **Evidencia.** 287 pruebas Pytest aprobadas y dos integraciones opt-in omitidas. Dos pruebas JavaScript aprobadas. La verificación de esta fase fue local.
- **Compatibilidad.** El panel conserva el esquema 1. Se puede consultar `analyzing` en la CLI. Su exportación queda pendiente hasta que el proyecto avance o el panel amplíe las etapas admitidas. [Comandos y estado de Deska](JUAN_PROGRESS.md#fase-3--vínculo-persistente-entre-deska-y-timba).

## Fase 2 · Runtime de Juan

- **Arranque real.** La composición `TrustedDeployment` carga las sondas ATS. Docker rootless, Ollama y SearXNG pasaron sus comprobaciones. Uvicorn en loopback devolvió un diagnóstico disponible bajo autenticación M10.
- **Bloqueo.** OpenCode v2.5.1 llegó al proveedor con el precio cero confirmado, pero este devolvió HTTP 429 por cuota gratuita agotada. La demo ATS y la comprobación en Deska Desktop quedan pendientes.
- **Evidencia.** 278 pruebas Pytest aprobadas y dos omitidas por defecto. Las dos integraciones opt-in y las dos pruebas del panel pasaron por separado. Consulta [configuración y próximos pasos](JUAN_PROGRESS.md#fase-2--activación-operativa-de-m05m10).

## Integración local · M11 y misión final

- **Base y respaldo.** La rama local `integration/matu-juan-final` parte de `1eea6be`, que añade cinco commits de Juan sobre el SHA publicado de Matu `349998b`. Ambas referencias se confirmaron en el remoto. La suma de los tres archivos del respaldo pasó y el parche y el archivo de nuevas rutas coinciden con el checkout original de Matu. Se corrigió un import de `RuntimeFailure` que impedía cargar el constructor.
- **M11.** Credenciales individuales revocables, propiedad y aislamiento de expedientes, migración explícita, planes por proyecto fijados en SQLite, registro de observaciones por tecnología y normalización de escáneres. Los adapters reales siguen en la infraestructura de Juan. Se conservaron M10, ATS, los cinco agentes, el constructor modular y Deska.
- **Ejecución real.** La última evidencia publicada de la fase 5G muestra un rechazo por sintaxis antes del Verificador. La rama consultada aún carecía del contrato y sondas `CSV_DUPLICADOS`. El host de Matu carece de Docker rootless, Ollama y SearXNG activos. No se inició una demostración adicional ni se produjo ZIP real. La [composición y el procedimiento](docs/DEMO.md#primera-demostración-integrada) están preparados para que Juan habilite el catálogo y coordine un único proyecto.
- **Verificación final.** 451 pruebas Python aprobadas y tres omitidas (Ollama, Docker rootless y candidato local de suma). Dos pruebas Node aprobadas. Las pruebas cubren aislamiento por usuario, descargas, planes CLI distintos, ATS, observaciones por formato y escáneres. Una sonda de control comprobó que `CSV_DUPLICADOS` se puede seleccionar sin exigir `ATS_RECONCILIACION`. El catálogo real de Juan queda pendiente. La política de escaneo queda fijada con el plan.
- **Publicación.** La integración `b55f5e5` se publicó en `feature/matu-core` mediante avance rápido. GitHub confirmó a `mateocumbe-jpg` como autor y committer. [Referencias, controles y límites](docs/SECURITY.md#controles-m11-y-procedencia).

## M10 · Defensa en profundidad

- **Fábrica.** Token Bearer local obligatorio, validación de cliente, Host y Origin, límite de cuerpo, errores públicos saneados y SQLite privada. Los flujos de la interfaz preservan la autenticación también para descargar. Se bloquean credenciales reconocibles antes de transferir entradas o resultados estructurados a la siguiente etapa.
- **Entrega.** Perfil por formato y alcance determinado por el núcleo, compuerta de seguridad con observaciones independientes y sello SHA-256 del ZIP. La validación falla si falta evidencia aplicable o cambia el candidato. El ATS conserva sus insumos y resultados esperados bajo control del operador y agrega una observación de entrada inválida.
- **Evidencia y límites.** [Modelo de amenazas, matriz y puesta en marcha](docs/SECURITY.md). Se verificó el flujo HTTP y un ZIP sintético sellado. Los adaptadores de Juan conservan sus archivos. Los servicios aislados, la prueba íntegra del ATS y los escáneres externos quedan pendientes.

## M09 · Auditoría para la primera ejecución real

- **ATS.** El criterio público ahora explicita ceros iniciales, lado ausente, salida 0 y stderr vacío. Conserva entradas y resultados esperados en las sondas del operador. El [checklist para Juan](README.md#checklist-de-primera-ejecución) y el guion distinguen disponibilidad, generación, aprobación y uso del ZIP.
- **Auditoría.** En navegador, el núcleo guardó un borrador sin runtime, lo mostró en la biblioteca, permitió reabrirlo y confirmó la cancelación. Las pruebas controladas cubren los relevos entre agentes, las sondas autorizadas, checkpoints, reparaciones y descarga. El catálogo ATS cubre la CLI. Otros formatos dependen de las sondas y mecanismos de observación que autorice el operador.
- **Pendiente.** Juan sigue publicado en `c565708`. En el host comprobado no respondieron Timba, Ollama ni SearXNG, faltaban Docker rootless y OpenCode y no estaba configurado `TrustedDeployment`. Sigue pendiente validar la imagen con Pytest, la generación ATS, el ejemplo del README generado y la descarga real.

## Continuación tras INC01 · Cobertura antes de generar

- La composición local verifica el blueprint persistido y su cobertura antes de invocar OpenCode. Si falta cobertura, registra qué criterios requieren validación adicional. El Verificador mantiene el mismo control sobre los candidatos y su checkpoint.
- La rama predeterminada es `feature/matu-core`. Las dos ramas anunciadas por GitHub carecían de atribuciones de `@timba` en autores, committers y coautorías. GitHub no anunció tags ni referencias de PR, y la API no devolvió pull requests. Las estadísticas recalculadas mostraron solo a Matu y Juan. La lista de contribuyentes aún devolvía datos previos. [Plazo de actualización de GitHub](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-a-projects-contributors#contributor-data-is-stale-after-history-changes)
- Verificación local con 221 pruebas Pytest aprobadas y dos omitidas por requerir servicios reales. Node aprobó dos pruebas y la comprobación de sintaxis.
- El host comprobado sigue sin responder en los puertos de Timba, Ollama y SearXNG. El despliegue y la generación real quedan pendientes de la infraestructura de Juan.

## M08 · Cierre funcional del núcleo

- **Aceptación.** Núcleo en `ff79761`. El catálogo del operador vincula pruebas a formato e ID estable, fija el significado de cada criterio y exige los IDs obligatorios. Cada caso verifica observaciones de salida, código y errores. Los criterios sin cobertura requieren validación adicional y bloquean la entrega. El primer catálogo ATS usa dos CSV sintéticos, el oráculo versionado y una segunda entrada en orden invertido. Los cuatro puertos públicos conservan sus firmas.
- **Investigación y entrega.** El Arquitecto recibe menciones acotadas de funcionalidades, componentes y normas y declaraciones de licencia reconocidas. La interfaz proyecta fuentes y procedencia, formato, enfoque y entregables, información pendiente y comprobaciones rechazadas. La entrega aprobada enlaza el ZIP y orienta al usuario hacia las instrucciones incluidas.
- **Verificación.** Pytest: 217 aprobadas, dos pruebas de servicios reales omitidas y una advertencia de deprecación de TestClient. Node: dos pruebas aprobadas y sintaxis correcta. Se comprobó la comparación con el oráculo ATS usando observaciones controladas, el rechazo de un importe incorrecto y la descarga de prueba. La generación ATS con servicios reales y el ZIP correspondiente siguen pendientes.
- **Disponibilidad.** La rama remota de Juan seguía en `c565708`. El host consultado no respondió en los puertos de Timba, Ollama y SearXNG. Faltaban el socket rootless, Docker, OpenCode y las variables `TIMBA_RUNTIME_FACTORY` y `TIMBA_M05_DEPLOYMENT`. Juan es responsable de desplegar y operar la infraestructura. La comprobación no alcanza su computador.
- **Traspaso.** [Arranque y entrega a Juan](README.md#arranque-del-runtime-local), [aceptación sintética](docs/aceptacion-ats.md), [guion de demo](docs/DEMO.md) y [pitch](docs/PITCH.md).

## M07 · Preparación final del núcleo

- **Núcleo.** Plazos de inferencia configurables por agente. La composición local fija 60 s para Analista e Investigador y 180 s para Arquitecto, a partir de los 81,9 s observados en M06. Los cuatro puertos conservan sus firmas. Prompts más concisos y JSON compacto, con la misma validación Pydantic.
- **Investigación y formato.** El Arquitecto recibe señales técnicas por referencia y procedencia sin texto web libre. Las pruebas ejercitan web, extensión, script y un ERP autorizado, con respuestas controladas. La calidad de la selección por el modelo local queda pendiente de una nueva ejecución real.
- **Interfaz.** Diagnóstico de arranque para despliegue, Docker rootless, imagen, Ollama y búsqueda SearXNG. El diagnóstico protege detalles internos y permite guardar la solicitud. La guía de [arranque local](README.md#arranque-del-runtime-local) documenta cómo iniciar y consultar el proceso en el equipo de Juan.
- **ATS.** Los [casos sintéticos independientes](docs/aceptacion-ats.md) fijan resultados para duplicados, faltantes, diferencias decimales y exportación. El operador debe vincular las sondas de confianza a los criterios del blueprint vigente. Una exportación a archivo o interfaz que el runner actual no pueda observar requiere el adaptador de confianza correspondiente.
- **Verificación.** Pytest: 207 aprobadas, dos pruebas de servicios reales omitidas y una advertencia de deprecación de TestClient. Node: dos pruebas aprobadas y sintaxis de la interfaz correcta. La descarga HTTP quedó cubierta con un ZIP de prueba. Sin generación real ni ZIP de ATS en este hito.
- **Entrega a Juan.** La referencia remota de Juan consultada durante M07 era `c565708`. Falta un despliegue operativo con Docker rootless e imagen validada, Ollama local, SearXNG y `TrustedDeployment` con OpenCode aislado, comprobación de precio cero y sondas independientes. El arranque en su computador queda pendiente de esos componentes.

## M06 · Activación operativa

- **Host.** Linux Mint 22.3 x86_64, 7.6 GiB de RAM y systemd. Cgroup v2 con delegación `cpu memory pids` y 65 536 UIDs/GIDs subordinados. La sesión autorizada consultó el host local. Juan sigue publicado en `c565708` y la rama remota de Matu en `89ae047`. El merge de M05 se mantiene local.
- **Ollama.** El paquete oficial 0.40.21 se verificó por SHA256 y arrancó en loopback desde `/tmp/timba-ollama.yUqYF3HR`, con su estado aislado de la carpeta personal y la nube deshabilitada. Se descargó `qwen3:1.7b` (1 359 293 444 bytes, digest `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`). La prueba opt-in `TIMBA_TEST_OLLAMA=1 python -m pytest -q tests/test_juan_runtime_integration.py -k ollama` pasó. Analista e Investigador devolvieron JSON válido con insumos sintéticos, con cuatro requisitos y dos datos pendientes en Analista y cuatro consultas **planificadas** en Investigador. No se ejecutaron búsquedas. El Blueprint agotó los 60 s predeterminados. El reintento de diagnóstico con plazo de 150 s produjo un Blueprint válido en 81,9 s, de formato script y cuatro criterios. El plazo del producto sigue en 60 s. Los servicios temporales se cerraron después de medir. Para volver a levantar el Ollama temporal, ejecutar `bash /tmp/timba-ollama.yUqYF3HR/serve-local.sh` mientras exista el caché. Los resultados fueron conservados en `schema-results.txt`, `blueprint-retry.txt` e `inference.txt` dentro de ese directorio.
- **Docker rootless · Matu.** `command -v docker dockerd newuidmap newgidmap` no encontró los binarios. El servicio y los sockets locales están ausentes. El administrador del host debe provisionar `uidmap`, Docker Engine y los componentes rootless. Después, `systemctl --user status docker` y `docker --context rootless info` deben confirmar el daemon, rootless, seccomp y cgroup v2 con límites efectivos. Falta también aprobar una imagen de validación por ID local. [Prerrequisitos oficiales](https://docs.docker.com/engine/security/rootless/#prerequisites)
- **SearXNG · Matu.** `127.0.0.1:8888` no respondió y el proceso carece de un endpoint autorizado. Una vez disponible Docker rootless, usar el procedimiento local del README con la imagen oficial amd64 `docker.io/searxng/searxng@sha256:eb77135f06a2af8b586fd3eecc476bf24e91b337b39624bff4dc4b93bd95c09f`, consultada en el registro oficial. Esperar una respuesta JSON válida a una consulta pública del proyecto. [Imagen oficial](https://hub.docker.com/r/searxng/searxng/tags)
- **OpenCode · Juan.** `command -v opencode` no devolvió un binario y `TIMBA_M05_DEPLOYMENT` está ausente. Juan debe provisionar un ejecutor para `IsolatedOpenCode` con workspace exclusivo, herramientas y red restringidas, y un comprobador de precio cero vigente. La fábrica espera esas capacidades y las sondas aprobadas. No se habilitó ejecución en el host. [Contrato M04/M05](CONTRACTS.md#integración-local-m05)
- **Generación y entrega.** No se inició la solicitud de conciliación ATS con servicios reales. El ZIP sintético de M05 sigue siendo evidencia separada del transporte de descarga.

## M05 · Integración local

- **Ventana.** 11 de diciembre de 2026, 08:57–13:57 (Guayaquil). Se trabajó hasta agotar las comprobaciones útiles disponibles sin ampliar permisos ni esperar artificialmente.
- **Integración.** Merge local `92ebc02` de Matu `89ae047` y Juan `c565708`, con ancestro `0b542f8`. Respaldo `backup/matu-core-pre-m05`. La prueba preexistente de Deska se ajustó para aportar un resultado completado válido según Matu. Los puertos públicos se conservaron.
- **Implementado.** Fábrica M05, Ollama local estructurado, autorización de construcción por ejecución, cancelación, evidencia por criterio con casos de confianza y ZIP estable de referencias aprobadas.
- **Pruebas.** Pytest 200 aprobadas, 0 fallidas y 2 omitidas por falta de Ollama y Docker rootless. Node 2 aprobadas. En navegador se comprobó que la interfaz comunica la falta de configuración del runtime.
- **Prueba HTTP.** Uvicorn respondió 200 con un ZIP sintético de 148 bytes y contenido idéntico al fixture. UUID `8c5c43ac-90de-4abd-9b17-a2718e5bdc6d`, referencia `c72f70a3-6470-422b-824a-627012dd2d29`, SHA256 `b615c070e93b463caaa596a6f8d858123b70db1d1fd5efc8784365a6e8aed301`. El expediente y archivo pertenecían a un directorio temporal.
- **Bloqueos.** El entorno tiene cgroup v2, pero carece de Docker rootless operativo y de una imagen aprobada. Los puertos loopback 11434 y 8888 no respondieron. Falta un ejecutor aislado de OpenCode con salida limitada, una comprobación de precio vigente y sondas aprobadas para el blueprint real. No hubo ejecución del proyecto ATS. El host Deska y MCP no se ejecutaron.
- **Siguiente tarea.** Aprovisionar el contexto rootless, la imagen, Ollama y SearXNG autorizados. Validar el ejecutor y el verificador de precio antes de autorizar el proyecto sintético de extremo a extremo.

[Configuración](README.md#composición-m05) · [Contratos](CONTRACTS.md#integración-local-m05) · [Avance de Juan](JUAN_PROGRESS.md)
