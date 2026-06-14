import math

from core.model import SketchModel
from core.profile import find_closed_loops, signed_area, tessellate_loop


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
    assert set(loops[0].points) == {a, b, c}
    assert all(kind == 'LINE' for kind, _ in loops[0].edges)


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
    assert set(loops[0].points) == set(ids)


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
    assert ({frozenset(lp.points) for lp in loops}
            == {frozenset(sq), frozenset({a, b, c})})


def test_farfalla_due_triangoli_su_vertice_condiviso():
    # Due triangoli che condividono solo il vertice centrale (grado 4):
    # il riconoscimento planare li separa in due facce.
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
    loops = find_closed_loops(m)
    assert len(loops) == 2
    assert ({frozenset(lp.points) for lp in loops}
            == {frozenset({center, a, b}), frozenset({center, c, d})})


def test_due_triangoli_lato_condiviso():
    # Caso bug004: quadrilatero con la diagonale → due facce triangolari
    # che condividono il lato diagonale (vertici di grado 3).
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(2.0, 2.0)
    d = m.add_point(0.0, 2.0)
    m.add_line(a, b)
    m.add_line(b, c)
    m.add_line(c, d)
    m.add_line(d, a)
    m.add_line(a, c)  # diagonale condivisa
    loops = find_closed_loops(m)
    assert len(loops) == 2
    assert ({frozenset(lp.points) for lp in loops}
            == {frozenset({a, b, c}), frozenset({a, c, d})})
    # la diagonale appartiene a entrambe le facce
    diag_count = sum(1 for lp in loops
                     for kind, eid in lp.edges
                     if {a, c} == {m.lines[eid].a, m.lines[eid].b})
    assert diag_count == 2


def test_loop_signature_stabile_e_per_lati():
    from core.profile import loop_signature
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(1.0, 1.0)
    m.add_line(a, b)
    m.add_line(b, c)
    m.add_line(c, a)
    loop = find_closed_loops(m)[0]
    sig = loop_signature(loop)
    # firma indipendente dal punto di partenza e ordine di traversata
    assert loop_signature(find_closed_loops(m)[0]) == sig
    assert sig.count("|") == 2  # tre lati


def test_loop_parte_dal_minimo_e_tessellazione_ccw():
    m = SketchModel()
    ids = _square(m, ccw=False)  # disegnato in senso orario
    loops = find_closed_loops(m)
    assert len(loops) == 1
    loop = loops[0]
    assert loop.points[0] == min(ids)
    # la normalizzazione antioraria avviene sulla geometria tessellata
    from core.geom import polygon_area
    assert polygon_area(tessellate_loop(m, loop)) > 0


def test_mezzaluna_linea_piu_arco():
    # linea A-B + arco sopra (centro O): loop valido di due soli punti
    m = SketchModel()
    center = m.add_point(0.0, 0.0)
    a = m.add_point(-1.0, 0.0)
    b = m.add_point(1.0, 0.0)
    m.add_line(a, b)
    m.add_arc(center, b, a)  # CCW da B a A = semicerchio superiore
    loops = find_closed_loops(m)
    assert len(loops) == 1
    loop = loops[0]
    assert set(loop.points) == {a, b}
    assert {kind for kind, _ in loop.edges} == {'LINE', 'ARC'}

    coords = tessellate_loop(m, loop)
    assert len(coords) > 4  # l'arco aggiunge punti intermedi
    from core.geom import polygon_area
    area = polygon_area(coords)
    assert area > 0  # antiorario
    # area mezzaluna ~ π/2
    assert abs(area - math.pi / 2) < 0.02


def test_quadrato_con_lato_ad_arco_tessellato():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(2.0, 2.0)
    d = m.add_point(0.0, 2.0)
    center = m.add_point(1.0, 2.0)  # centro del lato superiore ad arco
    m.add_line(a, b)
    m.add_line(b, c)
    m.add_arc(center, c, d)  # arco CCW da C a D (semicerchio sopra)
    m.add_line(d, a)
    loops = find_closed_loops(m)
    assert len(loops) == 1
    assert set(loops[0].points) == {a, b, c, d}
    coords = tessellate_loop(m, loops[0])
    assert len(coords) > 4
    from core.geom import polygon_area
    # quadrato 2x2 + semicerchio raggio 1 sopra
    assert abs(polygon_area(coords) - (4.0 + math.pi / 2)) < 0.02
