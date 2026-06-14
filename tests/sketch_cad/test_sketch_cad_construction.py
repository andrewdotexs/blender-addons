from core import snap
from core.model import SketchModel
from core.profile import find_closed_loops


def _triangle(m, construction_edge=False):
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    c = m.add_point(1.0, 1.0)
    m.add_line(a, b, construction=construction_edge)
    m.add_line(b, c)
    m.add_line(c, a)
    return a, b, c


def test_construction_edge_esclusa_dai_profili():
    m = SketchModel()
    _triangle(m, construction_edge=True)
    # un lato di costruzione apre il profilo: nessun loop chiuso
    assert find_closed_loops(m) == []


def test_triangolo_pieno_resta_un_profilo():
    m = SketchModel()
    _triangle(m, construction_edge=False)
    assert len(find_closed_loops(m)) == 1


def test_construction_circle_escluso_dai_profili():
    # find_closed_loops ignora i cerchi (sono profili a sé in convert), ma
    # verifichiamo che il flag arrivi correttamente sull'entità
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    cid = m.add_circle(ctr, 1.0, construction=True)
    assert m.circles[cid].construction is True


def test_set_construction_toggle_e_count():
    m = SketchModel()
    a, b, c = _triangle(m)
    line_ids = set(m.lines)
    # inverte tutte e tre le linee
    assert m.set_construction(line_ids) == 3
    assert all(line.construction for line in m.lines.values())
    # re-toggle riporta a geometria piena
    assert m.set_construction(line_ids) == 3
    assert all(not line.construction for line in m.lines.values())


def test_set_construction_valore_esplicito_e_misto():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    ctr = m.add_point(5.0, 0.0)
    line = m.add_line(a, b)
    circle = m.add_circle(ctr, 1.0)
    n = m.set_construction({line, circle}, value=True)
    assert n == 2
    assert m.lines[line].construction and m.circles[circle].construction
    # value=False forza piena anche se già piena
    assert m.set_construction({line}, value=False) == 1
    assert not m.lines[line].construction


def test_construction_geometria_resta_snap_target():
    # la geometria di costruzione deve ancora fornire candidati di snap
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(4.0, 0.0)
    line = m.add_line(a, b, construction=True)
    mids = [cand for cand in snap.candidates(m) if cand.kind == snap.MID]
    assert len(mids) == 1
    assert mids[0].co == (2.0, 0.0)
    assert mids[0].targets == [('LINE', line)]
