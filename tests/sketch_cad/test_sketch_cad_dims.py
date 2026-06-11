import math

from core import constraints as C
from core.dims import iter_layouts, layout_angular, layout_linear
from core.model import SketchModel


def test_linear_orizzontale():
    lay = layout_linear((0.0, 0.0), (4.0, 0.0), 4.0, offset=0.5)
    assert lay.text == "4.00"
    assert lay.text_pos == (2.0, 0.5)
    assert lay.text_dir == (1.0, 0.0)
    # estensioni + linea di misura + due tacchette
    assert len(lay.segments) == 5
    assert ((0.0, 0.5), (4.0, 0.5)) in lay.segments


def test_linear_offset_negativo_quota_sotto():
    lay = layout_linear((0.0, 0.0), (4.0, 0.0), 4.0, offset=-0.5)
    assert lay.text_pos == (2.0, -0.5)
    assert ((0.0, -0.5), (4.0, -0.5)) in lay.segments


def test_linear_degenere_none():
    assert layout_linear((1.0, 1.0), (1.0, 1.0), 0.0) is None
    assert layout_linear((0.0, 0.0), (4.0, 0.0), 4.0, offset=0.0) is None


def test_angular_90_gradi():
    lay = layout_angular((0.0, 0.0), (2.0, 0.0), (0.0, 0.0), (0.0, 2.0), 90.0)
    assert lay is not None
    assert lay.text == "90.0°"
    assert lay.text_dir is None  # testo orizzontale
    # testo sulla bisettrice, nel primo quadrante
    assert lay.text_pos[0] > 0 and lay.text_pos[1] > 0
    assert len(lay.segments) >= 8
    # tutti i punti dell'arco a raggio costante dal vertice (0,0)
    radii = {round(math.hypot(*seg[0]), 6) for seg in lay.segments}
    assert len(radii) == 1


def test_angular_vertice_su_endpoint_condiviso():
    lay = layout_angular((0.0, 0.0), (4.0, 0.0), (4.0, 0.0), (4.0, 3.0), 90.0)
    assert lay is not None
    # l'arco è centrato sul punto condiviso (4, 0)
    radius = math.hypot(lay.segments[0][0][0] - 4.0, lay.segments[0][0][1] - 0.0)
    assert radius > 0


def test_angular_parallele_none():
    assert layout_angular((0.0, 0.0), (2.0, 0.0), (0.0, 1.0), (2.0, 1.0), 0.0) is None


def test_iter_layouts_solo_quote():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    c = m.add_point(4.0, 3.0)
    lab = m.add_line(a, b)
    lbc = m.add_line(b, c)
    m.add_constraint(C.HORIZONTAL, lab)  # niente quota per i vincoli geometrici
    d_id = m.add_constraint(C.DISTANCE, lab, value=4.0)
    an_id = m.add_constraint(C.ANGLE, lab, lbc, value=90.0)

    layouts = dict(iter_layouts(m))
    assert set(layouts) == {d_id, an_id}
    assert layouts[d_id].text == "4.00"
    assert layouts[an_id].text == "90.0°"


def test_layout_radial_e_iter_su_cerchio():
    m = SketchModel()
    ctr = m.add_point(1.0, 1.0)
    circle = m.add_circle(ctr, 2.0)
    cid = m.add_constraint(C.RADIUS, circle, value=2.0)
    layouts = dict(iter_layouts(m))
    lay = layouts[cid]
    assert lay.text == "R2.00"
    assert len(lay.segments) == 1
    # il segmento parte dal centro
    assert lay.segments[0][0] == (1.0, 1.0)
    # il testo sta oltre il bordo
    assert math.hypot(lay.text_pos[0] - 1.0, lay.text_pos[1] - 1.0) > 2.0


def test_iter_layouts_radius_su_arco_in_bisettrice():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(2.0, 0.0)
    e = m.add_point(0.0, 2.0)
    arc = m.add_arc(ctr, s, e)
    cid = m.add_constraint(C.RADIUS, arc, value=2.0)
    layouts = dict(iter_layouts(m))
    lay = layouts[cid]
    # bisettrice a 45°: direzione del testo nel primo quadrante
    assert lay.text_pos[0] > 0 and lay.text_pos[1] > 0
    assert lay.text == "R2.00"


def test_iter_layouts_angolo_tra_parallele_fallback_testo():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(0.0, 1.0)
    d = m.add_point(2.0, 1.0)
    l1 = m.add_line(a, b)
    l2 = m.add_line(c, d)
    cid = m.add_constraint(C.ANGLE, l1, l2, value=0.0)

    layouts = dict(iter_layouts(m))
    assert layouts[cid].segments == []  # niente arco, solo testo
    assert layouts[cid].text == "0.0°"
