# Avance de Juan · 12 de diciembre de 2026

## Fase 5G · Generación modular del Desarrollador

### Diagnóstico y contrato

La fase 5F entregó al modelo un Blueprint y requisitos que enumeraban `timba.json` como entregable. El mensaje del constructor decía que Timba lo creaba a partir del manifiesto y el validador reservaba la ruta. El modelo devolvió esa ruta junto con archivos que solo contenían `...`. Las instrucciones de los roles no incluían un ejemplo de archivo con puntos suspensivos. La respuesta registrada sí contenía esos marcadores.

El constructor separa el manifiesto del sistema en la vista que recibe el modelo. `OllamaBuildRunner(modular=True)` planifica un módulo Python raíz, una suite y un README a partir de los nombres del Blueprint y los entregables declarados, para CLI o script. El plan rechaza rutas inseguras, reservadas y estructuras que exceden ese alcance. Se mantiene disponible el modo anterior y OpenCode sigue como motor principal.

El modo modular pide el contenido de un solo archivo en un esquema JSON estricto. Antes de la segunda inferencia comprueba el tamaño, la sintaxis, la presencia de implementación y los imports del primer archivo sin ejecutar Python generado. Envía a la segunda inferencia el contrato público, las firmas y los argumentos extraídos del código, sin compartir su implementación ni las sondas independientes. Las pruebas deben importar y usar el módulo y contener una aserción sobre valores o llamadas. El README usa el punto de entrada y los argumentos observados. Timba materializa `timba.json`, sella y almacena el paquete completo con los mecanismos existentes.

Las reparaciones modulares necesitan un diagnóstico que identifique un único componente. Se conserva la suite al reparar la implementación y se conservan las firmas y argumentos. El orquestador vuelve a validar el paquete entero. Los diagnósticos sin un componente identificable y los candidatos idénticos o fuera de los límites se rechazan.

### Prueba aislada y presupuesto

El proyecto de prueba `60d2f4ed-909f-4408-abe9-5528bc744235` reanudó en `building` con el Blueprint aprobado de fase 5D y los resultados íntegros del Analista e Investigador del proyecto `3e0fd4be-84c8-4c5c-b994-53b9d1b90162`, leídos desde SQLite en modo inmutable. El SHA-256 del Blueprint es `7adfc745194bae121252edabe01cfbe830dd8fc8f5c187b0d68bcd5e543d45c0`. Se recuperó el plan `app.py`, `tests/test_app.py`, `README.md` y `timba.json`.

Se seleccionó Ollama local con `qwen2.5-coder:3b`, huella `f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225`, contexto 8192, salida máxima 2048 para la implementación y 1024 para pruebas, temperatura 0. La primera solicitud tenía 3378 bytes y un límite conservador de 3918 tokens de entrada incluida la plantilla. La prueba dispuso de tres inferencias como máximo, compartidas entre la construcción y las reparaciones, y 1800 s acumulados. Se verificaron Docker rootless y la imagen aprobada con 1 CPU, 512 MiB, 64 procesos, seccomp, solo lectura y aislamiento de red. Costo de API USD 0 con `FREE_ONLY=true` y `MAX_COST_USD=0`.

### Resultado real

| Inferencia | Tiempo real | Tokens entrada / salida | Fin | Resultado |
| --- | ---: | ---: | --- | --- |
| `app.py` | 341,100 s | 949 / 520 | `stop` | JSON válido con código Python rechazado por sintaxis. |
| `tests/test_app.py` | — | — | — | El constructor detuvo la operación antes de solicitar las pruebas. |

La primera respuesta ocupa 1818 bytes y contiene 1751 bytes de código en 48 líneas. SHA-256 de la respuesta `6f5e0f9806c3c3e1c06ca3db322d9af244ea49343335176b0585eae799feb302`. El análisis sin ejecución reprodujo `SyntaxError: '{' was never closed` en la línea 37, columna 18. Se conservó el contenido original como evidencia privada. Ollama terminó por `stop` con 520 de 2048 tokens de salida.

El Desarrollador registró `invalid_output` y el proyecto cerró en `failed`. Quedaron en cero los archivos aceptados para ensamblaje, candidatos, reparaciones, ejecuciones de pytest del candidato, sondas ATS y ejecuciones del Verificador. Tampoco se generó un ZIP. Los archivos y la base de datos de las fases anteriores conservaron sus huellas. El bloqueo pendiente es conseguir un `app.py` sintácticamente válido antes de solicitar pruebas.

### Regresión y reproducción

Pasaron **412 pruebas Python y dos JavaScript**. Se omitieron tres integraciones opt-in y se registró una advertencia previa de Starlette. Las 24 comprobaciones nuevas cubren el plan de archivos, la salida individual, rutas inseguras, contenido parcial, uso legítimo de Ellipsis, manifiesto, fallos de inferencia, validación técnica con transporte controlado y reparaciones sin publicación parcial. La comprobación del entorno Docker y los resultados de las inferencias se registraron por separado.

El directorio privado `~/.local/share/timba/fase5g-5KAIvZ47/` conserva `evidencia.json`, `entorno.json`, el Blueprint, la SQLite aislada, la respuesta original de Ollama, `diagnostico.json` y el guion. El comando crea otro proyecto de prueba e inicia inferencia real local.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
umask 077
run_dir="$(mktemp -d "$HOME/.local/share/timba/fase5g-XXXXXXXX")"
timeout 2850s env FREE_ONLY=true MAX_COST_USD=0 PYTHONPATH=. .venv/bin/python -B \
  "$HOME/.local/share/timba/fase5g-5KAIvZ47/probar-ats.py" "$run_dir" 1800 2048 8192
```

## Fase 5F · Presupuesto del Desarrollador y prueba ATS aislada

### Causa y alcance del cambio

El constructor local fijaba `ModelCall.max_tokens=1024` y Ollama aplicaba otro tope de 1024. Ambos límites explican el fin `length` de la fase 5E. Se añadió `Ollama(development_max_tokens=...)` para llamadas de desarrollo con esquema JSON. El máximo explícito es el menor de 4096 y la mitad del contexto, y el valor por defecto sigue siendo 1024. `OllamaBuildRunner` acepta hasta 1800 s explícitos, respeta el plazo de `BuildRequest` y mantiene 300 s por defecto. Los plazos y límites del Analista, Investigador y Arquitecto se conservan.

El mensaje del runtime pide solo un JSON compacto con el manifiesto y los archivos completos. En la solicitud local se omiten únicamente las dos instrucciones canónicas de los roles, manteniendo las instrucciones personalizadas, todo el Blueprint, los requisitos del usuario y los diagnósticos de reparación. El manifiesto generado por el modelo se materializa como `timba.json` por el mecanismo existente. Las pruebas y el README siguen siendo obligatorios. La carga del usuario pasó de 4640 a 3510 bytes.

### Configuración y procedencia

El proyecto aislado `d6a13fec-34f5-45c6-9eb1-b7a45915e31b` reservó su propia ejecución local y arrancó en `building`. Reutilizó los resultados completos de Analista e Investigador del proyecto histórico `3e0fd4be-84c8-4c5c-b994-53b9d1b90162` y el Blueprint CLI de fase 5D, SHA-256 `7adfc745194bae121252edabe01cfbe830dd8fc8f5c187b0d68bcd5e543d45c0`. La base histórica se abrió en modo inmutable y de solo lectura. Los tres agentes previos quedaron fuera de la ejecución.

- **Modelo y costo.** Ollama 0.40.21, `qwen2.5-coder:3b`, huella `f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225`, temperatura 0. `FREE_ONLY=true`, `MAX_COST_USD=0` y costo de API USD 0.
- **Ventana.** El modelo declara 32.768 tokens. Se confirmó una ventana cargada de 8192 y un máximo de salida de 3072. El límite conservador de entrada de la solicitud fue de 4104 tokens, calculado con bytes y un margen para la plantilla. Con la salida reservada suma 7176 de 8192. El esquema viaja en el campo de formato y las sondas quedan fuera de los mensajes.
- **Presupuesto.** Una generación inicial y como máximo dos reparaciones autorizadas por el orquestador. La prueba comparte 1800 s de inferencia entre el intento inicial y cualquier reparación. El POST inicial recibió 1799,974 s de plazo efectivo. Antes de cada envío se verifican el contexto, la reserva de salida y el saldo de tiempo.
- **Docker.** La imagen aprobada conservó 1 CPU, 512 MiB, 64 procesos, seccomp, usuario sin privilegios, solo lectura y red sin interfaces externas en el contenedor de control. El detalle está en `entorno.json`.

### Resultado real

El único POST terminó en **182,038 s**, con **1013 tokens de entrada y 141 de salida**, fin `stop`, JSON sintácticamente válido y 437 bytes de respuesta. La huella SHA-256 fue `9d1ac42f37998b7474b54978ef6192b6ff5357869e93618c210dea63386023cc`. La salida quedó 2931 tokens por debajo del tope.

La respuesta declaró `app.py`, `README.md`, `tests/test_app.py` y `timba.json`. Los cuatro contenidos eran solo `...` seguido de una nueva línea. El esquema JSON aceptó la forma de la respuesta, pero el validador de paquetes reprodujo `invalid_output` al encontrar `timba.json` en `files`. Ese nombre está reservado para el manifiesto que escribe Timba. El modelo declaró `pandas` y `numpy` en el manifiesto. La ejecución no instaló dependencias.

El proyecto cerró en `failed` durante el Desarrollador, con cero referencias a candidatos, reparaciones, pytest del candidato, ejecuciones del Verificador, sondas ATS y ZIP. La SQLite y los artefactos de las fases anteriores conservaron sus huellas. El bloqueo pendiente es producir contenido completo y respetar el contrato de empaquetado. La prueba terminó por `stop`, por lo que no se activó la alternativa de generación por archivos prevista para otro truncamiento.

### Regresión y reproducción

Pasaron **388 pruebas Python y dos JavaScript**. Python omitió tres integraciones opt-in y emitió una advertencia previa de Starlette. Las pruebas nuevas comprueban que el plazo y los tokens configurados llegan a Ollama, que el desarrollo no amplía el límite de otras tareas, que se rechazan salidas sin margen de contexto y que se mantienen las instrucciones personalizadas.

El directorio privado `~/.local/share/timba/fase5f-P5chZlur/` conserva `evidencia.json`, `entorno.json`, la SQLite aislada, el Blueprint utilizado y el guion de reproducción. También incluye el JSON original en `respuesta-0.json` y la reproducción del rechazo en `diagnostico.json`. El comando crea un contexto de prueba independiente. Si se ejecuta, inicia una nueva inferencia local.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
umask 077
run_dir="$(mktemp -d "$HOME/.local/share/timba/fase5f-XXXXXXXX")"
timeout 2850s env FREE_ONLY=true MAX_COST_USD=0 PYTHONPATH=. .venv/bin/python -B \
  "$HOME/.local/share/timba/fase5f-P5chZlur/probar-ats.py" "$run_dir" 1800 3072 8192
```

