# Seguridad de Timba · M10

## Modelo de amenazas

Timba procesa solicitudes empresariales, metadatos autorizados, fuentes públicas, respuestas de modelos y artefactos ejecutables. Las fronteras son el navegador, la base local, los cuatro puertos, los destinos externos y el almacén del sandbox. El navegador y las respuestas de modelos, páginas, búsquedas y herramientas aportan datos no confiables. El operador, la configuración de despliegue y los resultados del validador de confianza forman parte de la base de confianza.

El perfil local es para un operador. Conocer un UUID no concede acceso. Quien posea el token local tiene acceso a todos los proyectos de esa instancia. Otro proceso con acceso a las credenciales, la memoria o el almacenamiento del usuario queda fuera de esa separación. Antes de servir a varios usuarios, se requiere autenticación individual, autorización por objeto, aislamiento de expedientes y TLS.

## Riesgos, controles y comprobaciones

| Riesgo y posibilidad de explotación | Impacto | Control y evidencia comprobada |
| --- | --- | --- |
| **Alto.** Lectura o mutación de API sin credencial desde procesos locales o a través de un origen no autorizado. | Exposición de requisitos, acciones indebidas y consumo. | Bearer obligatorio en la fábrica local, loopback real, Host y Origin exactos, sin CORS ni cookies, sin caché. Pruebas en `test_m10_http.py`. |
| **Alto.** Otra cuenta local puede leer la base si el directorio es accesible y la máscara de creación es permisiva. | Exposición de solicitudes, resultados y permisos. | SQLite y archivos de bloqueo a 0600, directorio de bloqueos a 0700. Verificación de tipo y propietario. Consultas parametrizadas y transiciones atómicas preexistentes. `test_storage.py`. |
| **Alto.** Un proceso con escritura en el almacén puede sustituir archivos regulares tras validarlos. | Descarga de bytes distintos de los aprobados. | SHA-256 del ZIP antes y después de la validación y comprobación en la descarga. Apertura sin seguir enlaces, límites y detección de secretos conocidos. `test_m05_artifacts.py`, `test_m05_criteria.py`. |
| **Alto.** Un candidato o agente intenta ampliar el alcance, cruzar proyectos o declarar una aprobación sin pruebas. | Operaciones no autorizadas y entrega incorrecta. | Permisos ligados al UUID y a la operación en SQLite. Fuentes externas separadas de instrucciones y rechazo de credenciales reconocibles. DTO y perfil normalizados por el núcleo. Sondas cargadas por el operador, evidencia obligatoria y máximo de dos reparaciones. `test_specialized.py`, `test_m10_security.py`. |
| **Alto.** Fuente web o dato de modelo controla un destino o la presentación de resultados. | Salida a redes privadas o ejecución en el navegador. | Allowlist exacta, IP pública fijada al conectar, TLS y rechazo de redirecciones en el lector. Interfaz con nodos de texto, CSP y adjuntos. El operador debe restringir también rutas con efectos y egress. `test_public_research.py`, `test_m04.py`. |
| **Medio.** Cuerpos grandes, lentos o errores de validación con datos privados. | Saturación o filtración accidental. | Límite de 64 KiB y 10 s para recibir el cuerpo, tamaño de ZIP acotado y errores HTTP saneados. Arranque con concurrencia limitada y plazos por agente. `test_m10_http.py`, `test_m05_composition.py`. |
| **Alto.** Candidato usa dependencias vulnerables o ejecuta efectos externos. | Compromiso de datos y sistemas. | El tercero de confianza debe fijar imagen y dependencias, separar red de construcción y mantener validación sin red. Pendiente de comprobar en la infraestructura real de Juan. |

## Perfil y compuerta de seguridad

Todos los formatos exigen `artifact_integrity` e `input_boundary`. El núcleo calcula exposición, sensibilidad por defecto, usuarios, alcance de operaciones, recursos autorizados y sistema de destino. El modelo puede sugerir controles financieros o de exportación. Solo la configuración y los permisos persistidos determinan qué herramientas, datos y destinos se pueden usar.

