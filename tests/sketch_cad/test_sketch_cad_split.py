import math

from core import constraints as C
from core.model import SketchModel
from core.split import split_at


def test_split_linea_a_meta():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    assert split_at(m, line, 2.0, 0.0)
    assert line not in m.lines
    assert len(m.lines) == 2
    # le due sottolinee condividono il punto di divisione a (2,0)
    shared = set(m.lines[list(m.lines)[0]].__dict__.values()) & \
        set(m.lines[list(m.lines)[1]].__dict__.values())
    mid = [pid for pid, p in m.points.items()
           if abs(p.u - 2.0) < 1e-9 and abs(p.v) < 1e-9]
    assert len(mid) == 1
    split_pid = mid[0]
    for lid in m.lines:
        assert split_pid in (m.lines[lid].a, m.lines[lid].b)
    # gli estremi originali sopravvivono
    assert a in m.points and b in m.points


def test_split_su_estremo_non_divide():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    assert not split_at(m, line, 0.0, 0.0)  # sul vertice iniziale
    assert line in m.lines and len(m.lines) == 1


def test_split_linea_rimuove_i_vincoli_della_linea():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    m.add_constraint(C.HORIZONTAL, line)
    m.add_constraint(C.DISTANCE, line, value=4.0)
    assert split_at(m, line, 2.0, 0.0)
    assert m.constraints == {}  # i vincoli della linea divisa spariscono


def test_split_eredita_costruzione():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b, construction=True)
    assert split_at(m, line, 1.0, 0.0)
    assert all(line.construction for line in m.lines.values())


def test_split_abilita_il_punto_medio_delle_meta():
    # caso del TODO: dividendo A in A'/A'' nascono due linee con punti
    # medi propri (entità reali su cui agganciare)
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    assert split_at(m, line, 2.0, 0.0)
    # il punto medio di una metà (es. (1,0)) ora ha senso: la sottolinea
    # [0,2] esiste come entità e ha midpoint (1,0)
    halves = sorted(m.lines.values(),
                    key=lambda l: min(m.points[l.a].u, m.points[l.b].u))
    left = halves[0]
    mid_left = ((m.points[left.a].u + m.points[left.b].u) / 2,
                (m.points[left.a].v + m.points[left.b].v) / 2)
    assert mid_left == (1.0, 0.0)


def test_split_arco_a_meta():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)
    e = m.add_point(-1.0, 0.0)
    arc = m.add_arc(ctr, s, e)  # semicerchio superiore (CCW)
    # click in cima (0,1) → divide a metà
    assert split_at(m, arc, 0.0, 1.0)
    assert arc not in m.arcs
    assert len(m.arcs) == 2
    # il punto di divisione sta sul cerchio in (0,1)
    split_pts = [pid for pid, p in m.points.items()
                 if abs(p.u) < 1e-9 and abs(p.v - 1.0) < 1e-9]
    assert len(split_pts) == 1
    # i due archi condividono centro e il nuovo punto
    for aid in m.arcs:
        assert m.arcs[aid].center == ctr


def test_split_circolo_non_supportato():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 1.0)
    assert not split_at(m, circle, 1.0, 0.0)
    assert circle in m.circles
