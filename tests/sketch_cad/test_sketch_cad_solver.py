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


def _two_lines(m):
    a = m.add_point(0.0, 0.0)
    b = m.add_point(3.0, 0.5)
    c = m.add_point(0.0, 2.0)
    d = m.add_point(2.0, 3.5)
    return m.add_line(a, b), m.add_line(c, d)


def _vectors(m, l1, l2):
    la, lb = m.lines[l1], m.lines[l2]
    a1, b1 = m.points[la.a], m.points[la.b]
    a2, b2 = m.points[lb.a], m.points[lb.b]
    return (b1.u - a1.u, b1.v - a1.v), (b2.u - a2.u, b2.v - a2.v)


def test_parallel():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    m.add_constraint(C.PARALLEL, l1, l2)
    result = solver.solve(m)
    assert result.ok
    v1, v2 = _vectors(m, l1, l2)
    assert abs(v1[0] * v2[1] - v1[1] * v2[0]) < 1e-6  # cross ~ 0


def test_perpendicular():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    m.add_constraint(C.PERPENDICULAR, l1, l2)
    result = solver.solve(m)
    assert result.ok
    v1, v2 = _vectors(m, l1, l2)
    assert abs(v1[0] * v2[0] + v1[1] * v2[1]) < 1e-6  # dot ~ 0


def test_equal_length():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    m.add_constraint(C.EQUAL_LENGTH, l1, l2)
    result = solver.solve(m)
    assert result.ok
    assert abs(_line_length(m, l1) - _line_length(m, l2)) < 1e-6


def test_angle_45_gradi():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    m.add_constraint(C.ANGLE, l1, l2, value=45.0)
    result = solver.solve(m)
    assert result.ok
    v1, v2 = _vectors(m, l1, l2)
    cos_ang = ((v1[0] * v2[0] + v1[1] * v2[1])
               / (math.hypot(*v1) * math.hypot(*v2)))
    assert abs(math.degrees(math.acos(cos_ang)) - 45.0) < 1e-4


def test_radius_su_cerchio_aggiorna_il_raggio():
    m = SketchModel()
    ctr = m.add_point(1.0, 1.0)
    circle = m.add_circle(ctr, 2.0)
    m.add_constraint(C.RADIUS, circle, value=3.5)
    result = solver.solve(m)
    assert result.ok
    assert abs(m.circles[circle].radius - 3.5) < 1e-6
    # il centro non si muove
    assert abs(m.points[ctr].u - 1.0) < 1e-9


def test_radius_su_arco_muove_i_punti():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(2.0, 0.0)
    e = m.add_point(0.0, 2.0)
    arc = m.add_arc(ctr, s, e)
    m.add_constraint(C.RADIUS, arc, value=1.0)
    result = solver.solve(m)
    assert result.ok
    rs = math.hypot(m.points[s].u - m.points[ctr].u,
                    m.points[s].v - m.points[ctr].v)
    re = math.hypot(m.points[e].u - m.points[ctr].u,
                    m.points[e].v - m.points[ctr].v)
    assert abs(rs - 1.0) < 1e-6 and abs(re - 1.0) < 1e-6


def test_midpoint_segue_la_linea_durante_il_drag():
    # scenario bug002/003 del TODO: punto medio vincolato, muovo un estremo
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    mid = m.add_point(2.0, 0.0)
    m.add_constraint(C.MIDPOINT, mid, line)

    result = solver.solve(m, dragged={b: (8.0, 2.0)})
    assert result.ok
    assert abs(m.points[b].u - 8.0) < 1e-6 and abs(m.points[b].v - 2.0) < 1e-6
    expected = ((m.points[a].u + m.points[b].u) / 2,
                (m.points[a].v + m.points[b].v) / 2)
    assert abs(m.points[mid].u - expected[0]) < 1e-6
    assert abs(m.points[mid].v - expected[1]) < 1e-6


def test_point_on_line_resta_sulla_retta():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    p = m.add_point(1.0, 0.0)
    m.add_constraint(C.POINT_ON_LINE, p, line)

    result = solver.solve(m, dragged={b: (4.0, 4.0)})
    assert result.ok
    pa, pb, pp = m.points[a], m.points[b], m.points[p]
    cross = ((pb.u - pa.u) * (pp.v - pa.v) - (pb.v - pa.v) * (pp.u - pa.u))
    assert abs(cross) < 1e-6  # il punto giace sulla retta della linea


def test_fixed_ignora_il_drag():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    m.add_line(a, b)
    m.add_constraint(C.FIXED, a)

    result = solver.solve(m, dragged={a: (10.0, 10.0)})
    assert result.ok
    assert abs(m.points[a].u) < 1e-9 and abs(m.points[a].v) < 1e-9, \
        "il punto bloccato non deve seguire il drag"

    # il drag dell'altro estremo funziona normalmente
    result = solver.solve(m, dragged={b: (6.0, 2.0)})
    assert result.ok
    assert abs(m.points[b].u - 6.0) < 1e-6
    assert abs(m.points[a].u) < 1e-9  # il bloccato resta fermo


def test_point_on_circle_segue_il_cerchio():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 2.0)
    p = m.add_point(2.0, 0.0)
    m.add_constraint(C.POINT_ON_CIRCLE, p, circle)
    m.add_constraint(C.RADIUS, circle, value=3.0)

    result = solver.solve(m)
    assert result.ok
    dist = math.hypot(m.points[p].u - m.points[ctr].u,
                      m.points[p].v - m.points[ctr].v)
    assert abs(dist - 3.0) < 1e-6  # il punto resta sul cerchio allargato


def test_drag_endpoint_arco_mantiene_coerenza():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(2.0, 0.0)
    e = m.add_point(0.0, 2.0)
    m.add_arc(ctr, s, e)
    result = solver.solve(m, dragged={s: (3.0, 0.0)})
    assert result.ok
    assert abs(m.points[s].u - 3.0) < 1e-6  # il dragged resta al target
    rs = math.hypot(m.points[s].u - m.points[ctr].u,
                    m.points[s].v - m.points[ctr].v)
    re = math.hypot(m.points[e].u - m.points[ctr].u,
                    m.points[e].v - m.points[ctr].v)
    assert abs(rs - re) < 1e-6  # equazione arco rispettata