## Fase 5E · Construcción y verificación ATS aisladas

### Procedencia y límites

Se recuperaron los resultados completos de Analista e Investigador del proyecto `3e0fd4be-84c8-4c5c-b994-53b9d1b90162` en SQLite inmutable y de solo lectura. Sus operaciones fueron `924a5488-6714-5ff1-9e23-a9a80c60e79f` y `0826c6d8-eaa6-57a1-ba8f-f783fb0c3b79`. Se utilizó el Blueprint CLI aprobado en la fase 5D, operación `2003d8c8-cadd-5cb9-a7c4-d8e997f06110`, con criterio `ATS_RECONCILIACION` y SHA-256 `7adfc745194bae121252edabe01cfbe830dd8fc8f5c187b0d68bcd5e543d45c0`. El guion coteja la procedencia y las huellas antes de construir y vuelve a verificar los archivos de origen al cerrar.

Para cada intento inicial se creó un proyecto SQLite separado en `building` con esos tres resultados. Se mantuvo el orquestador de producción, con los adaptadores reales del Desarrollador y del Verificador. La solicitud del Desarrollador ocupó 4640 de los 6000 bytes permitidos, con SHA-256 `3db27748612f6b414078d617bd6fb3d22d2e91daffe862932fdc6b0b15e33ba1`. El guion comprueba que las entradas y los resultados esperados de las sondas independientes quedan fuera del contexto del modelo.

Se seleccionó `qwen2.5-coder:3b` en Ollama local con la huella autorizada `f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225`. Se comprobaron Docker rootless, la imagen aprobada `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`, 1 CPU, 512 MiB, 64 procesos, seccomp activo, usuario sin privilegios y solo la interfaz de red local en un contenedor de control. Costo de API USD 0, con `FREE_ONLY=true` y `MAX_COST_USD=0`.

### Resultado real

| Proyecto aislado | Plazo | Tiempo del POST | Tokens entrada / salida | Fin de Ollama | Resultado del Desarrollador |
| --- | ---: | ---: | ---: | --- | --- |
| `15eea668-c19f-4e18-8d20-62c376fc5a13` | 300 s | 300,042 s | Sin métricas | Sin respuesta | `timeout` al leer la respuesta de Ollama. |
| `b0a7b298-5eca-4c24-a16b-897a5d9b186e` | 480 s | 469,209 s | 1300 / 1024 | `length` | `invalid_output`, sin reintento automático. |

Los dos proyectos cerraron en `failed`. La recuperación obtuvo una respuesta real de Ollama. El proveedor informó 469,183 s en total, con 144,352 s de evaluación de entrada y 316,621 s de generación. El JSON parcial de 2276 bytes llegó a declarar `app.py`, `README.md` y `tests/test_app.py`, y se cortó dentro del contenido de la prueba. No llegó a declarar `timba.json`. La huella SHA-256 de esa respuesta parcial es `21e26ebf60f5a26723a13dd48fb20c5efb7aa462f072bcf51d1acafa0af1b8b8`.

El puerto rechazó la salida por el límite de generación antes de que el constructor pudiera materializar un candidato. Resultado integral sin aprobación, cero archivos candidatos, cero reparaciones, cero ejecuciones del Verificador y de pytest del candidato, cero sondas ATS y ningún ZIP. La comprobación del contenedor de control valida el entorno de ejecución. La comprobación funcional y la publicación ATS siguen bloqueadas hasta obtener un paquete completo que respete el contrato del motor.

### Cambio y regresión

`OllamaBuildRunner` admite un plazo explícito de 1 a 600 segundos, acotado además por el plazo de cada solicitud. Conserva 300 segundos por defecto y la prueba de recuperación seleccionó 480. Ambos intentos usaron contexto de 4096 tokens, salida máxima de 1024 y temperatura 0. Se conservaron el límite de 6000 bytes, el presupuesto de dos reparaciones y los controles de validación y publicación.

Pasaron **382 pruebas Python y dos JavaScript**. Se omitieron tres integraciones opt-in y se registró una advertencia previa de Starlette. La regresión nueva verifica el plazo por defecto, la configuración explícita, el plazo más corto de la solicitud y el rechazo de valores fuera del rango.

### Evidencia y reproducción

Los directorios privados `~/.local/share/timba/fase5e-hiRwSwde/` y `~/.local/share/timba/fase5e-PMgiqPlj/` contienen `evidencia.json`, la SQLite aislada, el Blueprint utilizado, un directorio de artefactos y el guion `probar-ats.py`. El directorio de recuperación conserva también `entorno.json` con las comprobaciones del contenedor de control y `respuesta-0.json` con la salida original truncada. Se puede reproducir con un directorio privado nuevo. El comando reproduce la configuración de recuperación. Para repetir el plazo original, usar `300` como último argumento y quitar `TIMBA_FASE5E_RECOVERY_FROM`.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
umask 077
run_dir="$(mktemp -d "$HOME/.local/share/timba/fase5e-XXXXXXXX")"
timeout 2600s env FREE_ONLY=true MAX_COST_USD=0 PYTHONPATH=. \
  TIMBA_FASE5E_RECOVERY_FROM=15eea668-c19f-4e18-8d20-62c376fc5a13 .venv/bin/python -B \
  "$HOME/.local/share/timba/fase5e-PMgiqPlj/probar-ats.py" "$run_dir" 480
```

## Fase 5D · Arquitecto aislado y compuerta previa a construcción

### Diagnóstico

El proyecto `3e0fd4be-84c8-4c5c-b994-53b9d1b90162`, vinculado a la solicitud Deska `f7ed8eb1-b384-4f5e-a181-a5412afac39b`, completó Analista e Investigador. SQLite registra `required_format=cli`, entrada CSV, salida JSON y cero faltantes. El informe del Investigador conserva 20 hallazgos de búsqueda. El proyecto quedó en `failed` en el Arquitecto con `invalid_output` y `retryable=false`, sin llegar a construir ni verificar software. Esto confirma la fase 5C dentro del flujo real.

Ollama reportó `stop` tras 638 de 1024 tokens de salida y el puerto registró la inferencia después de leer el contenido como JSON. El fallo quedó localizado en la validación Pydantic de `BlueprintDraft`. La respuesta original no fue guardada por el registro de esa ejecución, así que el campo o valor exacto que causó el rechazo sigue sin determinarse. Se reconstruyó el prompt y el esquema históricos con el código archivado y los resultados persistidos, sin llamar al modelo. Esa reconstrucción mostraba que la respuesta exigía objetos de criterio con ID, descripción y verificación, aunque las dos últimas ya venían del catálogo.

### Corrección y verificación

- Con catálogo, el Arquitecto devuelve `criterion_ids` en un esquema estricto. El núcleo comprueba los IDs seleccionados y materializa sus definiciones oficiales en el Blueprint. Un ID desconocido o faltante bloquea el desarrollo. Fuera de ese modo se conserva el contrato de criterios detallados. El Blueprint persistido y la solicitud que consume el Desarrollador mantienen su estructura.
- El diagnóstico distingue contenido que no es JSON válido, salida detenida por el límite de tokens e incumplimiento del contrato. En un error de contrato solo expone campos conocidos y tipos de error. La cobertura, las políticas de seguridad y la validación previa a `building` siguen vigentes.
- Pasaron **377 pruebas Python y dos JavaScript**. Se omitieron tres integraciones opt-in y se mantuvo una advertencia previa de Starlette. La regresión cubre JSON incompleto y mal formado, campos obligatorios ausentes, valores incompatibles, truncamiento, criterios sin cobertura y rechazo antes de construir.

### Resultado real aislado

Se reutilizaron desde SQLite en solo lectura los resultados completos de Analista e Investigador. La huella SHA-256 de la base original coincidió antes y después. La prueba ejecutó un solo POST de inferencia con `qwen3:1.7b` en Ollama local, desde un contexto nuevo, usando el adaptador y el validador de producción. Se conservaron contexto 8192, tope de salida 1024, temperatura 0 y plazo de 480 s. Costo de API USD 0.

| Ejecución del Arquitecto | Tiempo | Tokens entrada / salida | Fin en Ollama | Resultado |
| --- | ---: | ---: | --- | --- |
| Histórica, en la fábrica | 151,83 s | 1158 / 638 | `stop` | JSON leído por el puerto y rechazado por el contrato. |
| Fase 5D, aislada | 113,16 s | 1103 / 166 | `stop` | Blueprint válido, compuerta previa aprobada y solicitud compatible con el constructor. |

El esquema serializado pasó de 1252 a 898 bytes y el mensaje de usuario de 4767 a 4606 bytes, tomando como base la reconstrucción histórica. La prueba aislada generó un Blueprint `cli`, enfoque `build` y criterio `ATS_RECONCILIACION`. Describe la conciliación de dos CSV por clave textual, faltantes, duplicados, diferencias y la salida JSON. Declara `app.py`, `timba.json`, README y pruebas. Conserva el perfil de integridad, frontera de entrada y aritmética financiera del núcleo.

La comprobación de compatibilidad preparó la solicitud real que recibiría `OllamaBuildRunner`. Su prompt ocupó 4640 bytes y quedó dentro del límite de 6000. Los datos de las sondas permanecieron fuera de la solicitud. La prueba se detuvo antes de inferir con Coder, escribir una transición a `building` o ejecutar el Verificador. La primera construcción ATS y su verificación real quedan para una fase posterior.

### Evidencia y reproducción

En `~/.local/share/timba/fase5d-BQyWfbOL/` quedan `qwen3.json` con el prompt, esquema, respuesta original, métricas y resultado, `blueprint.json` validado y `prompt-historico-reconstruido.json`. El guion conserva los UUID de los resultados de origen y abre SQLite en modo inmutable y de solo lectura.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
run_dir="$(mktemp -d "$HOME/.local/share/timba/fase5d-XXXXXXXX")"
timeout 510s env FREE_ONLY=true MAX_COST_USD=0 PYTHONPATH=. .venv/bin/python -B \
  "$HOME/.local/share/timba/fase5d-BQyWfbOL/probar-arquitecto.py" qwen3:1.7b "$run_dir/qwen3.json"
```

