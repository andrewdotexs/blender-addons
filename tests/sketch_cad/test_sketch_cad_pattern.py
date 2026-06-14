import math

import pytest
from core.model import SketchModel
from core.pattern import circular_pattern, linear_pattern


def test_linear_pattern_3_copie():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    line = m.add_line(a, b)
    # 3 istanze totali (2 copie) con passo (2,0)
    n = linear_pattern(m, {line}, (2.0, 0.0), 3)
    assert n == 2
    assert len(m.lines) == 3
    # le copie sono a x+2 e x+4
    xs = sorted({round(p.u, 4) for p in m.points.values()})
    assert xs == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]


def test_linear_pattern_count_minimo():
    m = SketchModel()
    line = m.add_line(m.add_point(0.0, 0.0), m.add_point(1.0, 0.0))
    assert linear_pattern(m, {line}, (1.0, 0.0), 1) == 0  # <2: niente
    assert len(m.lines) == 1


def test_circular_pattern_4_attorno_origine():
    m = SketchModel()
    # un cerchietto a (2,0); 4 istanze attorno all'origine
    ctr = m.add_point(2.0, 0.0)
    circle = m.add_circle(ctr, 0.3)
    n = circular_pattern(m, {circle}, (0.0, 0.0), 4, 360.0)
    assert n == 3  # 4 totali, 3 copie
    assert len(m.circles) == 4
    # i centri stanno a (2,0),(0,2),(-2,0),(0,-2)
    centers = {(round(m.points[c.center].u, 4), round(m.points[c.center].v, 4))
               for c in m.circles.values()}
    assert centers == {(2.0, 0.0), (0.0, 2.0), (-2.0, 0.0), (0.0, -2.0)}


def test_circular_pattern_arco_non_scambia_verso():
    m = SketchModel()
    ctr = m.add_point(3.0, 0.0)
    s = m.add_point(4.0, 0.0)
    e = m.add_point(3.0, 1.0)
    arc = m.add_arc(ctr, s, e)
    circular_pattern(m, {arc}, (0.0, 0.0), 2, 180.0)
    assert len(m.arcs) == 2
    # la copia mantiene l'ordine start→end (rotazione conserva il verso)
    new_arc = [a for a in m.arcs.values() if a.id != arc][0]
    # ruotato di 90° (180/2): centro (3,0) → (0,3)
    nc = m.points[new_arc.center]
    assert nc.u == pytest.approx(0.0, abs=1e-6) and nc.v == pytest.approx(3.0, abs=1e-6)


def test_circular_pattern_angolo_parziale():
    m = SketchModel()
    line = m.add_line(m.add_point(1.0, 0.0), m.add_point(2.0, 0.0))
    # 3 istanze su 90° totali → passo 30°
    n = circular_pattern(m, {line}, (0.0, 0.0), 3, 90.0)
    assert n == 2
    # una copia a 30°: il punto (1,0) → (cos30, sin30)
    coords = {(round(p.u, 3), round(p.v, 3)) for p in m.points.values()}
    assert (round(math.cos(math.radians(30)), 3),
            round(math.sin(math.radians(30)), 3)) in coords


def test_pattern_selezione_vuota():
    m = SketchModel()
    assert linear_pattern(m, set(), (1.0, 0.0), 3) == 0
    assert circular_pattern(m, set(), (0.0, 0.0), 4) == 0
