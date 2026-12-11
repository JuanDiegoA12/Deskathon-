"""Operator-reviewed acceptance inputs and observations for the ATS demonstration."""

import csv
import io
import json
from pathlib import Path

from timba.m05_criteria import CriterionProbe, ProbeCase

_FIXTURES = Path(__file__).with_name("ats")


def _reverse_rows(text: str) -> str:
    header, *rows = csv.reader(io.StringIO(text))
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(reversed(rows))
    return buffer.getvalue()


def ats_probes() -> tuple[CriterionProbe, ...]:
    csv_a = (_FIXTURES / "listado-a.csv").read_text(encoding="utf-8")
    csv_b = (_FIXTURES / "listado-b.csv").read_text(encoding="utf-8")
    expected = json.loads((_FIXTURES / "esperado.json").read_text(encoding="utf-8"))
    return (CriterionProbe(
        criterion_id="ATS_RECONCILIACION",
        format="cli",
        description=(
            "Concilia por clave textual, identifica faltantes y duplicados, calcula diferencias "
            "exactas A menos B y exporta las filas en JSON."
        ),
        verification=(
            "Ejecuta python app.py --csv-a <texto CSV> --csv-b <texto CSV>. Cada CSV tiene columnas "
            "clave,importe. Conserva los ceros iniciales de la clave. La ejecución correcta tiene "
            "código de salida 0 y stderr vacío. Stdout contiene solo un objeto JSON por claves, "
            "con estado, a, b y delta para cada clave. "
            "Estados: coincidencia, diferencia, solo_a, solo_b, duplicado_a y duplicado_b. "
            "a y b son listas de importes ordenadas por valor ascendente que conservan multiplicidad. "
            "Usa una lista vacía para el lado ausente. Representa importes y delta como cadenas "
            "con dos decimales. Delta es null si falta "
            "un lado o hay duplicados. La exportación conserva la lógica al invertir las filas. "
            "Rechaza CSV sin las columnas requeridas. En ese caso devuelve código 2, stdout vacío "
            "y el mensaje entrada CSV inválida en stderr terminado en nueva línea."
        ),
        cases=(
            ProbeCase(name="conciliación y exportación", entrypoint="app.py",
                      args=("--csv-a", csv_a, "--csv-b", csv_b), stdout_json=expected,
                      security_controls=("financial_integrity",)),
            ProbeCase(name="orden de entrada invertido", entrypoint="app.py",
                      args=("--csv-a", _reverse_rows(csv_a), "--csv-b", _reverse_rows(csv_b)), stdout_json=expected,
                      security_controls=("financial_integrity",)),
            ProbeCase(name="CSV sin columna importe", entrypoint="app.py",
                      args=("--csv-a", "clave,otro\ndefecto,1\n", "--csv-b", csv_b),
                      exit_code=2, stderr="entrada CSV inválida\n", security_controls=("input_boundary",)),
        ),
    ),)