## Fase 5C · Requisitos del Analista y revalidación aislada

### Causa y corrección

En la fase 5B llegó íntegra la solicitud original. El prompt pedía separar faltantes y restricciones, pero el contrato agrupaba la semántica en listas libres. El modelo confundió entregables y criterios indicados con insumos ausentes e interpretó como exportación el CSV de entrada. El orquestador recibió esa lista y aplicó su compuerta normal de `requirements_incomplete`.

El Analista mantiene la interpretación por modelo y devuelve campos separados para insumos, entregables, formatos de entrada y salida, criterios y decisiones delegadas. Se conservan `required_format`, las restricciones, los supuestos y `missing_indispensable`. La comprobación determinista reconoce declaraciones explícitas y actúa solo sobre contradicciones verificables. Un nombre ya indicado responde a una pregunta sobre el nombre y no prueba que exista el contenido del archivo. Los insumos que el usuario se comprometió a proporcionar, las afirmaciones ambiguas y los datos sin evidencia suficiente permanecen pendientes. Las decisiones semánticas se transmiten al Arquitecto y al Desarrollador. Una exportación CSV explícita mantiene los controles correspondientes.

El orquestador conserva la decisión de bloquear antes del Investigador si hay información indispensable. El doble que reproduce la respuesta exacta de 5B confirma que el proyecto llega al Investigador cuando se resuelven los falsos faltantes. Otras pruebas conservan un faltante real y comprueban los casos de datos sintéticos, archivos de entrada, entregables, criterios, alternativas y CSV de salida. Pasaron **368 pruebas Python y dos JavaScript**. Se omitieron tres opt-in y se mantuvo una advertencia previa de Starlette.

### Pruebas aisladas

| Modelo | Tiempo real | Tokens entrada / salida | Resultado |
| --- | ---: | ---: | --- |
| `qwen3:1.7b` | 168,69 s | 537 / 583 | Completó la inferencia. Conservó CLI, CSV de entrada, JSON de salida, README, `timba.json` y `ATS_RECONCILIACION`. Marcó como faltantes el nombre `app.py` y las pruebas. |
| `qwen2.5-coder:3b` | 240,12 s | Sin métricas devueltas | Agotó el plazo y quedó sin respuesta evaluable. |

Se realizó un solo POST de inferencia por modelo con la solicitud original. Ambos usaron el adaptador de producción `_StructuredOllama`, `LocalJsonModel`, `ModelRouter` y el validador de `Analyst`. El perfil fue Ollama en loopback, contexto 8192, salida máxima 1024, temperatura 0 y plazo 240 s. Costo de API USD 0.

Tras identificar los dos falsos faltantes residuales de Qwen3, se extendió la comprobación a nombres de archivo elegidos explícitamente y a las pruebas solicitadas como entregable. La revalidación sin red de la respuesta original de Qwen3, comprobada por SHA-256 y sin alterar sus bytes, aprobó las siete comprobaciones con la implementación final. El resultado favorable es de revalidación offline. La confirmación en vivo de ese ajuste queda pendiente. No se ejecutó la fábrica completa ni se creó un proyecto.

`ModelRouter` selecciona entre proveedores ya configurados y el puerto Ollama local admite el modelo configurado. El modelo podría seleccionarse por agente al inyectar distintos puertos locales mediante los constructores existentes. La composición actual comparte Qwen3 en los agentes estructurados y conserva Coder para construcción. Se recomienda mantener esa configuración. El timeout de Coder deja su calidad de interpretación sin evaluar.

### Evidencia y comandos

En `~/.local/share/timba/fase5c-ubXa8Jvn/` quedan `qwen3.json`, `coder.json` y `revalidacion-offline.json`. Cada ejecución en vivo conserva el estado observado y sus métricas disponibles. El archivo de revalidación apunta a la huella de la respuesta original. Los guiones archivados ejecutan únicamente la operación que indica su nombre.

Prueba aislada en una ejecución posterior, desde la raíz del repositorio:

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
run_dir="$(mktemp -d "$HOME/.local/share/timba/fase5c-XXXXXXXX")"
timeout 265s env FREE_ONLY=true MAX_COST_USD=0 PYTHONPATH=. .venv/bin/python -B \
  "$HOME/.local/share/timba/fase5c-ubXa8Jvn/probar-analista.py" qwen3:1.7b "$run_dir/qwen3.json"
```

Fábrica completa, para una fase posterior:

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
timeout 3500s bash "$HOME/.local/share/timba/fase5b-S09VZXG0/reproduccion/reproducir-fase5b.sh"
```

## Fase 5B · Ejecución real ATS detenida en el Analista

**Resultado.** La única demostración de esta fase creó el proyecto `6ab5f7b1-4ba5-4d67-8c56-fa6e5a41eadc`, vinculado a la solicitud Deska `8ebc96b2-e2f5-4e6a-8cda-e4f3747c5946`. SQLite guardó el estado terminal `failed` en la revisión 3 con el evento `requirements_incomplete` y el código `invalid_input`. El Analista conservó `required_format=cli`. La respuesta estructurada de `qwen3:1.7b` llegó sin timeout, pero marcó como indispensables ausentes `ATS_RECONCILIACION`, el README de uso y `timba.json`. La solicitud ya incluía los tres. Una comprobación con un doble confirmó que el Analista recibía íntegro el mismo texto de SQLite.

El Analista también marcó `csv_export=true` aunque los CSV eran entradas y la salida solicitada era JSON. La interrupción ocurrió por `missing_indispensable`. La marca de exportación CSV queda registrada como otro error de interpretación. La corrección pendiente es distinguir requisitos y entregables solicitados de insumos faltantes, y distinguir archivos de entrada de formatos de exportación. La compuerta de información indispensable sigue actuando sobre el resultado real del Analista.

| Agente | Resultado | Tiempo de etapa | Tokens entrada / salida |
| --- | --- | ---: | ---: |
| Analista | `required_format=cli`, respuesta estructurada con falsos faltantes. | 99,05 s | 409 / 352 |
| Investigador | Etapa sin ejecutar. | — | — |
| Arquitecto | Etapa sin ejecutar. | — | — |
| Desarrollador | Etapa sin ejecutar. `qwen2.5-coder:3b` quedó configurado para construcción. | — | — |
| Verificador | Etapa sin ejecutar. | — | — |

- **Verificación previa.** Antes de crear el proyecto pasaron 354 pruebas Python y dos JavaScript. Pytest omitió tres integraciones opt-in y emitió una advertencia previa de Starlette. Docker 29.10.2 respondió en el contexto rootless con cgroup v2 y seccomp. Se fijó la imagen aprobada `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`. Ollama 0.40.21 reportó ambos modelos instalados. SearXNG devolvió un resultado JSON para una consulta pública de preflight. El runtime local confirmó disponibilidad con su catálogo de aceptación ATS, su validador y su resolución de entregas.
- **Parámetros.** `ats-ollama-local-v5b` usó la composición existente. El Analista pidió contexto de 8192, salida máxima de 1024 tokens y plazo de 240 s. El Investigador y el Arquitecto conservaron 180 s y 480 s. El runner de construcción conservó contexto de 4096, salida máxima de 1024 y tope de 300 s. La demo usó `FREE_ONLY=true`, `MAX_COST_USD=0` y Ollama en loopback. Costo de API USD 0. OpenCode conserva su composición principal.
- **Investigación y entrega.** Hubo cero búsquedas del proyecto y cero fuentes leídas. SQLite conserva cero reparaciones, sin candidatos ni referencias aprobadas. Las pruebas del candidato, las sondas ATS y la descarga del ZIP quedaron sin ejecutar. El código del Community Panel importó el estado exportado de esquema 1 y mostró `invalid_input` con una lista vacía de aplicaciones. La comprobación del panel se hizo en Node con almacenamiento de prueba.
- **Evidencia.** El directorio privado `~/.local/share/timba/fase5b-S09VZXG0/` conserva `request.json`, `state.json`, `events.json`, `timba.sqlite3`, `services.log`, `resumen-etapas.json`, `deska-status.json` y `compatibilidad-panel.json`. El guion reutilizado añade observación de las métricas y revisiones sin sustituir respuestas, relajar validaciones ni incluir datos de las sondas en el registro operativo.

