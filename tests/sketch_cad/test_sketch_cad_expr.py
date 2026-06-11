import math

import pytest
from core.expr import (ExprError, evaluate, parse_names,
                       rename_in_expression, resolve_parameters)


def test_aritmetica_e_precedenze():
    assert evaluate("2 + 3 * 4", {}) == 14.0
    assert evaluate("(2 + 3) * 4", {}) == 20.0
    assert evaluate("10 / 4", {}) == 2.5
    assert evaluate("10 // 4", {}) == 2.0
    assert evaluate("10 % 4", {}) == 2.0
    assert evaluate("2 ** 3", {}) == 8.0
    assert evaluate("-5 + +2", {}) == -3.0


def test_parametri_e_costanti():
    assert evaluate("spessore * 2", {"spessore": 0.3}) == pytest.approx(0.6)
    assert evaluate("pi", {}) == pytest.approx(math.pi)
    # un parametro può oscurare una costante
    assert evaluate("pi", {"pi": 3.0}) == 3.0


def test_funzioni_ammesse():
    assert evaluate("sqrt(16)", {}) == 4.0
    assert evaluate("abs(-2)", {}) == 2.0
    assert evaluate("min(3, 1, 2)", {}) == 1.0
    assert evaluate("max(a, b)", {"a": 1.0, "b": 5.0}) == 5.0


def test_errori_chiari():
    with pytest.raises(ExprError):
        evaluate("spessore + 1", {})  # parametro sconosciuto
    with pytest.raises(ExprError):
        evaluate("2 +", {})  # sintassi
    with pytest.raises(ExprError):
        evaluate("1 / 0", {})  # divisione per zero
    with pytest.raises(ExprError):
        evaluate("sqrt(-1)", {})  # dominio


def test_sicurezza_whitelist():
    malicious = (
        "__import__('os')",
        "().__class__",
        "open('x')",
        "[1 for _ in range(3)]",
        "(lambda: 1)()",
        "'a' + 'b'",
        "x if True else y",
        "a[0]",
    )
    for code in malicious:
        with pytest.raises(ExprError):
            evaluate(code, {"a": 1.0, "x": 1.0, "y": 2.0})


def test_parse_names_esclude_funzioni_e_costanti():
    assert parse_names("sqrt(base * 2) + pi + altezza") == {"base", "altezza"}


def test_rename_in_expression_word_boundary():
    assert rename_in_expression("base*2 + base_x", "base", "larghezza") == \
        "larghezza*2 + base_x"


def test_resolve_parameters_catena():
    values, errors = resolve_parameters({
        "base": (2.0, ""),
        "doppio": (0.0, "base * 2"),
        "totale": (0.0, "doppio + base"),
    })
    assert errors == {}
    assert values == {"base": 2.0, "doppio": 4.0, "totale": 6.0}


def test_resolve_parameters_ciclo_resta_alla_cache():
    values, errors = resolve_parameters({
        "a": (1.0, "b + 1"),
        "b": (2.0, "a + 1"),
        "libero": (5.0, ""),
    })
    assert set(errors) == {"a", "b"}
    assert values["a"] == 1.0 and values["b"] == 2.0  # cache
    assert values["libero"] == 5.0


def test_resolve_parameters_riferimento_mancante():
    values, errors = resolve_parameters({
        "rotto": (3.0, "fantasma * 2"),
    })
    assert "rotto" in errors
    assert values["rotto"] == 3.0


def test_apply_parameters_con_espressione():
    from core import constraints as C
    from core.model import SketchModel
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    cid = m.add_constraint(C.DISTANCE, line, value=4.0)
    m.constraints[cid].param = "base * 2 + 1"
    assert m.apply_parameters({"base": 1.5}) == 1
    assert m.constraints[cid].value == pytest.approx(4.0)
    # espressione non valutabile: il valore resta
    assert m.apply_parameters({}) == 0
    assert m.constraints[cid].value == pytest.approx(4.0)