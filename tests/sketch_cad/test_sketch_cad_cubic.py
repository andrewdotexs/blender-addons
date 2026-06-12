import math

import pytest

pytest.importorskip("py_slvs", reason="solver py-slvs non installato")

from core import constraints as C
from core import solver
from core.geom import cubic_points, polygon_area
from core.model import SketchModel
from core.profile import find_closed_loops, tessellate_loop


def _cubic(m, p1=(0.0, 0.0), c1=(1.0, 2.0), c2=(3.0, 2.0), p2=(4.0, 0.0)):
    pids = [m.add_point(*co) for co in (p1, c1, c2, p2)]
    return m.add_cubic(pids[0], pids[1], pids[2], pids[3]), pids


def test_cubic_points_estremi_e_simmetria():
    pts = cubic_points((0.0, 0.0), (1.0, 2.0), (3.0, 2.0), (4.0, 0.0))
    assert pts[0] == (0.0, 0.0)
    assert pts[-1] == (4.0, 0.0)
    # configurazione simmetrica: a t=0.5 la curva sta a x=2, y=1.5
    mid = pts[len(pts) // 2]
    assert mid == pytest.approx((2.0, 1.5))


def test_add_cubic_validazioni():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 1.0)
    c = m.add_point(2.0, 1.0)
    with pytest.raises(KeyError):
        m.add_cubic(a, b, c, 999)
    with pytest.raises(ValueError):
        m.add_cubic(a, b, c, a)  # ancore coincidenti


def test_delete_cascade_cubica():
    m = SketchModel()
    cid, (p1, c1, c2, p2) = _cubic(m)
    counts = m.delete_entities({p1})
    assert counts == (4, 1, 0)  # tutti i punti orfani + la curva
    assert not m.cubics and not m.points

    m2 = SketchModel()
    cid2, pids2 = _cubic(m2)
    other = m2.add_point(9.0, 9.0)
    m2.add_line(pids2[0], other)  # tiene vivo p1
    counts = m2.delete_entities({cid2})
    assert counts == (3, 1, 0)  # maniglie e p2 orfani; p1 resta
    assert pids2[0] in m2.points


def test_profilo_linea_piu_curva():
    m = SketchModel()
    cid, (p1, c1, c2, p2) = _cubic(m)
    m.add_line(p1, p2)  # chiude il profilo sotto
    loops = find_closed_loops(m)
    assert len(loops) == 1
    assert set(loops[0].points) == {p1, p2}
    coords = tessellate_loop(m, loops[0])
    assert len(coords) > 10  # curva tessellata
    assert polygon_area(coords) > 0  # antiorario


def test_tangent_validazioni():
    m = SketchModel()
    cid, (p1, c1, c2, p2) = _cubic(m)
    line_shared = m.add_line(p2, m.add_point(8.0, 0.0))
    line_far = m.add_line(m.add_point(10.0, 0.0), m.add_point(12.0, 0.0))
    assert m.add_constraint(C.TANGENT, cid, line_shared) in m.constraints
    with pytest.raises(ValueError):
        m.add_constraint(C.TANGENT, cid, line_far)  # nessun punto condiviso
    with pytest.raises(KeyError):
        m.add_constraint(C.TANGENT, 999, line_shared)


def test_tangente_cubica_linea_allinea_la_maniglia():
    m = SketchModel()
    cid, (p1, c1, c2, p2) = _cubic(m)
    far = m.add_point(8.0, 0.0)
    line = m.add_line(p2, far)  # orizzontale, condivide p2
    m.add_constraint(C.TANGENT, cid, line)

    result = solver.solve(m)
    assert result.ok, result.message
    # la maniglia di p2 deve allinearsi alla linea: cross ~ 0
    pp2, pc2 = m.points[p2], m.points[c2]
    la, lb = m.points[m.lines[line].a], m.points[m.lines[line].b]
    cross = ((lb.u - la.u) * (pc2.v - pp2.v)
             - (lb.v - la.v) * (pc2.u - pp2.u))
    assert abs(cross) < 1e-6


def test_tangente_arco_linea():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(2.0, 0.0)
    e = m.add_point(0.0, 2.0)
    arc = m.add_arc(ctr, s, e)
    far = m.add_point(2.0, -5.0)
    line = m.add_line(s, far)  # condivide lo start dell'arco
    m.add_constraint(C.TANGENT, arc, line)

    result = solver.solve(m)
    assert result.ok, result.message
    # tangente nel punto s: la linea è perpendicolare al raggio centro→s
    pc, ps = m.points[ctr], m.points[s]
    la, lb = m.points[m.lines[line].a], m.points[m.lines[line].b]
    dot = ((ps.u - pc.u) * (lb.u - la.u) + (ps.v - pc.v) * (lb.v - la.v))
    assert abs(dot) < 1e-6