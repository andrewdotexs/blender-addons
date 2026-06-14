import math

from core import constraints as C
from core.fillet import chamfer_corner, fillet_corner
from core.model import SketchModel


def _corner(m, construction=False):
    """Angolo retto in V=(0,0): A=(4,0) e B=(0,4)."""
    a = m.add_point(4.0, 0.0)
    v = m.add_point(0.0, 0.0)
    b = m.add_point(0.0, 4.0)
    m.add_line(a, v, construction=construction)
    m.add_line(v, b, construction=construction)
    return a, v, b


def test_fillet_angolo_retto():
    m = SketchModel()
    a, v, b = _corner(m)
    assert fillet_corner(m, v, 1.0)
    # il vertice vivo sparisce, restano due linee accorciate + un arco
    assert v not in m.points
    assert len(m.lines) == 2 and len(m.arcs) == 1
    arc = next(iter(m.arcs.values()))
    center = m.points[arc.center]
    # per un angolo retto e raggio 1 il centro è a (1,1)
    assert abs(center.u - 1.0) < 1e-6 and abs(center.v - 1.0) < 1e-6
    # raggio dell'arco = 1
    s = m.points[arc.start]
    r = math.hypot(s.u - center.u, s.v - center.v)
    assert abs(r - 1.0) < 1e-6
    # tangenza: i punti di tangenza sono (1,0) e (0,1)
    tangents = {(round(m.points[arc.start].u, 6), round(m.points[arc.start].v, 6)),
                (round(m.points[arc.end].u, 6), round(m.points[arc.end].v, 6))}
    assert tangents == {(1.0, 0.0), (0.0, 1.0)}


def test_fillet_arco_minore():
    # l'arco del raccordo deve essere quello corto (sweep < pi): per 90°
    # lo sweep è 90°, non 270°
    m = SketchModel()
    a, v, b = _corner(m)
    fillet_corner(m, v, 1.0)
    arc = next(iter(m.arcs.values()))
    center = m.points[arc.center]
    s, e = m.points[arc.start], m.points[arc.end]
    a0 = math.atan2(s.v - center.v, s.u - center.u)
    a1 = math.atan2(e.v - center.v, e.u - center.u)
    sweep = (a1 - a0) % (2 * math.pi)
    assert sweep < math.pi + 1e-9
    assert abs(sweep - math.pi / 2) < 1e-6


def test_fillet_raggio_troppo_grande():
    m = SketchModel()
    a, v, b = _corner(m)  # lati lunghi 4
    # per 90° dist = r/tan(45) = r; r=5 → dist 5 > 4 → rifiutato
    assert not fillet_corner(m, v, 5.0)
    assert v in m.points and len(m.arcs) == 0


def test_chamfer_angolo_retto():
    m = SketchModel()
    a, v, b = _corner(m)
    assert chamfer_corner(m, v, 1.0)
    assert v not in m.points
    assert len(m.lines) == 3 and len(m.arcs) == 0
    # esiste il segmento di smusso tra (1,0) e (0,1)
    coords = {(round(m.points[p].u, 6), round(m.points[p].v, 6))
              for p in m.points}
    assert (1.0, 0.0) in coords and (0.0, 1.0) in coords


def test_fillet_rimuove_i_vincoli_dei_lati():
    m = SketchModel()
    a, v, b = _corner(m)
    l1 = next(line.id for line in m.lines.values() if v in (line.a, line.b))
    m.add_constraint(C.HORIZONTAL, l1)
    fillet_corner(m, v, 1.0)
    assert m.constraints == {}


def test_corner_serve_esattamente_due_linee():
    m = SketchModel()
    a, v, b = _corner(m)
    c = m.add_point(-3.0, 0.0)
    m.add_line(v, c)  # ora il vertice ha tre linee
    assert not fillet_corner(m, v, 1.0)
    assert not chamfer_corner(m, v, 1.0)


def test_fillet_eredita_costruzione():
    m = SketchModel()
    a, v, b = _corner(m, construction=True)
    fillet_corner(m, v, 1.0)
    assert all(line.construction for line in m.lines.values())
    assert all(arc.construction for arc in m.arcs.values())
