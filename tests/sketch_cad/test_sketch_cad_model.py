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
