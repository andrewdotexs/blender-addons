import pytest
from core import constraints as C
from core.model import SketchModel


def test_add_point_assegna_id_progressivi():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    assert (a, b) == (1, 2)
    assert m.next_id == 3
    assert m.points[a].u == 0.0
    assert m.points[b].u == 1.0


def test_add_point_con_merge_eps_riusa_il_punto_vicino():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1e-7, -1e-7, merge_eps=1e-6)
    assert a == b
    assert len(m.points) == 1


def test_add_point_senza_merge_eps_crea_sempre():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(0.0, 0.0)
    assert a != b
    assert len(m.points) == 2


def test_add_line_collega_due_punti():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    lid = m.add_line(a, b)
    assert lid is not None
    assert m.lines[lid].a == a
    assert m.lines[lid].b == b


def test_add_line_degenere_ritorna_none():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    assert m.add_line(a, a) is None
    assert len(m.lines) == 0


def test_add_line_duplicata_ritorna_id_esistente_anche_invertita():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    lid = m.add_line(a, b)
    assert m.add_line(a, b) == lid
    assert m.add_line(b, a) == lid
    assert len(m.lines) == 1


def test_add_line_con_punto_inesistente_solleva():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    with pytest.raises(KeyError):
        m.add_line(a, 999)


def test_closest_point_sceglie_il_piu_vicino_entro_soglia():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(10.0, 0.0)
    assert m.closest_point(1.0, 0.0, max_dist=2.0) == a
    assert m.closest_point(9.5, 0.0, max_dist=2.0) == b
    assert m.closest_point(5.0, 0.0, max_dist=2.0) is None


def test_closest_point_su_modello_vuoto():
    m = SketchModel()
    assert m.closest_point(0.0, 0.0, max_dist=1.0) is None


def _triangle(m):
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(1.0, 1.0)
    lab = m.add_line(a, b)
    lbc = m.add_line(b, c)
    lca = m.add_line(c, a)
    return (a, b, c), (lab, lbc, lca)


def test_delete_linea_conserva_punti_condivisi():
    m = SketchModel()
    (a, b, c), (lab, lbc, lca) = _triangle(m)
    counts = m.delete_entities({lab})
    assert counts == (0, 1, 0)  # endpoint condivisi con gli altri lati
    assert set(m.points) == {a, b, c}
    assert set(m.lines) == {lbc, lca}


def test_delete_linea_rimuove_punti_orfani():
    # due segmenti concatenati a-b-c: cancello a-b, il punto a resta orfano
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(2.0, 0.0)
    lab = m.add_line(a, b)
    lbc = m.add_line(b, c)
    counts = m.delete_entities({lab})
    assert counts == (1, 1, 0)
    assert set(m.points) == {b, c}
    assert set(m.lines) == {lbc}


def test_delete_punto_cascata_sulle_linee():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(2.0, 0.0)
    m.add_line(a, b)
    m.add_line(b, c)
    counts = m.delete_entities({b})
    # b esplicito + a e c orfani; entrambe le linee in cascata
    assert counts == (3, 2, 0)
    assert m.points == {} and m.lines == {}


def test_delete_linea_rimuove_i_suoi_vincoli():
    m = SketchModel()
    (_, _, _), (lab, lbc, _) = _triangle(m)
    m.add_constraint(C.HORIZONTAL, lab)
    m.add_constraint(C.DISTANCE, lab, value=2.0)
    keep = m.add_constraint(C.VERTICAL, lbc)
    counts = m.delete_entities({lab})
    assert counts == (0, 1, 2)
    assert set(m.constraints) == {keep}


def test_delete_rimuove_coincident_con_punto_sparito():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(5.0, 5.0)
    d = m.add_point(6.0, 5.0)
    m.add_line(a, b)
    lcd = m.add_line(c, d)
    m.add_constraint(C.COINCIDENT, b, c)
    counts = m.delete_entities({lcd})
    # c e d orfani → via; il coincident riferisce c sparito → via
    assert counts == (2, 1, 1)
    assert set(m.points) == {a, b}
    assert m.constraints == {}


def test_delete_pulisce_la_selezione():
    m = SketchModel()
    (a, b, c), (lab, lbc, lca) = _triangle(m)
    m.selection = {lab, lbc, c}
    m.delete_entities({lab})
    assert lab not in m.selection
    assert m.selection == {lbc, c}


def test_delete_id_sconosciuti_ignorati():
    m = SketchModel()
    _triangle(m)
    counts = m.delete_entities({999, 1000})
    assert counts == (0, 0, 0)
    assert len(m.points) == 3 and len(m.lines) == 3


def _two_lines(m):
    a = m.add_point(0.0, 0.0)
    b = m.add_point(3.0, 0.5)
    c = m.add_point(0.0, 2.0)
    d = m.add_point(2.0, 3.5)
    return m.add_line(a, b), m.add_line(c, d)


def test_add_constraint_due_linee_validazioni():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    assert m.add_constraint(C.PARALLEL, l1, l2) is not None
    with pytest.raises(KeyError):
        m.add_constraint(C.PERPENDICULAR, l1, 999)
    with pytest.raises(ValueError):
        m.add_constraint(C.EQUAL_LENGTH, l1, l1)


