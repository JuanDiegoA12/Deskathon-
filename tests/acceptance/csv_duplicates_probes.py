"""Operator-owned acceptance criteria and synthetic observations for CSV_DUPLICADOS."""

from timba.m05_criteria import CriterionProbe, ProbeCase


def csv_duplicates_probes() -> tuple[CriterionProbe, ...]:
    return (CriterionProbe(
        criterion_id="CSV_DUPLICADOS",
        format="cli",
        description="Cuenta las apariciones de claves CSV duplicadas conservando su texto exacto.",
        verification=(
            "Ejecuta python app.py --csv <texto CSV>. Exige encabezado clave,importe y dos campos "
            "no vacíos por fila. Admite comillas CSV. El encabezado solo es válido. Conserva las claves como texto, "
            "incluidos ceros iniciales. Los importes no intervienen en el conteo. "
            'Devuelve exactamente un objeto JSON {"duplicados": {"<clave>": <cantidad entera>}} '
            "con solo las claves que aparecen al menos dos veces y su número total de apariciones, "
            "independiente del orden de entrada. Sin duplicados, devuelve un mapa vacío. "
            "Salida correcta: código 0 y stderr vacío. Para un CSV inválido: código 2, stdout vacío "
            "y stderr exactamente entrada CSV inválida seguido de nueva línea. "
            "Entrega README y pruebas unitarias. El punto de entrada usa solo la biblioteca "
            "estándar de Python, sin archivos de entrada ni servicios externos."
        ),
        cases=(
            ProbeCase(name="sin duplicados", entrypoint="app.py",
                      args=("--csv", "clave,importe\ncedro,7\npino,12\n"),
                      stdout_json={"duplicados": {}}),
            ProbeCase(name="encabezado sin filas", entrypoint="app.py",
                      args=("--csv", "clave,importe\n"), stdout_json={"duplicados": {}}),
            ProbeCase(name="un duplicado", entrypoint="app.py",
                      args=("--csv", "clave,importe\nambar,8\nlino,2\nambar,5\n"),
                      stdout_json={"duplicados": {"ambar": 2}}),
            ProbeCase(name="varios duplicados y multiplicidades", entrypoint="app.py",
                      args=("--csv", "clave,importe\nroble,8\ncedro,4\nroble,6\npino,4\ncedro,9\nroble,3\n"),
                      stdout_json={"duplicados": {"roble": 3, "cedro": 2}},
                      security_controls=("financial_integrity",)),
            ProbeCase(name="orden distinto", entrypoint="app.py",
                      args=("--csv", "clave,importe\nroble,3\ncedro,9\npino,4\nroble,6\ncedro,4\nroble,8\n"),
                      stdout_json={"duplicados": {"roble": 3, "cedro": 2}},
                      security_controls=("financial_integrity",)),
            ProbeCase(name="claves textuales con ceros iniciales", entrypoint="app.py",
                      args=("--csv", "clave,importe\n0007,10\n7,20\n0007,30\n07,40\n07,50\n"),
                      stdout_json={"duplicados": {"0007": 2, "07": 2}},
                      security_controls=("financial_integrity",)),
            ProbeCase(name="clave CSV entrecomillada", entrypoint="app.py",
                      args=("--csv", 'clave,importe\n"silicio,azul",1\n"silicio,azul",2\n'),
                      stdout_json={"duplicados": {"silicio,azul": 2}}),
            ProbeCase(name="encabezado inválido", entrypoint="app.py",
                      args=("--csv", "clave,total\nsecreto-sintetico,10\n"),
                      exit_code=2, stderr="entrada CSV inválida\n", security_controls=("input_boundary",)),
            ProbeCase(name="fila con columna ausente", entrypoint="app.py",
                      args=("--csv", "clave,importe\nmenta,2\nmenta,6\nmalformada\n"),
                      exit_code=2, stderr="entrada CSV inválida\n", security_controls=("input_boundary",)),
            ProbeCase(name="clave vacía", entrypoint="app.py",
                      args=("--csv", "clave,importe\n,20\n"),
                      exit_code=2, stderr="entrada CSV inválida\n", security_controls=("input_boundary",)),
            ProbeCase(name="importe vacío", entrypoint="app.py",
                      args=("--csv", "clave,importe\nmalva,\n"),
                      exit_code=2, stderr="entrada CSV inválida\n", security_controls=("input_boundary",)),
        ),
    ),)
