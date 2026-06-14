import math

from core.model import SketchModel
from core.offset import offset_lines, offset_polygon


def test_offset_quadrato_esterno():
    # quadrato unitario CCW, offset +0.5 esterno → quadrato 2x2 centrato
    sq = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    out = offset_polygon(sq, 0.5)
    assert out is not None
    xs = [p[0] for p in out]
    ys = [p[1] for p in out]
    assert min(xs) == -0.5 and max(xs) == 1.5
    assert min(ys) == -0.5 and max(ys) == 1.5


def test_offset_quadrato_interno():
    sq = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]
    out = offset_polygon(sq, -0.5)  # interno → 1x1 centrato
    xs = [round(p[0], 6) for p in out]
    ys = [round(p[1], 6) for p in out]
    assert min(xs) == 0.5 and max(xs) == 1.5
    assert min(ys) == 0.5 and max(ys) == 1.5


def test_offset_lato_degenere_none():
    assert offset_polygon([(0.0, 0.0), (0.0, 0.0), (1.0, 1.0)], 0.1) is None
    assert offset_polygon([(0.0, 0.0), (1.0, 0.0)], 0.1) is None  # <3 vertici


def test_offset_lines_crea_loop_su_modello():
    m = SketchModel()
    p = [m.add_point(0.0, 0.0), m.add_point(2.0, 0.0),
         m.add_point(2.0, 2.0), m.add_point(0.0, 2.0)]
    lines = {m.add_line(p[i], p[(i + 1) % 4]) for i in range(4)}
    n = offset_lines(m, lines, 0.5)
    assert n == 4
    assert len(m.lines) == 8  # originale + offset
    # i nuovi punti formano il quadrato esterno
    coords = {(round(pt.u, 4), round(pt.v, 4)) for pt in m.points.values()}
    assert (-0.5, -0.5) in coords and (2.5, 2.5) in coords


def test_offset_lines_selezione_non_chiusa():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(2.0, 0.0)
    l1 = m.add_line(a, b)
    l2 = m.add_line(b, c)  # polilinea aperta
    assert offset_lines(m, {l1, l2}, 0.3) == 0
    assert len(m.lines) == 2  # niente creato


def test_offset_eredita_costruzione():
    m = SketchModel()
    p = [m.add_point(0.0, 0.0), m.add_point(1.0, 0.0),
         m.add_point(1.0, 1.0), m.add_point(0.0, 1.0)]
    lines = {m.add_line(p[i], p[(i + 1) % 4], construction=True) for i in range(4)}
    offset_lines(m, lines, 0.2)
    assert all(line.construction for line in m.lines.values())


def test_offset_triangolo_aumenta_il_perimetro():
    tri = [(0.0, 0.0), (4.0, 0.0), (2.0, 3.0)]
    out = offset_polygon(tri, 0.3)
    assert out is not None and len(out) == 3
    # l'offset esterno di un triangolo CCW è più grande dell'originale

    def area(poly):
        s = 0.0
        for i in range(len(poly)):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % len(poly)]
            s += x1 * y2 - x2 * y1
        return abs(s) / 2

    assert area(out) > area(tri)