| Entregable | Controles adicionales y alcance |
| --- | --- |
| Script o CLI local | Rutas y argumentos acotados, rechazo explícito de entradas inválidas, protección frente a sobrescritura y comandos arbitrarios. |
| Web o API | `web_access` y `network_boundary`. Roles y autorización por recurso, sesiones, CSRF cuando aplique, validación, codificación de salidas, secretos, TLS y destinos permitidos. |
| Extensión | `extension_permissions` y `network_boundary`. Permisos y dominios mínimos, validación de mensajes, sin ejecución remota arbitraria. |
| ERP | `erp_isolation`, `authorized_writes`, `financial_integrity` y `network_boundary`. Aislamiento entre empresas, permisos por registro, integridad financiera y trazabilidad. |
| Integración | `authorized_writes` y `network_boundary`. Autorización y registro de cambios, sin efectos externos o tributarios silenciosos. |
| Contabilidad y CSV | `financial_integrity` para el alcance financiero, con aritmética decimal, preservación de claves y duplicados y trazabilidad. `csv_formula` cuando se declara exportación CSV para hojas de cálculo. La sonda ATS comprueba JSON, divergencias y rechazo de entrada inválida. |

La composición local comprueba cobertura antes de OpenCode. El validador técnico y las observaciones independientes son condiciones separadas. El reporte persistido contiene ID, aplicabilidad, severidad, resultado, evidencia y limitación. Cualquier control aplicable que falle o quede sin ejecutar bloquea una nueva aprobación. Solo las pruebas independientes autorizadas pueden aportar observaciones para sus controles. La aptitud de las sondas, su cobertura semántica y el carácter inmutable de los insumos de validación requieren revisión del operador.

La huella cubre el ZIP exacto ofrecido. Reproducir el ZIP con otro compresor puede cambiar sus bytes. Las entregas históricas previas a M10 conservan la compatibilidad y carecen de esta evidencia. Una huella estable en tres puntos no sustituye un almacén privado e inmutable. La recuperación durable tras una caída entre la escritura de un candidato y su checkpoint exige coordinación con Juan.

[Bandit](https://bandit.readthedocs.io/en/latest/) ayuda a detectar patrones inseguros en Python. [pip-audit](https://github.com/pypa/pip-audit) contrasta dependencias con vulnerabilidades conocidas. Ambos estaban ausentes y quedaron sin ejecutar. Las comprobaciones implementadas cubren sus casos enumerados y no certifican el código, la cadena de suministro ni la conformidad con los estándares.

## Despliegue local y requisitos de Juan

- Configura `TIMBA_API_TOKEN` con un secreto aleatorio de 32–128 caracteres URL-safe. Trátalo como credencial del operador, mantenlo fuera del repositorio y de los diagnósticos. La interfaz lo conserva en memoria. El token se rota reiniciando Timba con otro valor y recargando la interfaz.
- Ejecuta Uvicorn en `127.0.0.1` con `--no-proxy-headers --limit-concurrency 16` e impide acceso desde otras redes. Conserva SQLite y artefactos bajo directorios privados y controlados por la cuenta de servicio. El CLI y composiciones de pruebas inyectadas son superficies de administración local, protegidas por los permisos del sistema.
- Juan verifica Docker rootless, seccomp, cgroup v2, límites efectivos, imagen aprobada por SHA-256 con Python y Pytest y escritura aislada de candidatos. OpenCode debe restringir herramientas, procesos y destinos, mantener costo cero y carecer de acceso a las sondas y a sus resultados esperados. La inferencia local y búsqueda pública se prueban por separado.
- El despliegue empresarial requiere una arquitectura de acceso separada con identidad individual y TLS, controles por proyecto y recurso, auditoría central sin secretos, límites de servicio, respaldos y reglas de egress. El perfil local se mantiene aislado de ese uso.

Criterios consultados para priorizar la investigación y la evidencia. [OWASP Top 10 2025](https://top10.owasp.org/2025/) · [ASVS](https://owasp.org/projects/ASVS) · [OWASP Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) · [OWASP GenAI](https://genai.owasp.org/) · [OWASP API Security](https://owasp.org/www-project-api-security/) · [OWASP Cheat Sheets](https://cheatsheetseries.owasp.org/) · [NIST SSDF SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final).
