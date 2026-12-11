# Aceptación M07 de conciliación CSV

Los [archivos sintéticos](../tests/acceptance/ats/) representan dos listados de movimientos para la primera generación de Timba. Ambos CSV usan UTF-8, coma y las columnas `clave` e `importe`. La clave es texto y el importe tiene dos decimales con punto. Las reglas corresponden al ejercicio sintético.

## Casos y resultados esperados

El [oráculo](../tests/acceptance/ats/esperado.json) fija el resultado por clave para comparar las observaciones del candidato. Sus campos son una representación de prueba. El blueprint define el formato de la aplicación, sus puntos de entrada y la representación de los resultados.

| Caso | Evidencia esperada |
| --- | --- |
| Coincidencias | `CUADRA` y `0007` aparecen en ambos listados con importes iguales. `0007` conserva sus ceros y permanece separado de `7`. |
| Faltantes | `7` y `SOLO-A` aparecen solo en A. `SOLO-B` aparece solo en B. Se conservan la clave, el importe presente y el lado faltante. |
| Duplicados | `DUP-A` identifica dos filas de A aunque su suma coincida con B. `DUP-B` identifica dos filas idénticas de B. Se conserva la multiplicidad original. |
| Diferencias | `CENT-POS` difiere en `0.01` y `CENT-NEG` en `-0.01`, ambos calculados como A menos B con precisión de centavos. |
| Exportación | Se obtiene y se abre la salida exportada con un lector para el formato declarado. Contiene las nueve claves y los resultados del oráculo, incluidas las filas duplicadas, los lados faltantes y los importes con su signo. |

Los listados contienen 9 filas de A y 8 de B. La comparación conserva multiplicidad e importes. Si la presentación carece de un orden contractual, compara por clave y trata las filas duplicadas como un multiconjunto. Repite la conciliación con el orden de entrada invertido y exige el mismo resultado lógico en la exportación. Compara bytes entre ejecuciones cuando el blueprint especifique una exportación idéntica byte a byte.

## Vincular los casos al blueprint revisado

1. Revisa el `Blueprint` del Arquitecto y comprueba que sus criterios cubren los casos de la tabla. Registra qué casos corresponden a cada `acceptance_criteria[].id`. Si el blueprint combina varias comprobaciones, reúne sus casos en una sola sonda para ese criterio.
2. Para cada criterio revisado, configura un `CriterionProbe` con el `format` del blueprint y los valores exactos de `description` y `verification`. El runtime usa esos tres campos para encontrar la sonda y el `id` del criterio para identificar el resultado. Cualquier cambio a ese contrato requiere volver a revisar el enlace.
3. Prepara los `ProbeCase` desde la interfaz declarada por el blueprint y los datos de este directorio. Para la vía existente, cada caso indica el `entrypoint` Python relativo al workspace candidato, sus `args` y los valores exactos de `exit_code`, `stdout` y `stderr` fijados por el operador. La posición de los argumentos y la serialización esperada dependen de la interfaz revisada. Si esta acepta texto CSV en los argumentos, el operador puede leer ambos CSV de confianza al configurar los casos y entregar su contenido como argumentos. El resultado esperado se obtiene del oráculo antes de ejecutar al candidato.
4. Incorpora las sondas aprobadas a `TrustedDeployment.probes` en el punto de configuración `TIMBA_M05_DEPLOYMENT`. Comprueba que se cubre cada criterio del blueprint vigente. `CriterionTestRunner` ejecuta los casos en cada workspace candidato dentro del sandbox y añade evidencia por criterio cuando las observaciones coinciden.

El sandbox actual monta `/workspace` en solo lectura y ofrece un `/tmp` efímero por invocación. `ProbeCase` observa el estado del proceso y las dos salidas de texto. Si la interfaz exporta por `stdout`, se puede comparar directamente el contenido que recibe el usuario con el esperado. Si la interfaz deja un archivo en `/tmp` o necesita un navegador, un servidor o fixtures montados, el operador necesita un adaptador de confianza dentro del entorno autorizado para leer la exportación y devolver observaciones verificables. El verificador actual carece de un mecanismo para montar estos CSV o leer un archivo exportado entre invocaciones. Una comprobación generada por el candidato tampoco aporta observaciones independientes. Los criterios que requieran ese adaptador quedan pendientes hasta disponer de él.

## Comprobación local del conjunto

```sh
python -m pytest -q tests/acceptance/test_ats_fixtures.py
```

La prueba local usa los CSV y el oráculo versionados para comprobar claves, multiplicidad, resultados esperados y aritmética decimal. La aceptación del producto requiere ejecutar sondas aprobadas contra el candidato en el sandbox. [Contrato de M05](../CONTRACTS.md#integración-local-m05)
