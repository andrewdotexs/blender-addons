import pytest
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
