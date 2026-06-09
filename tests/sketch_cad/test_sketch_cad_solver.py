import math

import pytest

pytest.importorskip("py_slvs", reason="solver py-slvs non installato")

from core import constraints as C
from core import solver
from core.model import SketchModel


def test_solver_disponibile():
    assert solver.available()


def _line_length(m, line_id):
    line = m.lines[line_id]
    pa, pb = m.points[line.a], m.points[line.b]
    return math.hypot(pb.u - pa.u, pb.v - pa.v)


def test_distanza_e_orizzontale():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(3.0, 1.0)
    line = m.add_line(a, b)
    m.add_constraint(C.DISTANCE, line, value=5.0)
    m.add_constraint(C.HORIZONTAL, line)

    result = solver.solve(m)
    assert result.ok and result.failed == []
    assert abs(_line_length(m, line) - 5.0) < 1e-6
    assert abs(m.points[a].v - m.points[b].v) < 1e-9


def test_coincident_fonde_le_posizioni():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 2.0)
    m.add_constraint(C.COINCIDENT, a, b)

    result = solver.solve(m)
    assert result.ok
    assert abs(m.points[a].u - m.points[b].u) < 1e-9
    assert abs(m.points[a].v - m.points[b].v) < 1e-9


def test_drag_mantiene_i_vincoli():
    # Rettangolo con base orizzontale e lato verticale: trascino un corner,
    # i vincoli devono restare soddisfatti.
    m = SketchModel()
    p1 = m.add_point(0.0, 0.0)
    p2 = m.add_point(2.0, 0.0)
    p3 = m.add_point(2.0, 1.0)
    p4 = m.add_point(0.0, 1.0)
    base = m.add_line(p1, p2)
    right = m.add_line(p2, p3)
    top = m.add_line(p3, p4)
    left = m.add_line(p4, p1)
    m.add_constraint(C.HORIZONTAL, base)
    m.add_constraint(C.HORIZONTAL, top)
    m.add_constraint(C.VERTICAL, right)
    m.add_constraint(C.VERTICAL, left)

    result = solver.solve(m, dragged={p3: (4.0, 3.0)})
    assert result.ok
    assert (abs(m.points[p3].u - 4.0) < 1e-6
            and abs(m.points[p3].v - 3.0) < 1e-6), "il punto trascinato deve seguire"
    assert abs(m.points[p1].v - m.points[p2].v) < 1e-9
    assert abs(m.points[p3].v - m.points[p4].v) < 1e-9
    assert abs(m.points[p2].u - m.points[p3].u) < 1e-9
    assert abs(m.points[p4].u - m.points[p1].u) < 1e-9


def test_vincoli_inconsistenti_non_toccano_il_modello():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    line = m.add_line(a, b)
    m.add_constraint(C.COINCIDENT, a, b)
    m.add_constraint(C.DISTANCE, line, value=5.0)

    before = [(p.u, p.v) for p in m.points.values()]
    result = solver.solve(m)
    assert not result.ok
    assert result.code != 0
    assert result.failed, "i vincoli falliti vanno riportati"
    assert [(p.u, p.v) for p in m.points.values()] == before


def test_duplicato_esatto_riusa_il_vincolo():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 1.0)
    line = m.add_line(a, b)
    c1 = m.add_constraint(C.HORIZONTAL, line)
    c2 = m.add_constraint(C.HORIZONTAL, line)
    assert c1 == c2
    assert len(m.constraints) == 1
