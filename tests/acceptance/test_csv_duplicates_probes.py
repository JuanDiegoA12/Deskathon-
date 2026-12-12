import csv
import io
from collections import Counter

from tests.acceptance.csv_duplicates_probes import csv_duplicates_probes
from timba.m05_criteria import ProbeCase


def test_csv_oracles_are_explicit_and_cover_counts_exact_keys_and_order():
    probe, = csv_duplicates_probes()
    assert probe.criterion_id == "CSV_DUPLICADOS"
    cases = {case.name: case for case in probe.cases}
    assert cases["sin duplicados"].stdout_json == {"duplicados": {}}
    assert cases["un duplicado"].stdout_json == {"duplicados": {"ambar": 2}}
    mixed = cases["varios duplicados y multiplicidades"]
    reordered = cases["orden distinto"]
    assert mixed.args != reordered.args
    assert mixed.stdout_json == reordered.stdout_json == {"duplicados": {"roble": 3, "cedro": 2}}
    assert cases["claves textuales con ceros iniciales"].stdout_json == {"duplicados": {"0007": 2, "07": 2}}

    for case in probe.cases:
        assert isinstance(case, ProbeCase) and case.entrypoint == "app.py" and case.args[0] == "--csv"
        if case.exit_code == 0:
            rows = list(csv.reader(io.StringIO(case.args[1])))
            assert rows[0] == ["clave", "importe"]
            counts = Counter(key for key, _ in rows[1:])
            assert case.stdout_json == {"duplicados": {key: count for key, count in counts.items() if count > 1}}
            assert not case.stderr
        else:
            assert case.exit_code == 2 and case.stderr == "entrada CSV inválida\n"
            assert case.stdout_json is None and case.stdout == ""
            assert case.security_controls == ("input_boundary",)
