import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path


FIXTURES = Path(__file__).with_name("ats")


def test_ats_oracle_retains_input_rows_and_multiplicity():
    expected = json.loads((FIXTURES / "esperado.json").read_text(encoding="utf-8"))
    for side in ("a", "b"):
        with (FIXTURES / f"listado-{side}.csv").open(encoding="utf-8", newline="") as stream:
            rows = csv.DictReader(stream)
            assert rows.fieldnames == ["clave", "importe"]
            inputs = Counter((row["clave"], row["importe"]) for row in rows)

        assert inputs == Counter(
            (key, amount) for key, result in expected.items() for amount in result[side]
        )
        assert sum(inputs.values()) == {"a": 9, "b": 8}[side]


def test_ats_oracle_exercises_reconciliation_and_exact_deltas():
    expected = json.loads((FIXTURES / "esperado.json").read_text(encoding="utf-8"))
    assert Counter(result["estado"] for result in expected.values()) == {
        "coincidencia": 2, "solo_a": 2, "solo_b": 1,
        "duplicado_a": 1, "duplicado_b": 1, "diferencia": 2,
    }
    assert expected["0007"]["estado"] == "coincidencia"
    assert expected["7"]["estado"] == "solo_a"
    assert expected["CENT-POS"]["delta"] == "0.01"
    assert expected["CENT-NEG"]["delta"] == "-0.01"

    for result in expected.values():
        left, right = result["a"], result["b"]
        match result["estado"]:
            case "coincidencia":
                assert len(left) == len(right) == 1
                assert Decimal(left[0]) == Decimal(right[0])
            case "solo_a":
                assert len(left) == 1 and not right
            case "solo_b":
                assert not left and len(right) == 1
            case "duplicado_a":
                assert len(left) == 2 and len(right) == 1
                assert sum(map(Decimal, left)) == Decimal(right[0])
            case "duplicado_b":
                assert len(left) == 1 and right == [left[0], left[0]]
            case "diferencia":
                assert len(left) == len(right) == 1
                assert Decimal(left[0]) != Decimal(right[0])

        if result["estado"] in {"coincidencia", "diferencia"}:
            assert Decimal(left[0]) - Decimal(right[0]) == Decimal(result["delta"])
        else:
            assert result["delta"] is None
