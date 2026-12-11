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

## Activar los casos autorizados

Desde la raíz del repositorio, el módulo de despliegue de Juan puede importar `tests.acceptance.ats_probes.ats_probes` y proporcionar `TrustedDeployment(probes=ats_probes(), ...)` junto con sus componentes reales. El catálogo incluye un criterio obligatorio, `ATS_RECONCILIACION`, para el formato `cli`. El operador revisa el catálogo y los casos una vez antes de habilitarlos.

El Arquitecto recibe el ID, la finalidad y la interfaz del criterio. El núcleo conserva el significado autorizado al guardar el blueprint. El Verificador usa el formato y el ID para localizar las sondas. Un formato sin cobertura, un ID desconocido o la omisión de un ID obligatorio bloquea la aprobación con un aviso de validación adicional.

La sonda ejecuta `python app.py --csv-a <contenido CSV> --csv-b <contenido CSV>` en el sandbox existente. Observa código de salida 0, stderr vacío y un objeto JSON en stdout con la forma del oráculo. El orden de propiedades y los espacios son irrelevantes. Los arreglos de importes deben aparecer en orden ascendente y conservar multiplicidad. El oráculo y los argumentos de prueba los carga el operador. El modelo recibe solo la interfaz. Un segundo caso repite la operación con las filas invertidas. La sonda de entrada inválida exige código 2, stdout vacío y `entrada CSV inválida` seguido de nueva línea en stderr. Los casos de conciliación respaldan el control financiero y el caso inválido aporta evidencia de la frontera de entrada.

El sandbox monta el workspace candidato en solo lectura y ofrece un `/tmp` efímero. Para un formato que requiera observar una interfaz gráfica o leer archivos escritos dentro del sandbox, Juan debe habilitar un mecanismo de observación de confianza. La sonda ATS actual verifica la exportación por stdout. Las pruebas del propio candidato pueden detectar fallos técnicos, pero la aprobación funcional exige las observaciones del operador.

## Comprobación local del conjunto

```sh
python -m pytest -q tests/acceptance/test_ats_fixtures.py
```

La prueba local usa los CSV y el oráculo versionados para comprobar claves, multiplicidad, resultados esperados y aritmética decimal. `python -m pytest -q tests/test_m05_criteria.py` comprueba también el enlace por ID, la detección de omisiones y la comparación de observaciones con dobles del sandbox. La aceptación del producto requiere ejecutar sondas aprobadas contra el candidato en el sandbox. [Contrato de M05](../CONTRACTS.md#integración-local-m05)