**Comando exacto de reproducción.** El guion archivado usa el checkout actual, crea un proyecto nuevo en SQLite privada y termina al alcanzar un estado terminal. Durante la fase 5B se ejecutó una sola vez.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
timeout 3500s bash "$HOME/.local/share/timba/fase5b-S09VZXG0/reproduccion/reproducir-fase5b.sh"
```

## Fase 5A · Formato obligatorio y validación antes de construir

**Causa raíz.** En la fase 5, el Analista guardaba requisitos como texto, sin un campo para el formato. El Arquitecto podía devolver cualquier valor de `SoftwareFormat` aun con un catálogo de alcance menor. El orquestador avanzaba a `building` cuando el resultado del agente era válido como JSON. La comprobación de cobertura añadida por Matu en `6cdd617` operaba ya dentro del puerto de construcción. La reproducción de solo lectura del diseño histórico `web_app` ahora obtiene `validation_failed` con «El formato obligatorio es cli. El diseño eligió web_app.».

- **Contrato de análisis y diseño.** `Analysis.required_format` es opcional. El núcleo lo deriva de solicitudes afirmativas directas y deja abiertas las alternativas, condiciones y menciones incidentales. Reconoce CLI, web, aplicación local, extensión, ERP, script e integración. El Arquitecto recibe requisitos y restricciones, y su esquema limita el formato y los IDs al alcance autorizado cuando hay catálogo. El significado y la interfaz del criterio se toman de la definición canónica. Las sondas, sus entradas y el oráculo permanecen en la validación del operador.
- **Transición determinista.** El orquestador valida el `Blueprint` antes de `building` y vuelve a comprobar los checkpoints reanudados de construcción o reparación. Rechaza las contradicciones explícitas de formato, los IDs desconocidos u omitidos, los sistemas sin autorización y las carencias de cobertura, incluido el perfil de seguridad. El evento `design_rejected` guarda rol, operación si existe, código y causa. El diseño observado queda disponible en SQLite. El rechazo termina en `failed` y conserva el presupuesto de dos reparaciones de código. El flujo carece de una transición autorizada de revisión del diseño.
- **Compatibilidad.** Las composiciones M05 de OpenCode y Ollama reutilizan `CriterionTestRunner.coverage_issues`. Se mantienen los controles del puerto de construcción, `TrustedDeployment`, los cuatro puertos y los resolutores existentes. Los proyectos nuevos pasan formato, requisitos y restricciones en `specification.user_requirements`. Un análisis histórico sin el nuevo campo conserva la forma previa de su `BuildRequest` para que el UUID y la huella de la solicitud sigan siendo compatibles al reanudar.
- **Tamaño de prompts.** Con la misma solicitud y el estado de investigación de la fase 5, la reproducción sin inferencia midió el mensaje de usuario JSON sin el esquema. El Analista pasó de 1.616 a 1.459 bytes y el Arquitecto de 6.835 a 4.089 bytes. El último recibió siete fichas distintas de las 20 almacenadas. El resumen prioriza lecturas directas, conserva sus etiquetas y referencias originales y limita el contexto a ocho fichas distintas. Se retiró la instrucción que duplicaba el prompt de diseño en el transporte. Se conservaron los modelos, plazos y límites de tokens. La latencia y los tokens efectivos se medirán en la próxima ejecución.
- **Investigación.** Los 20 resultados anteriores siguen en SQLite como `search_hit`. Los tres enlaces enviados al lector estaban fuera de la lista `docs.python.org` y quedaron con `read_error=invalid_input`. El texto web, los títulos y las URLs permanecen en el informe. El diseño usa señales cerradas y mantiene la distinción entre hallazgo y lectura. Una lectura por sí sola no verifica su contenido.
- **Git y traspaso.** En la comparación local, `feature/juan-core` partió de `fee284f` y la referencia de seguimiento `origin/feature/matu-core` estaba en `349998b`. Esta última era ancestro de Juan, con 0 commits de Matu pendientes y 4 commits exclusivos de Juan. La fase 5A conserva los cambios locales de la fase 5. La referencia se comparó sin consultar el servidor. Las zonas de Matu editadas son agentes, prompts, orquestador y composición de puertos. La compuerta previa de Matu sigue disponible en ambos motores.
- **Verificación.** 354 pruebas Python aprobadas, tres opt-in omitidas y una advertencia previa de Starlette. Dos pruebas JavaScript aprobadas. La regresión usó dobles para las inferencias, la búsqueda y los constructores. Incluye ambos caminos ATS, web con catálogo propio, formato delegado o ambiguo, controles M10, sondas privadas, reanudación e idempotencia. Se comprobó el diseño histórico en modo lectura. La generación ATS y la medición real de rendimiento quedan para la siguiente ejecución.

**Comando de la siguiente ejecución.** El guion de operación, revisado con `bash -n`, selecciona `timba.runtime.deployment:create_local_runtime` desde el checkout actual, usa `FREE_ONLY=true` y `MAX_COST_USD=0` y crea una SQLite nueva en un directorio privado. Lee Ollama por loopback y usa el SearXNG autorizado. En esta fase solo se comprobó la sintaxis del guion.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
bash "$HOME/.local/share/timba/fase5-4t4SKXxc/reproduccion/reproducir-fase5.sh"
```

## Fase 5 · Primera ejecución ATS con el runtime local

### Resultado e integración

**El flujo ATS quedó bloqueado antes de generar código.** El último proyecto, `e1158c3c-2348-4d7d-a74b-d550b6380c34`, cerró en `failed` en la revisión 6 de SQLite. Se completaron Analista, Investigador y Arquitecto. El Desarrollador recibió la construcción y la compuerta de cobertura la detuvo con `validation_failed` antes de invocar `qwen2.5-coder:3b`. La validación de un candidato ATS, el Verificador y la entrega quedaron sin ejecutar. SQLite registra cero reparaciones y ninguna referencia aceptada. No hubo archivos candidatos ni ZIP.

La nueva composición explícita [`create_local_runtime`](timba/runtime/deployment.py) usa `RuntimeBindings` con modelo y ejecutores locales. Reutiliza los cinco adaptadores, Model Router, orquestador, SQLite, `OllamaBuildRunner`, `CriterionTestRunner`, la imagen Docker rootless y `ApprovedArtifactResolver`. El puerto de construcción comprueba UUID de operación, fase, intento, reserva local, diseño persistido, cobertura y referencia previa. OpenCode conserva su composición principal. El catálogo público llega al Arquitecto y los CSV y valores esperados permanecen bajo control del Verificador. Las inferencias realizadas usaron `qwen3:1.7b` por loopback. La composición de desarrollo seleccionó `qwen2.5-coder:3b`. Costo de API USD 0.

| Proyecto | Composición | Resultado |
| --- | --- | --- |
| `1f7070be-43eb-4c19-9195-0126e207448e` | `ats-ollama-local-v1` | Timeout del Analista a los 120,12 s. |
| `fcf64768-c412-4855-afbd-621fdff3e916` | `ats-ollama-local-v2` | Analista e Investigador completados con el esquema JSON aplicado en Ollama. Timeout del Arquitecto a los 240,13 s. |
| `e1158c3c-2348-4d7d-a74b-d550b6380c34` | `ats-ollama-local-v3` | Diseño devuelto con plazo de 480 s e instrucción de brevedad. El puerto de construcción rechazó la cobertura a los 0,02 s. |

| Etapa del tercer proyecto | Resultado observado | Tiempo de etapa | Tokens entrada / salida |
| --- | --- | ---: | ---: |
| Analista | Requisitos registrados y sin datos indispensables pendientes. | 112,07 s | 443 / 301 |
| Investigador | 20 hallazgos de SearXNG. Cinco por categoría de documentación, normativa, código abierto y soluciones comerciales. | 36,81 s | 130 / 117 |
| Arquitecto | Diseño `web_app`, enfoque `reuse`, con `ATS_RECONCILIACION`, `CLI_INTERFACE`, `README` y `RESULT_JSON`. | 304,04 s | 1650 / 589 |
| Desarrollador | Intento 0 rechazado por cobertura antes de inferir. | 0,02 s | — |
| Verificador | Sin candidato para validar. | — | — |

El lector de fuentes tenía solo `docs.python.org` autorizado. Los tres primeros enlaces quedaron fuera de esa lista y se registraron como `search_hit` con `read_error=invalid_input`. Se conservaron los 20 títulos, URLs y extractos en los resultados privados. La búsqueda usó los temas públicos «conciliación contable» y «CSV», sin enviar el texto de la solicitud ni las entradas del oráculo.

### Bloqueo y contrato para coordinar con Matu

El Arquitecto devolvió `web_app` y los tres IDs adicionales aunque la solicitud pedía CLI y el único par habilitado era `(cli, ATS_RECONCILIACION)`. `RuntimeBindings.acceptance_catalog` comunica la cobertura disponible al Arquitecto. La construcción exige un diseño cuyo formato y criterio correspondan a las sondas habilitadas, y para `web_app` también faltarían `input_boundary`, `network_boundary` y `web_access`. El error persiste como mensaje estructurado y saneado. Las reparaciones del orquestador se aplican después de una validación reparable sobre un candidato publicado.

El contrato que conviene acordar en la transición de diseño es representar el formato exigido por la solicitud y el conjunto de IDs autorizados como restricciones del perfil de ejecución. Para esta demo son `Blueprint.format=cli` y la cobertura obligatoria de `ATS_RECONCILIACION`. Un ID adicional debe tener su sonda asociada o quedar explícitamente pendiente antes de autorizar el cambio a `building`. El núcleo conserva el texto canónico, el perfil M10 y las observaciones independientes. La composición de Juan mantiene la compuerta de cobertura. Los componentes de Matu permanecen a la espera de esa coordinación.

### Reproducción y evidencia

