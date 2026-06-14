import math

import pytest
from core import constraints as C
from core.mirror import mirror_entities, reflect_point
from core.model import SketchModel


def test_reflect_point_su_asse_y():
    # asse verticale per l'origine (direzione (0,1)): x → -x
    assert reflect_point((2.0, 3.0), (0.0, 0.0), (0.0, 1.0)) == pytest.approx((-2.0, 3.0))
    # asse orizzontale: y → -y
    assert reflect_point((2.0, 3.0), (0.0, 0.0), (1.0, 0.0)) == pytest.approx((2.0, -3.0))


def test_mirror_linea_su_asse_verticale():
    m = SketchModel()
    # asse verticale x=0
    av = m.add_point(0.0, -5.0)
    bv = m.add_point(0.0, 5.0)
    axis = m.add_line(av, bv)
    # linea a destra da (1,0) a (3,1)
    a = m.add_point(1.0, 0.0)
    b = m.add_point(3.0, 1.0)
    line = m.add_line(a, b)
    n = mirror_entities(m, axis, {line})
    assert n == 1
    assert len(m.lines) == 3  # asse + originale + copia
    # esistono i punti riflessi (-1,0) e (-3,1)
    coords = {(round(p.u, 6), round(p.v, 6)) for p in m.points.values()}
    assert (-1.0, 0.0) in coords and (-3.0, 1.0) in coords


def test_mirror_arco_scambia_start_end():
    m = SketchModel()
    axis = m.add_line(m.add_point(0.0, -5.0), m.add_point(0.0, 5.0))
    ctr = m.add_point(2.0, 0.0)
    s = m.add_point(3.0, 0.0)
    e = m.add_point(2.0, 1.0)
    arc = m.add_arc(ctr, s, e)
    n = mirror_entities(m, axis, {arc})
    assert n == 1
    assert len(m.arcs) == 2
    new_arc = [a for a in m.arcs.values() if a.id != arc][0]
    # il centro riflesso è (-2,0); start/end scambiati restano CCW
    nc = m.points[new_arc.center]
    assert nc.u == pytest.approx(-2.0) and nc.v == pytest.approx(0.0)


def test_mirror_cerchio():
    m = SketchModel()
    axis = m.add_line(m.add_point(0.0, -5.0), m.add_point(0.0, 5.0))
    ctr = m.add_point(3.0, 1.0)
    circle = m.add_circle(ctr, 0.5)
    n = mirror_entities(m, axis, {circle})
    assert n == 1
    new_c = [cc for cc in m.circles.values() if cc.id != circle][0]
    nc = m.points[new_c.center]
    assert nc.u == pytest.approx(-3.0) and new_c.radius == pytest.approx(0.5)


def test_mirror_asse_invalido_o_selezione_vuota():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    line = m.add_line(a, b)
    assert mirror_entities(m, 999, {line}) == 0  # asse inesistente
    assert mirror_entities(m, line, {line}) == 0  # solo l'asse: niente da specchiare


def test_mirror_punti_condivisi_riflessi_una_volta():
    m = SketchModel()
    axis = m.add_line(m.add_point(0.0, -5.0), m.add_point(0.0, 5.0))
    a = m.add_point(1.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(2.0, 1.0)
    l1 = m.add_line(a, b)
    l2 = m.add_line(b, c)  # condivide b con l1
    before_pts = len(m.points)
    n = mirror_entities(m, axis, {l1, l2})
    assert n == 2
    # b riflesso una sola volta: 3 nuovi punti (a',b',c'), non 4
    assert len(m.points) == before_pts + 3


# --- vincolo simmetrico (solver) ------------------------------------------

solver = pytest.importorskip(
    "core.solver", reason="solver py-slvs non installato")
pytest.importorskip("py_slvs")


def test_symmetric_constraint_rende_simmetrici():
    m = SketchModel()
    # asse = linea verticale x=0, completamente ancorata
    av = m.add_point(0.0, 0.0)
    bv = m.add_point(0.0, 1.0)
    axis = m.add_line(av, bv)
    m.add_constraint(C.FIXED, av)
    m.add_constraint(C.FIXED, bv)
    p1 = m.add_point(2.0, 1.0)
    m.add_constraint(C.FIXED, p1)  # p1 fisso → p2 ha una sola posizione
    p2 = m.add_point(-1.5, 0.5)    # già sul lato corretto (uso reale)
    m.add_constraint(C.SYMMETRIC, p1, p2, c=axis)

    result = solver.solve(m)
    assert result.ok, result.message
    q2 = m.points[p2]
    # riflesso di (2,1) rispetto a x=0 → (-2,1)
    assert q2.u == pytest.approx(-2.0, abs=1e-6)
    assert q2.v == pytest.approx(1.0, abs=1e-6)
