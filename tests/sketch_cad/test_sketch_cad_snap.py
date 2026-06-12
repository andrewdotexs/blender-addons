import math

import pytest
from core import constraints as C
from core import intersect, snap
from core.model import SketchModel


def test_intersezione_linea_linea():
    m = SketchModel()
    h = m.add_line(m.add_point(-1.0, 0.0), m.add_point(1.0, 0.0))
    v = m.add_line(m.add_point(0.0, -1.0), m.add_point(0.0, 1.0))
    hits = intersect.intersections(m)
    assert len(hits) == 1
    hit = hits[0]
    assert hit.co == pytest.approx((0.0, 0.0))
    assert {hit.a, hit.b} == {('LINE', h), ('LINE', v)}


def test_intersezione_linea_cerchio_e_archi_filtrati():
    m = SketchModel()
    m.add_line(m.add_point(-2.0, 0.0), m.add_point(2.0, 0.0))
    m.add_circle(m.add_point(0.0, 0.0), 1.0)
    hits = intersect.intersections(m)
    assert len(hits) == 2  # (±1, 0)
    xs = sorted(h.co[0] for h in hits)
    assert xs == pytest.approx([-1.0, 1.0])

    # semicerchio superiore: la stessa linea lo interseca solo agli estremi
    m2 = SketchModel()
    m2.add_line(m2.add_point(-2.0, 0.5), m2.add_point(2.0, 0.5))
    ctr = m2.add_point(0.0, 0.0)
    s = m2.add_point(1.0, 0.0)
    e = m2.add_point(-1.0, 0.0)
    m2.add_arc(ctr, s, e)  # CCW: semicerchio sopra
    hits2 = intersect.intersections(m2)
    assert len(hits2) == 2
    assert all(abs(h.co[1] - 0.5) < 1e-9 for h in hits2)


def test_candidati_midpoint_quadranti_intersezioni():
    m = SketchModel()
    line = m.add_line(m.add_point(0.0, 0.0), m.add_point(4.0, 0.0))
    circle = m.add_circle(m.add_point(10.0, 0.0), 2.0)
    cands = snap.candidates(m)

    mids = [c for c in cands if c.kind == snap.MID]
    assert len(mids) == 1
    assert mids[0].co == pytest.approx((2.0, 0.0))
    assert mids[0].targets == [('LINE', line)]

    quads = [c for c in cands if c.kind == snap.QUADRANT]
    assert len(quads) == 4
    assert all(q.targets == [('CIRCLE', circle)] for q in quads)
    assert {(round(q.co[0], 6), round(q.co[1], 6)) for q in quads} == {
        (12.0, 0.0), (10.0, 2.0), (8.0, 0.0), (10.0, -2.0)}


def test_candidati_arco_meta_e_quadranti_nello_sweep():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)
    e = m.add_point(-1.0, 0.0)
    arc = m.add_arc(ctr, s, e)  # semicerchio superiore
    cands = snap.candidates(m)

    arc_mid = [c for c in cands if c.kind == snap.ARC_MID]
    assert len(arc_mid) == 1
    assert arc_mid[0].co == pytest.approx((0.0, 1.0))
    assert arc_mid[0].targets == [('ARC', arc)]

    quads = [c for c in cands if c.kind == snap.QUADRANT]
    # dentro lo sweep (estremi esclusi) c'è solo il quadrante a 90°
    assert len(quads) == 1
    assert quads[0].co == pytest.approx((0.0, 1.0))


def test_candidati_exclude():
    m = SketchModel()
    line = m.add_line(m.add_point(0.0, 0.0), m.add_point(4.0, 0.0))
    assert snap.candidates(m, exclude={line}) == []


def test_apply_constraints_intersezione_crea_due_vincoli():
    m = SketchModel()
    l1 = m.add_line(m.add_point(-1.0, 0.0), m.add_point(1.0, 0.0))
    circle = m.add_circle(m.add_point(3.0, 0.0), 1.0)
    p = m.add_point(2.0, 0.0)  # sull'incrocio linea-cerchio
    created = snap.apply_constraints(
        m, p, snap.INTERSECTION, [('LINE', l1), ('CIRCLE', circle)])
    assert created == 2
    types = sorted(c.type for c in m.constraints.values())
    assert types == [C.POINT_ON_CIRCLE, C.POINT_ON_LINE]


def test_apply_constraints_salta_i_non_applicabili():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    # a è un estremo della linea: il vincolo viene saltato senza errori
    assert snap.apply_constraints(m, a, snap.EDGE, [('LINE', line)]) == 0
    assert m.constraints == {}


def test_point_on_circle_validazioni():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 2.0)
    p = m.add_point(2.0, 0.0)
    assert m.add_constraint(C.POINT_ON_CIRCLE, p, circle) in m.constraints
    with pytest.raises(ValueError):
        m.add_constraint(C.POINT_ON_CIRCLE, ctr, circle)  # il centro no
    with pytest.raises(KeyError):
        m.add_constraint(C.POINT_ON_CIRCLE, p, 999)


def test_delete_cascade_point_on_circle():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 2.0)
    p = m.add_point(2.0, 0.0)
    other = m.add_point(5.0, 5.0)
    m.add_line(p, other)  # tiene vivo p
    m.add_constraint(C.POINT_ON_CIRCLE, p, circle)
    counts = m.delete_entities({circle})
    assert counts == (1, 1, 1)  # centro orfano, cerchio, vincolo
    assert p in m.points and m.constraints == {}