El directorio privado de la última ejecución es `~/.local/share/timba/fase5-4t4SKXxc/`. Contiene la solicitud y sus UUID, SQLite, `events.json`, `state.json`, `resumen-etapas.json` con las fuentes y los tokens registrados, `services.log`, el estado exportado y la prueba de compatibilidad del panel. Los otros dos directorios son `fase5-xCMFpIdX` y `fase5-IDStsh3W` dentro del mismo almacén. El resumen de cada uno conserva el timeout real y los resultados disponibles. El arranque usó Docker rootless con cgroup v2, seccomp y la imagen fijada por SHA-256. El preflight de SearXNG respondió y se verificaron ambos modelos instalados.

Desde la raíz del checkout, el guion conserva la configuración exacta, levanta la API M10 en loopback con token efímero, registra un proyecto nuevo y guarda la evidencia hasta el estado terminal. Usa `TIMBA_RUNTIME_FACTORY=timba.runtime.deployment:create_local_runtime`, `TIMBA_M05_LOCAL_RUNTIME_ID=ats-ollama-local-v3`, `FREE_ONLY=true` y `MAX_COST_USD=0`.

```bash
cd /home/juan/Documentos/hackrepo/Deskathon-
bash "$HOME/.local/share/timba/fase5-4t4SKXxc/reproduccion/reproducir-fase5.sh"
```