def test_add_constraint_due_linee_dedup_anche_invertito():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    cid = m.add_constraint(C.PARALLEL, l1, l2)
    assert m.add_constraint(C.PARALLEL, l2, l1) == cid
    assert len(m.constraints) == 1


def test_delete_linea_rimuove_vincolo_a_due_linee():
    m = SketchModel()
    l1, l2 = _two_lines(m)
    m.add_constraint(C.PERPENDICULAR, l1, l2)
    counts = m.delete_entities({l1})
    assert counts == (2, 1, 1)  # i due endpoint orfani, la linea, il vincolo
    assert m.constraints == {}
    assert set(m.lines) == {l2}


def test_add_circle_e_arc_validazioni():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)
    e = m.add_point(0.0, 1.0)
    assert m.add_circle(ctr, 2.0) in m.circles
    with pytest.raises(KeyError):
        m.add_circle(999, 1.0)
    with pytest.raises(ValueError):
        m.add_circle(ctr, 0.0)
    assert m.add_arc(ctr, s, e) in m.arcs
    with pytest.raises(ValueError):
        m.add_arc(ctr, s, s)
    with pytest.raises(KeyError):
        m.add_arc(ctr, s, 999)


def test_delete_cerchio_rimuove_centro_orfano():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 1.0)
    m.add_constraint(C.RADIUS, circle, value=1.0)
    counts = m.delete_entities({circle})
    assert counts == (1, 1, 1)  # centro orfano, cerchio, vincolo raggio
    assert not m.points and not m.circles and not m.constraints


def test_delete_punto_centro_cascata_cerchio():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    m.add_circle(ctr, 1.0)
    counts = m.delete_entities({ctr})
    assert counts == (1, 1, 0)
    assert not m.circles


def test_delete_arco_conserva_punti_usati_da_linee():
    # mezzaluna: linea A-B + arco; cancello l'arco, A e B restano (linea),
    # il centro resta orfano e sparisce
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    a = m.add_point(-1.0, 0.0)
    b = m.add_point(1.0, 0.0)
    m.add_line(a, b)
    arc = m.add_arc(ctr, b, a)
    counts = m.delete_entities({arc})
    assert counts == (1, 1, 0)  # solo il centro orfano + l'arco
    assert set(m.points) == {a, b}
    assert not m.arcs


def test_delete_punto_start_cascata_arco():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)
    e = m.add_point(0.0, 1.0)
    m.add_arc(ctr, s, e)
    counts = m.delete_entities({s})
    assert counts == (3, 1, 0)  # tutti i punti orfani + l'arco
    assert not m.points and not m.arcs


def test_add_constraint_punto_linea_validazioni():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    p = m.add_point(2.0, 0.0)
    assert m.add_constraint(C.MIDPOINT, p, line) in m.constraints
    with pytest.raises(KeyError):
        m.add_constraint(C.POINT_ON_LINE, 999, line)
    with pytest.raises(KeyError):
        m.add_constraint(C.POINT_ON_LINE, p, 999)
    with pytest.raises(ValueError):
        # un estremo della linea non può esserne il punto medio
        m.add_constraint(C.MIDPOINT, a, line)


def test_apply_parameters_aggiorna_solo_le_quote_legate():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    c = m.add_point(4.0, 3.0)
    lab = m.add_line(a, b)
    lbc = m.add_line(b, c)
    bound = m.add_constraint(C.DISTANCE, lab, value=4.0)
    free = m.add_constraint(C.DISTANCE, lbc, value=3.0)
    missing = m.add_constraint(C.ANGLE, lab, lbc, value=90.0)
    m.constraints[bound].param = "spessore"
    m.constraints[missing].param = "sparito"

    count = m.apply_parameters({"spessore": 2.5})
    assert count == 1
    assert m.constraints[bound].value == 2.5
    assert m.constraints[free].value == 3.0      # quota libera intatta
    assert m.constraints[missing].value == 90.0  # parametro assente: valore tenuto


def test_unbind_e_rename_parameter():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    cid = m.add_constraint(C.DISTANCE, line, value=4.0)
    m.constraints[cid].param = "vecchio"

    assert m.rename_parameter("vecchio", "nuovo") == 1
    assert m.constraints[cid].param == "nuovo"
    assert m.unbind_parameter("nuovo") == 1
    assert m.constraints[cid].param == ""
    assert m.constraints[cid].value == 4.0  # il valore resta


def test_delete_linea_rimuove_vincolo_punto_linea_ma_non_il_punto():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b)
    p = m.add_point(2.0, 0.0)
    other = m.add_point(2.0, 3.0)
    m.add_line(p, other)  # p è usato anche da un'altra linea
    m.add_constraint(C.MIDPOINT, p, line)
    counts = m.delete_entities({line})
    # a e b orfani, la linea, il vincolo; p sopravvive (usato dall'altra linea)
    assert counts == (2, 1, 1)
    assert p in m.points and not m.constraints
