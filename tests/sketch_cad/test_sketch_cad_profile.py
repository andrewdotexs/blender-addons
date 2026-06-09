from core.model import SketchModel
from core.profile import find_closed_loops, signed_area


def _square(m: SketchModel, ccw: bool = True) -> list[int]:
    coords = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    if not ccw:
        coords = [coords[0]] + coords[1:][::-1]
    ids = [m.add_point(u, v) for u, v in coords]
    for i in range(4):
        m.add_line(ids[i], ids[(i + 1) % 4])
    return ids


def test_signed_area_positiva_se_antiorario():
    m = SketchModel()
    ids = _square(m, ccw=True)
    assert signed_area(m, ids) == 1.0
    assert signed_area(m, list(reversed(ids))) == -1.0


def test_triangolo_chiuso_trovato():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(2.0, 1.0)
    m.add_line(a, b)
    m.add_line(b, c)
    m.add_line(c, a)
    loops = find_closed_loops(m)
    assert len(loops) == 1
    assert set(loops[0]) == {a, b, c}


def test_polilinea_aperta_nessun_loop():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(2.0, 0.0)
    m.add_line(a, b)
    m.add_line(b, c)
    assert find_closed_loops(m) == []


def test_quadrato_con_coda_appesa_trova_solo_il_quadrato():
    m = SketchModel()
    ids = _square(m)
    tail = m.add_point(5.0, 5.0)
    tail2 = m.add_point(6.0, 5.0)
    m.add_line(ids[0], tail)
    m.add_line(tail, tail2)
    loops = find_closed_loops(m)
    assert len(loops) == 1
    assert set(loops[0]) == set(ids)


def test_due_loop_disgiunti():
    m = SketchModel()
    sq = _square(m)
    a = m.add_point(10.0, 0.0)
    b = m.add_point(11.0, 0.0)
    c = m.add_point(11.0, 1.0)
    m.add_line(a, b)
    m.add_line(b, c)
    m.add_line(c, a)
    loops = find_closed_loops(m)
    assert len(loops) == 2
    assert {frozenset(lp) for lp in loops} == {frozenset(sq), frozenset({a, b, c})}


def test_incrocio_grado_quattro_non_gestito():
    # Due triangoli che condividono un vertice (farfalla): ambiguo, per ora skip
    m = SketchModel()
    center = m.add_point(0.0, 0.0)
    a = m.add_point(-1.0, 1.0)
    b = m.add_point(-1.0, -1.0)
    c = m.add_point(1.0, 1.0)
    d = m.add_point(1.0, -1.0)
    m.add_line(center, a)
    m.add_line(a, b)
    m.add_line(b, center)
    m.add_line(center, c)
    m.add_line(c, d)
    m.add_line(d, center)
    assert find_closed_loops(m) == []


def test_loop_normalizzato_ccw_e_parte_dal_minimo():
    m = SketchModel()
    ids = _square(m, ccw=False)  # disegnato in senso orario
    loops = find_closed_loops(m)
    assert len(loops) == 1
    loop = loops[0]
    assert loop[0] == min(ids)
    assert signed_area(m, loop) > 0  # normalizzato antiorario