Deska bloqueó la exportación mientras el estado fue `analyzing`. Las tres exportaciones terminales de esquema 1 se importaron con el módulo real del Community Panel en Node y almacenamiento de prueba. `read_status` devolvió el error persistido y `list_apps` devolvió una lista vacía. SQLite conserva los eventos completos. La comprobación de esta sesión llegó hasta el código del panel. La importación en Deska Desktop queda pendiente. [Pruebas del panel en Desktop](https://www.deska.dev/docs/panel-debugging)

**Regresión.** 323 pruebas Python aprobadas, tres opt-in omitidas por defecto y una advertencia de deprecación de Starlette. Dos pruebas JavaScript aprobadas. La sonda opt-in de Docker rootless pasó por separado con la imagen fijada.

## Fase 4C · Evaluación de un modelo local de programación

**Aprobación integral de la prueba de suma.** `qwen2.5-coder:3b` produjo un candidato que pasó la validación técnica y los cinco casos independientes en Docker rootless desde la generación inicial. Se reutilizaron la especificación exacta de la fase 4B y la misma imagen Docker. Los dos modelos se ejecutaron con contexto de 4096 y límite de 1024 tokens de salida. Las ejecuciones fueron en momentos distintos. Este resultado cubre un paquete sintético y queda pendiente medir la capacidad de reparación de Coder.

| Modelo y operación | Tiempo real | Tokens de entrada / salida | Pytest del candidato | Casos independientes | Resultado |
| --- | ---: | ---: | --- | --- | --- |
| `qwen3:1.7b`, generación 4B | 45,07 s | 234 / 287 | 0 de 4 | 5 de 5 | Rechazado por `NameError` en los tests generados |
| `qwen3:1.7b`, reparación 1 | 59,63 s | 561 / 287 | 0 de 4 | No ejecutados | Rechazado. Las cuatro huellas coincidían con las del candidato inicial |
| `qwen3:1.7b`, reparación 2 | 58,42 s | Sin registro | No ejecutado | No ejecutados | Paquete rechazado antes de publicar |
| `qwen2.5-coder:3b`, generación 4C | 108,44 s | 248 / 293 | 1 de 1, con cuatro aserciones | 5 de 5 | Aprobado sin reparaciones |

- **Recursos.** Antes de descargar había unos 5,3 GiB de RAM disponible y 196 GiB libres en disco. Se descargó solo el modelo Coder 3.09B en Q4_K_M de 1,9 GB y se conservó `qwen3:1.7b`. El pico comunicado por `/api/ps` fue 2 168 360 795 bytes para Coder y 1 886 629 395 bytes para Qwen3, 0 bytes de VRAM en ambos. La medida corresponde al tamaño del modelo cargado que reporta Ollama. [Ficha oficial](https://ollama.com/library/qwen2.5-coder:3b)
- **Ejecución.** Una solicitud real a Ollama en loopback con `FREE_ONLY=true` y `MAX_COST_USD=0`. Costo de API USD 0. `Validator` ejecutó pytest en 2,17 s. El test generado importó `sumar` y cubrió positivos, negativos, cero y decimales. La sonda del operador comprobó cinco entradas diferentes y verificó 1 CPU, 512 MiB, 64 procesos, UID 65534, seccomp, solo loopback y raíz y workspace en solo lectura. La sonda versionada pasó al repetirla sobre el mismo artefacto.
- **Diagnóstico de reparación.** El resumen de pytest de `Validator` informa el fallo de las pruebas. Por sí solo carece del archivo, del tipo de error y de la causa. El contrato transmite `repair.checks` al modelo. En 4B se aprovechó ese campo para indicar `test_suma.py`, `NameError` y la omisión del import de `sumar`. La primera reparación devolvió los mismos bytes. Ahora el adaptador registra la operación, el modelo y la referencia previa cuando el paquete completo es idéntico, devuelve `INVALID_OUTPUT` y evita publicar el duplicado. La regresión reproduce ese resultado. Coder no necesitó reparaciones ni generó errores.
- **Procedencia.** El proyecto es `5dc3c05f-76d3-436f-9c11-15fb9b9a9216` y el candidato es `2e885d0e-de5e-4926-8b6b-2aceb52274c7`. En `~/.local/share/timba/artifacts/` se conserva `.fase4c-5dc3c05f-76d3-436f-9c11-15fb9b9a9216.json` con la petición, la respuesta, las métricas y las observaciones. El workspace recuperado por `ArtifactStore` contiene `suma.py`, `test_suma.py`, `README.md` y el manifiesto `timba.json` que el adaptador creó a partir del JSON del modelo. El comprobante privado `.ollama-2e885d0e-de5e-4926-8b6b-2aceb52274c7.json`, en la carpeta del proyecto, identifica el modelo y guarda las huellas SHA-256 de los archivos.
- **Configuración.** Selecciona Coder con `OLLAMA_MODEL=qwen2.5-coder:3b` y usa el mismo comando de operación local de la fase 4B. El adaptador verifica su huella completa `f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225` antes de inferir y evita reutilizar una operación publicada por el otro modelo. El respaldo mantiene selección explícita y OpenCode sigue como motor principal.
- **Regresión.** 320 pruebas Python aprobadas, tres opt-in omitidas por defecto, una advertencia de deprecación de Starlette y dos pruebas JavaScript aprobadas. La sonda opt-in del candidato se ejecutó por separado y pasó.

## Fase 4B · Motor local de desarrollo con Ollama

### Viabilidad y resultado real

El adaptador produjo un módulo Python pequeño con `qwen3:1.7b` a través de Ollama 0.40.21 en loopback. La función generada pasó cinco observaciones independientes dentro de Docker. El modelo no consiguió dejar un candidato con su suite propia aprobada en la generación inicial y las dos reparaciones autorizadas. El respaldo queda disponible para selección explícita y pruebas guiadas. Esta evidencia no acredita su uso como respaldo autónomo de la fábrica.

| Operación | Resultado | Tiempo de construcción | Tokens de entrada / salida |
| --- | --- | ---: | ---: |
| Generación inicial | Cuatro archivos recuperados. Pytest ejecutó cuatro casos y los cuatro fallaron por `NameError` porque `test_suma.py` omitió importar `sumar`. | 45,07 s | 234 / 287 |
| Reparación 1 | Recuperó los mismos cuatro archivos con las mismas huellas SHA-256. Pytest volvió a registrar cuatro fallos. | 59,63 s | 561 / 287 |
| Reparación 2 | La salida fue rechazada por la validación del paquete antes de escribir un candidato. | 58,42 s | Sin registro |
| Sonda del operador | Cinco casos aprobados sobre `suma.py` del candidato inicial, en Docker rootless. Comprobó enteros, negativos, cero y decimales. | — | — |

`/api/ps` reportó hasta 1 886 629 395 bytes del modelo, con 0 bytes en VRAM. Esa es la memoria reportada para el modelo, no el RSS total del servicio. Docker aplicó 1 CPU, 512 MiB, 64 procesos, UID 65534, seccomp, solo loopback y montaje de solo lectura durante la sonda. El presupuesto de API fue USD 0. Las llamadas de inferencia se dirigieron solo a Ollama local. No se descargaron modelos ni se inició la demo ATS.

- Proyecto de prueba `9f627138-4423-49eb-817e-759cbcc1465d`. Candidato inicial `d74f64ba-2c36-495b-a000-e7179eede435`. Primera reparación `6b450bdf-63f5-46d1-ac52-6614303027b0`.
- En `~/.local/share/timba/artifacts/` quedan los dos candidatos, los registros `.ollama-<operación>.json` dentro de su carpeta de proyecto y cuatro archivos de evidencia `.fase4b-9f627138-4423-49eb-817e-759cbcc1465d*.json`. Cada candidato contiene `suma.py`, `test_suma.py`, `README.md` y `timba.json`.

### Implementación y selección explícita

- [`OllamaBuildRunner`](timba/runtime/local_builder.py) conserva `BuildRunner.build(BuildRequest) → BuildResponse`. Reutiliza el transporte Ollama, el manifiesto Python, `ArtifactStore` y la validación en Docker. La selección explícita se hace con la CLI del módulo o inyectando `OllamaBuildRunner.from_env(store)`. El runtime M05 mantiene OpenCode como motor principal.
- Valida el digest local aprobado `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7` antes de inferir. El paquete JSON se valida con Pydantic, límites de ruta y tamaño, comprobación de credenciales reconocibles y referencias de manifiesto. El límite es de ocho archivos generados más `timba.json`, 16 KiB por archivo, 32 KiB por paquete, 6 KB de contexto serializado, 1024 tokens de salida y hasta 300 s por construcción. Múltiples archivos se publican juntos, con hashes, modelo, métricas y registro de procedencia fuera del workspace que lee Docker. [API de Ollama y salida estructurada](https://docs.ollama.com/api/chat)
- La composición M05 reserva el runtime y los permisos por UUID y usa un adaptador específico de OpenCode. Para habilitar el motor local en el orquestador, el núcleo puede inyectar el `BuildRunner` local mediante `RuntimeBindings` con `runners_are_local=True`, un `runtime_id` propio, verificación de cobertura y el validador independiente vigente. Un fallback automático requeriría acordar una política persistida para fallos de disponibilidad o cuota, permitir como máximo un cambio a local por operación sin candidato y conservar la autorización, cancelación y el límite de reparaciones. Quedó deshabilitado en esta fase.

### Operación local

Prepara un `BuildRequest` JSON con `project_id` y `operation_id` UUID, `specification` y, para una reparación, la referencia en `previous_artifacts`. Usa un directorio privado existente.

```bash
export FREE_ONLY=true MAX_COST_USD=0
export OLLAMA_BASE_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen3:1.7b
export TIMBA_M05_ARTIFACT_ROOT="$HOME/.local/share/timba/artifacts"
.venv/bin/python -m timba.runtime.local_builder solicitud-build.json
```

El comando devuelve referencias y procedencia. Recupéralas con `ArtifactStore.resolve(project_id, ref)`. Ejecuta las pruebas del candidato mediante `Validator(store, DockerSandbox(...)).test(TestRequest(...))`. Para repetir las cinco observaciones independientes del candidato ya generado, usa la imagen aprobada. El comando siguiente no hace inferencia.

```bash
TIMBA_DOCKER_CONTEXT=rootless \
TIMBA_TEST_DOCKER_IMAGE=sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390 \
TIMBA_TEST_LOCAL_SUM_PROJECT=9f627138-4423-49eb-817e-759cbcc1465d \
TIMBA_TEST_LOCAL_SUM_REF=d74f64ba-2c36-495b-a000-e7179eede435 \
.venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k trusted_observations
```

### Archivos y regresión

- Nuevo [adaptador local](timba/runtime/local_builder.py) y [pruebas del adaptador](tests/test_juan_local_builder.py). Se amplió [el transporte Ollama](timba/runtime/models.py) para aceptar un esquema JSON local y [la prueba opt-in](tests/test_juan_runtime_integration.py) para verificar la suma de forma independiente. Se actualizaron `PROGRESS.md` y este informe.
- **318 pruebas Python aprobadas, 0 fallidas y 3 opt-in omitidas** en la suite general. La prueba opt-in de las cinco observaciones pasó por separado con el candidato de Ollama en Docker. Pasaron las dos pruebas JavaScript. Se conserva la advertencia de deprecación de Starlette TestClient.
- Trabajo iniciado en `c0c3cac` de `feature/juan-core`. Se aplicó `timba-runtime-integration` y Superpowers para TDD, diagnóstico y verificación.

---

## Fase 4 · Prueba real del motor aislado

### Resultado

El 11 de diciembre de 2026 a las 20:34, hora de Bogotá, el runner inició una prueba real con `opencode/big-pickle`. La solicitud pública sintética pedía `suma.py` con `sumar(a, b)`, las pruebas `test_suma.py`, un README y el manifiesto `timba.json`. El cliente nativo emitió `step_start` y recibió HTTP **429** `provider.free-limit`. Timba registró `quota_exhausted` y la operación terminó con código 1 del proceso nativo. El proveedor indicó `retryAfterMs: 80818000` (22 h 26 min 58 s). Se realizó una sola ejecución de generación.

El almacén del proyecto de prueba quedó vacío. No hubo referencias de artefactos, código generado, ejecución de pytest del candidato ni reparación. La tarifa cero se confirmó en el catálogo oficial antes de enviar la solicitud. El error no reportó tokens ni costo de la ejecución. El runtime conservó `FREE_ONLY=true` y `MAX_COST_USD=0`. [Catálogo oficial de OpenCode](https://opencode.ai/docs/console/api/models/)

- Revisión probada en `feature/juan-core`: `4e61fcc6d0df5b930b620d47a922bae88f69c607`.
- Proyecto de prueba `a2b8c2cf-625f-4316-9259-3efe289a083d`. Operación de construcción `ce14dd9b-4ac4-44e1-8d17-3479b14e06fb`.
- Evidencia local `~/.local/share/timba/artifacts/.fase4-a2b8c2cf-625f-4316-9259-3efe289a083d.json`.

### Aislamiento comprobado

- OpenCode v2.5.1 coincidió con el SHA-256 aprobado `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`.
- Docker Engine 29.10.2 operó en contexto `rootless`, con systemd, cgroup v2, seccomp y la imagen aprobada `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`.
- La sonda del contenedor de validación observó UID 65534, 1 CPU, 512 MiB, 64 procesos, swap 0, capacidades efectivas 0, `no_new_privs`, raíz y workspace de solo lectura, solo la interfaz `lo` y ausencia del socket Docker. La imagen contenía pytest 8.4.2.

### Corrección y verificación

- La revisión de permisos reprodujo que `umask 077` dejaba la política temporal de OpenCode en `0600`, ilegible para UID 65534. El ejecutor la prepara en `0444` dentro de un directorio privado `0700` y conserva el bind mount de solo lectura. El worker bloquea el arranque si el archivo no se puede leer como JSON desde ese montaje. El preflight corregido pasó en el Docker rootless real con `umask 077` y sin otra inferencia. Cambios en [opencode_docker.py](timba/runtime/opencode_docker.py), [opencode_worker.py](timba/runtime/opencode_worker.py) y [test_juan_deployment.py](tests/test_juan_deployment.py).
- **Regresión del repositorio:** 288 pruebas Python aprobadas, 0 fallidas, 2 opt-in omitidas y una advertencia de Starlette TestClient. Las dos pruebas JavaScript del panel pasaron. Estos resultados verifican el repositorio y son independientes de la prueba bloqueada de generación.
- El siguiente intento queda pendiente de cuota gratuita disponible. Debe repetir la suma sintética, recuperar los archivos por `ArtifactStore.resolve` y ejecutar los tests con `Validator` dentro de Docker. También queda pendiente observar el uso real de las herramientas de escritura con la política corregida. La demostración ATS no se inició.

---

## Fase 3 · Vínculo persistente entre Deska y Timba

### Cambios y decisiones

- La CLI del núcleo `python -m timba show` devuelve `ProjectStatus`: incluye `execution_requested` y omite los resultados y artefactos internos. El puente lee el `ProjectState` validado y los eventos desde la misma SQLite de Timba. La exportación ya no requiere un volcado de `show` ni correcciones manuales.
- La tabla `deska_requests` guarda un vínculo único por solicitud y por proyecto. El alta del proyecto en cola, su evento inicial y el vínculo se confirman en una sola transacción. El puente reutiliza la transacción y la validación del almacenamiento existente. Inserta el estado inicial dentro de esa transacción porque `SQLiteStore.create()` inicia la suya. La API, el orquestador y sus contratos conservan sus interfaces.
- Reimportar el mismo UUID y texto devuelve el proyecto vinculado, incluso tras reabrir la base. Un texto distinto con el mismo UUID, un intento de reasignar el vínculo o un proyecto asociado a otra solicitud producen un error. Los proyectos antiguos solo se vinculan mediante un UUID explícito y un texto coincidente.
- El formato de salida conserva `schema: 1`. La proyección incluye la revisión real, el código de error, el resultado de validación y referencias opacas de entregas aceptadas. Excluye texto de la solicitud, resultados internos, mensajes de error, detalles de eventos y credenciales reconocibles. Bloquea la exportación si la ejecución reservó recursos privados. Los campos de consumo quedan vacíos cuando el puente no dispone de métricas persistidas.
- Archivos de esta fase: [adaptador Python](timba/runtime/deska.py), [pruebas del puente](tests/test_juan_deska_sqlite.py), [PROGRESS.md](PROGRESS.md) y este informe.

### Operación desde la raíz del checkout

Indica la misma base SQLite que usas en Timba. Si omites `--db`, la CLI usa `TIMBA_DB` o `timba.sqlite3`. El archivo de solicitud debe venir del panel y declarar contenido público. El alta crea un proyecto en cola sin reservar su ejecución ni iniciar la generación.

```bash
TIMBA_DESKA_DB="$HOME/.local/share/timba/demo.sqlite3"
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" import-request solicitud.json
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" show-project UUID_DE_SOLICITUD
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" export-status UUID_DE_SOLICITUD --public-snapshot > estado-panel.json
```

Usa el valor `request_id` del primer comando para consultar y exportar. Abre `estado-panel.json` con **Importar estado de Timba**. El panel exige que una actualización tenga una revisión superior a la última importada.

Si el panel ya muestra un proyecto de la prueba manual anterior, registra primero su UUID explícito en la misma base para mantener el vínculo que ese panel conoce.

```bash
.venv/bin/python -m timba.runtime.deska --db "$TIMBA_DESKA_DB" import-request solicitud.json --project-id UUID_DEL_PROYECTO_EXISTENTE
```

### Comprobaciones y límites

- Pytest completo con las integraciones de servicios desactivadas. **287 aprobadas, 0 fallidas, 2 omitidas** (Ollama y Docker opt-in) y una advertencia de deprecación de Starlette TestClient. Las nueve regresiones nuevas cubren concurrencia, rollback, reinicio, conflictos, estados completos, privacidad y la proyección compatible. La CLI se comprobó también en procesos independientes sobre una SQLite temporal.
- Node aprobó dos pruebas del panel y la comprobación de sintaxis. Las cuatro acciones MCP procesaron en una prueba local un snapshot real del adaptador con almacenamiento simulado. Las pruebas en Deska Desktop y la invocación de `read_status` desde OpenCode corresponden a la evidencia manual reportada por Juan. No se repitieron en esta sesión.
- El panel SDK 8 conserva el intercambio explícito de archivos con permiso `agent`. Esa configuración no admite acceso directo a hosts de red. Su lista de etapas aún no incluye `analyzing`. La consulta local muestra esa etapa y la exportación se rechaza mientras está activa. Las proyecciones posteriores incluyen hasta 25 eventos recientes compatibles; los eventos de análisis permanecen en SQLite. Añadir esa etapa al panel requiere una fase con cambios de interfaz autorizados. [MCP de Deska](https://www.deska.dev/docs/panel-mcp)
- Se partió de `4e0bc038316d233565d02a72c2a88c72a0214929` en `feature/juan-core`. Se usaron Superpowers para diagnóstico, TDD y verificación y las skills locales `timba-deska-mcp` y `timba-core`. La verificación usó datos sintéticos locales, sin proveedores externos ni generación de OpenCode.

---

## Fase 2 · Activación operativa de M05/M10

### Revisión y alcance

- El checkout comenzó limpio en `feature/juan-core`, revisión `349998ba8e041499dc195fad8c492d8eac3b1598`. La referencia pública `feature/matu-core` devolvió el mismo SHA.
- El núcleo ya proporcionaba `TrustedDeployment`, autorización por proyecto, validación independiente, sello SHA-256 del ZIP y autenticación local M10. Se usaron los puertos y el catálogo ATS existentes.
- Archivos nuevos en [timba/runtime](timba/runtime) · `deployment.py`, `opencode_docker.py`, `opencode_worker.py`, `zen_price.py` y [test_juan_deployment.py](tests/test_juan_deployment.py). Cambiaron [builder.py](timba/runtime/builder.py), [sandbox.py](timba/runtime/sandbox.py), [.env.example](.env.example), [PROGRESS.md](PROGRESS.md) y este informe.

### Decisiones e implementación

- `timba.runtime.deployment:create_deployment` compone el ejecutor Docker, el comprobador oficial y las sondas de `tests.acceptance.ats_probes.ats_probes()`. El catálogo completo permanece en el proceso del operador y el entorno de validación. El generador recibe la interfaz pública del criterio mediante el núcleo.
- OpenCode v2.5.1 se monta como archivo de solo lectura con SHA-256 explícito. Docker usa un contenedor rootless de construcción separado de la validación, con workspace efímero de 8 MiB y copias de entradas propias. Verifica seccomp, UID 65534, capacidades eliminadas, `no-new-privileges`, cgroup, una CPU, hasta 512 MiB, 64 procesos, raíz de solo lectura y red directa deshabilitada. El entorno generado por el ejecutor excluye claves y credenciales del operador. La política de OpenCode concede lectura, edición, listado y búsqueda de archivos. El código candidato se prueba en el validador separado.
- El cliente nativo conserva su identidad de OpenCode. Su proxy de loopback llega a un socket Unix exclusivo y admite únicamente `CONNECT opencode.ai:443`, con DNS público validado y límites de conexiones, tiempo y bytes. TLS lo verifica el cliente nativo. El túnel controla el destino de la conexión y no inspecciona rutas ni contenidos HTTPS.
- El precio se verifica en el catálogo oficial sin autenticación ni prompts. Los modelos deben estar en la lista explícita, pertenecer a OpenCode, tener el endpoint de chat esperado y reportar cero en entrada, salida y cualquier tarifa de caché incluida. Datos incompletos, duplicados y cambios de precio bloquean la operación. El ejecutor recibe solo el modelo seleccionado, sin credenciales de facturación. La cuota gratuita es independiente del precio. [Catálogo público de OpenCode](https://opencode.ai/docs/console/api/models) · [Permisos de OpenCode](https://opencode.ai/docs/permissions/) · [Red de OpenCode](https://opencode.ai/docs/network/)
- El ejecutor limita la salida NDJSON y devuelve un paquete acotado de archivos regulares a un workspace temporal. El runner conserva los eventos existentes y traduce errores del proveedor a códigos públicos. El HTTP 429 se registra como `quota_exhausted`; el proyecto no obtiene un artefacto de esa ejecución.

### Arranque reproducible

En la raíz del checkout, carga la configuración del operador sin modificar su archivo. Revisa en `docker --context rootless image ls --no-trunc` cuál es la imagen aprobada. Durante esta comprobación, `timba-sandbox:local` resolvió a `sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390`. La validación requiere una imagen confiable con Python y Pytest. Se puede fijar `TIMBA_M05_OPENCODE_IMAGE` si se aprueba otra imagen base para el contenedor de construcción.

```bash
source "$HOME/.config/timba/runtime.env"
export TIMBA_RUNTIME_FACTORY=timba.m05_runtime:create_runtime
export TIMBA_M05_DEPLOYMENT=timba.runtime.deployment:create_deployment
export TIMBA_M05_OPENCODE_BINARY="$HOME/.opencode/bin/opencode"
export TIMBA_M05_OPENCODE_SHA256=68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b
export TIMBA_M05_PUBLIC_TOPICS='conciliación contable,CSV'
export TIMBA_M05_SOURCE_HOSTS=docs.python.org
export OPENCODE_MODEL=opencode/big-pickle
export FREE_ONLY=true MAX_COST_USD=0
.venv/bin/python -c 'from timba.runtime.deployment import create_deployment; create_deployment(); print("Aislamiento, precio y catálogo ATS verificados")'
TIMBA_TEST_OLLAMA=1 TIMBA_TEST_DOCKER_IMAGE="$TIMBA_M05_DOCKER_IMAGE" \
  .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py
read -rsp 'Token local de Timba: ' TIMBA_API_TOKEN
export TIMBA_API_TOKEN
.venv/bin/python -m uvicorn timba.runtime.deployment:create_app --factory \
  --host 127.0.0.1 --port 8000 --no-proxy-headers --limit-concurrency 16
```

`create_app` delega a la fábrica M10 habitual y carga los servicios síncronos desde un hilo de arranque. Consulta `GET /runtime` con Bearer según la [guía de seguridad](docs/SECURITY.md), o inicia sesión localmente en la interfaz. `available: true` acredita los controles de arranque, la imagen, Ollama y la búsqueda. La cuota se manifiesta al inferir. Detén Uvicorn con Ctrl+C. Las comprobaciones de esta sesión usaron bases SQLite temporales y dejaron el servicio existente de SearXNG como estaba.

### Evidencia observada

| Comprobación | Resultado |
| --- | --- |
| Suite Pytest completa | 278 aprobadas, 0 fallidas, 2 opt-in omitidas. Una advertencia de deprecación de Starlette TestClient. El sandbox de Codex bloqueaba sockets locales, así que la suite se ejecutó fuera de ese sandbox con aprobación. |
| Integraciones opt-in | 2 aprobadas, inferencia real con Ollama `qwen3:1.7b` y ejecución real en Docker rootless 29.10.2 con cgroup v2 y systemd. La imagen ejecutó Python 3.12.16 y Pytest 8.4.2. |
| JavaScript | 2 pruebas aprobadas y sintaxis verificada en los dos módulos del panel. El almacenamiento de las pruebas es simulado. |
| TrustedDeployment | Preflight real aprobado. El módulo cargó `ATS_RECONCILIACION` y las tres sondas versionadas. |
| Catálogo de OpenCode | `big-pickle`, `deepseek-v4.1-flash-free` y `mimo-v2.6-flash-free` reportaron cero en las tarifas verificadas. |
| OpenCode nativo aislado | Llegó al servicio de inferencia y recibió HTTP 429 `provider.free-limit` al pedir un archivo de texto sintético. La respuesta indicó casi 2 h 51 min de espera. La llamada terminó sin archivos, sin pago y sin reintentos posteriores. |
| FastAPI M10 | Uvicorn escuchó en loopback con token y base temporales. `GET /runtime` devolvió `available: true` y `downloads: true`. Sin credencial devolvió 401 y con Origin explícitamente externo devolvió 403. Uvicorn se detuvo al terminar. |
| SearXNG en Timba | El adaptador real `SearxngSearchProvider` de M05 devolvió ocho resultados públicos para una consulta sintética. |
| Demo ATS | El 429 bloqueó la prueba de generación, por lo que la solicitud ATS no se inició. La aprobación de los casos sobre un candidato real, la reparación y el ZIP real siguen pendientes. La suite cubre con dobles el rechazo y la ausencia de publicación de candidatos sin evidencia. |

### Deska y MCP en fase 2

Se conservó el manifest SDK 8 y el flujo de archivos anterior. Un paquete con permiso `agent` no puede declarar acceso a hosts de red. La API conserva Bearer, validación de origen y loopback. No hubo un host Deska accesible desde esta sesión. En Deska Desktop abre **Build a panel → Load a folder**, selecciona [deska/community-panel](deska/community-panel), activa las acciones si aparecen deshabilitadas y prueba `register_request`, `read_request`, `read_status` y `list_apps` desde una tarea supervisada. Comprueba la importación explícita de un estado público antes de mostrar el panel. [MCP de Deska](https://www.deska.dev/docs/panel-mcp) · [Pruebas de Deska](https://www.deska.dev/docs/panel-debugging)

### Siguiente ejecución y traspaso a Matu

- Cuando la cuota gratuita esté disponible, confirma un smoke de escritura de archivo con el cliente nativo aislado. A continuación, inicia la [solicitud ATS exacta](docs/DEMO.md#solicitud-para-pegar) con los dos temas públicos y sin seleccionar recursos. La interfaz debe registrar la autorización de ejecución externa para ese UUID.
- Comprueba eventos de Analista, Investigador, Arquitecto, Desarrollador y Verificador. Registra el formato realmente elegido, las observaciones del catálogo ATS, las reparaciones si las hay y el SHA-256 del ZIP entregado. Abre el README y verifica el ejemplo dentro del sandbox autorizado.
- Matu puede usar el módulo de despliegue con la interfaz M05/M10 existente. La validación y publicación siguen en el núcleo. Ollama permanece como proveedor local para los agentes del núcleo. La generación de OpenCode requiere cuota disponible en el cliente nativo.
- Superpowers aplicado en selección de skills, pruebas antes de implementar y verificación. Skills Timba aplicadas en `.agents/skills/timba-core/SKILL.md`, `.agents/skills/timba-runtime-integration/SKILL.md` y `.agents/skills/timba-deska-mcp/SKILL.md`. Se consultaron README, arquitectura, contratos, progreso, seguridad M10, guion de demo y catálogo ATS.

---

## Implementado

- **Inferencia.** Ollama usa HTTP directo al loopback y admite texto, JSON, listado de modelos y métricas disponibles. Groq usa una lista explícita de modelos y requiere que el operador confirme el plan gratuito. OpenRouter verifica los precios en su catálogo antes de transmitir el prompt y limita el precio y el fallback en la solicitud. El router exige USD 0, privilegia el procesamiento local por defecto y limita las llamadas y reintentos.
- **OpenCode.** Adaptador de construcción y reparación compatible con los contratos del núcleo. Prepara un workspace por operación, procesa eventos NDJSON, registra métricas observadas y publica referencias de artefactos solo tras completar la construcción. La ejecución autónoma queda bloqueada hasta componer un ejecutor aislado y un verificador vigente de precio.
- **Docker y validación.** Docker requiere daemon rootless local, seccomp, cgroup v2 y soporte efectivo de límites. Ejecuta sobre una copia de solo lectura con red deshabilitada, 1 CPU, hasta 512 MiB, 64 procesos y usuario 65534. El validador comprueba manifiesto, archivos, sintaxis, imports, patrones de riesgo y credenciales conocidas. La aprobación exige pruebas pytest obligatorias ejecutadas y aprobadas dentro del sandbox.
- **Deska.** Community Panel SDK 8 con solicitudes públicas, importación de progreso real, errores, resultado de validación, consumo y referencias de aplicaciones aceptadas. Las acciones locales son `register_request`, `read_request`, `read_status` y `list_apps`. La CLI valida solicitudes y exporta proyecciones públicas a partir de los contratos de Matu.

## Archivos

- Runtime nuevo en [timba/runtime](timba/runtime), con `core.py`, `models.py`, `builder.py`, `process.py`, `artifacts.py`, `sandbox.py`, `validation.py`, `deska.py` e `__init__.py`.
- Panel nuevo en [deska/community-panel](deska/community-panel), con `panel.json`, `index.html`, `panel.js`, `styles.css` y `actions.mjs`.
- Pruebas nuevas en [tests](tests), con `test_juan_models.py`, `test_juan_execution.py`, `test_juan_guards.py`, `test_juan_deska.py`, `test_juan_runtime_integration.py` y `juan_panel.test.mjs`.
- Configuración nueva en [.env.example](.env.example). Actualizados [.gitignore](.gitignore), [pyproject.toml](pyproject.toml), [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md) y [PROGRESS.md](PROGRESS.md).

## Contratos para Matu

| Entrada | Contrato y resultado |
| --- | --- |
| `ModelRouter.generate(request)` | `ModelRequest → ModelResponse` conserva la serialización existente y se enruta localmente por defecto. `ModelCall → ModelResult` añade sistema, sensibilidad, autorización, complejidad, formato, límites, duración y consumo. |
| `OpenCodeRunner.build(request)` y `repair(request)` | `BuildRequest → BuildResponse`. La composición proporciona `BuildOptions` con clasificación y permiso. `report(operation_id)` muestra eventos, duración, archivos y consumo. |
| `DockerSandbox.run(workspace, args, timeout)` | Recibe una carpeta autorizada y argumentos separados. Devuelve `ProcessResult` o `RuntimeFailure`. |
| `Validator.test(request)` y `verify(request)` | `TestRequest → ValidationResult`. `report(operation_id)` da recuentos, errores de pytest y duración si la validación se ejecutó. |
| `deska.submit_request(path, intake)` | Valida el JSON público. `SQLiteDeskaIntake` guarda el vínculo persistente en la misma base que Timba y deduplica el UUID. |
| `deska.export_snapshot(...)` | Recibe un `ProjectState` real, eventos opcionales y autorización explícita. Importar el JSON serializado con `by_alias=True`. |

Los puertos son síncronos. Desde una ruta FastAPI asíncrona, ejecútalos en un hilo de trabajo. Los fallos esperados salen como `RuntimeFailure` del núcleo. Los servicios guardan un historial en memoria de 64 operaciones recientes por instancia. Al reiniciar, el núcleo debe conservar el vínculo entre operaciones y artefactos.

## Instalación y configuración

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q -ra
node tests/juan_panel.test.mjs
TIMBA_TEST_OLLAMA=1 .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k ollama
TIMBA_DOCKER_CONTEXT=rootless TIMBA_TEST_DOCKER_IMAGE=sha256:ID_LOCAL .venv/bin/python -m pytest -q tests/test_juan_runtime_integration.py -k docker
```

- Carga las variables de [.env.example](.env.example) en el proceso. Mantén `FREE_ONLY=true` y `MAX_COST_USD=0`. Groq requiere credenciales de una organización Free y `GROQ_FREE_ACCOUNT=true`. OpenRouter requiere una credencial, un modelo `:free` concreto y su inclusión en `OPENROUTER_ALLOWED_MODELS`, separado por comas si hay varios. [Facturación de Groq](https://console.groq.com/docs/billing-faqs) · [Precio máximo de OpenRouter](https://openrouter.ai/docs/guides/routing/provider-selection).
- Crea un directorio privado para `ArtifactStore`. Prepara una imagen local confiable con Python, pytest y dependencias aprobadas. Usa el ID `sha256:` de la imagen y un contexto rootless del usuario con cgroup v2 y systemd. [Requisitos de Docker rootless](https://docs.docker.com/engine/security/rootless/tips/).
- Compón `IsolatedOpenCode` con workspace exclusivo, filtrado de credenciales, salida de red limitada a inferencia aprobada, permisos de herramientas restringidos y control efectivo de procesos. Requiere un verificador de precio de candidatos antes de cualquier construcción. La CLI instalada fue OpenCode v2.5.1 y su ayuda confirmó `run --format json` y `--standalone`. [CLI de OpenCode](https://opencode.ai/docs/cli/).
- El artefacto Python usa `timba.json` con `entrypoint`, `readme`, `tests` y `dependencies`. Declara dependencias por módulo importable. La imagen se prepara aparte y el sandbox se ejecuta sin descargar paquetes.

## Deska y MCP

En Deska Desktop abre **Build a panel → Load a folder** y selecciona [deska/community-panel](deska/community-panel). Autoriza `agent` para las acciones MCP. Usa el [flujo de fase 3](#operación-desde-la-raíz-del-checkout) para registrar la solicitud, exportar el estado de SQLite e importarlo en el panel. Para comprobar las cuatro acciones desde el escritorio, usa **Try an action** con el panel abierto y cerrado y una tarea supervisada autorizada. [Prueba del panel](https://www.deska.dev/docs/panel-debugging) · [Acciones de Deska](https://www.deska.dev/docs/panel-mcp)

## Evidencia, decisiones y límites

| Verificación | Resultado |
| --- | --- |
| Pytest sin servicios externos | 28 aprobadas, 0 fallidas, 2 omitidas por ser opt-in. |
| Node | 2 pruebas aprobadas, 0 fallidas, 0 omitidas. Pytest ejecuta estas mismas comprobaciones como un caso de integración local. |
| Ollama real | `/api/tags` confirmó `qwen3:1.7b`. La prueba de inferencia con un prompt sintético pasó. |
| Docker real | El contexto disponible era `default`. El socket `/var/run/docker.sock` devolvió `permission denied`. El smoke test rootless queda pendiente. |
| OpenCode real | La ayuda de la CLI se comprobó. La ejecución y los eventos se probaron mediante dobles. Faltan el ejecutor aislado y comprobación del catálogo gratuito. |
| Groq y OpenRouter | Adaptadores y fallos probados con dobles HTTP. Falta inferencia real con cuentas gratuitas autorizadas. |
| Deska y MCP reales | Manifest contrastado con el SDK y acciones verificadas con almacenamiento simulado. Falta cargar Dev Mode y comprobar las acciones desde el host Deska. |
| Orquestación | El checkout inspeccionado contiene los contratos de Matu. La composición y la persistencia del orquestador todavía están pendientes. |

Skills aplicadas: Superpowers para selección de skills, encuadre de diseño, TDD y verificación, más `timba-core`, `timba-runtime-integration`, `timba-deska-mcp` y `timba-frontend` del repositorio. La misión provista fijó el diseño y las prioridades para ejecutar de forma autónoma.

La clasificación de datos y la declaración Free de Groq dependen del operador. La inspección de código es heurística y la validación funcional cubre el manifiesto Python y las pruebas declaradas. Las métricas ausentes quedan como desconocidas. El panel guarda hasta ocho solicitudes locales para respetar el límite de llamadas del SDK. Exporta los registros que necesites conservar antes de quitarlos del panel.

## Próximos pasos

1. Verificar Docker rootless con una imagen aprobada y componer el ejecutor aislado de OpenCode.
2. Inyectar los puertos en el orquestador con política de datos y asociación entre solicitud y proyecto.
3. Probar los proveedores gratuitos con datos públicos sintéticos y verificar el manifest y el MCP en Deska Desktop.
